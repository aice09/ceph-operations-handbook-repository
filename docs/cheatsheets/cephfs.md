---
title: "CephFS cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephFS cheatsheet

MDS commands accept `mds.FS:RANK` (`mds.cephfs:0`), which always finds the active daemon, or `mds.NAME`.

## Look

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph fs status` | Ranks, standbys, clients, pools | SAFE | mgr r | all | |
| `ceph fs ls` | File systems with pools | SAFE | mon r | all | |
| `ceph fs dump` | Full map: flags, states, history | SAFE | mon r | all | |
| `ceph fs get FS` | Settings of one file system | SAFE | mon r | all | |
| `ceph fs volume info FS` | Pools with free space | SAFE | mgr r | all | |

```bash
ceph fs status
ceph fs ls
```

Lab output (19.2.3)

```text
cephfs - 0 clients
======
RANK  STATE   MDS     ACTIVITY     DNS    INOS   DIRS   CAPS
 0    active   a   Reqs:    0 /s    15     16     14      0
       POOL           TYPE     USED  AVAIL
cephfs.cephfs.meta  metadata   168k  7781M
cephfs.cephfs.data    data    12.0k  7781M
```

No standby line means that an MDS failure stops the file system.

## Create and set up

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph fs volume create FS` | Pools, file system and MDS (with cephadm) | CAUTION | mgr rw | all | |
| `ceph fs set FS max_mds N` | Number of active ranks | CAUTION | mon rw | all | Lower it one at a time and wait until the rank has stopped |
| `ceph fs set FS standby_count_wanted N` | Warns if fewer standbys exist | SAFE | mon rw | all | |
| `ceph fs set FS allow_standby_replay true` | Warm standby | CAUTION | mon rw | all | This standby serves only its rank |
| `ceph fs fail FS` | Stops all ranks. Clients hang | CRITICAL | mon rw | all | `ceph fs set FS joinable true` brings it back |
| `ceph mds fail RANK` | Moves one rank to a standby | CAUTION | mon rw | all | Clients pause for some seconds. Check for a standby first |
| `ceph fs volume rm FS --yes-i-really-mean-it` | Deletes the file system **and the pools** | CRITICAL | mgr rw | all | No undo. Needs `mon_allow_pool_delete` |

```bash
ceph fs set cephfs max_mds 2
ceph fs status cephfs
ceph fs set cephfs max_mds 1
```

## Subvolumes

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph fs subvolumegroup create FS GROUP` | Group for policies | CAUTION | mgr rw | all | |
| `ceph fs subvolume create FS NAME --size BYTES` | Directory with a quota | CAUTION | mgr rw | all | Add `--namespace-isolated` for tenants |
| `ceph fs subvolume getpath FS NAME` | Path for mounting | SAFE | mgr rw | all | |
| `ceph fs subvolume info FS NAME` | Usage, quota, pool | SAFE | mgr r | all | |
| `ceph fs subvolume resize FS NAME BYTES` | New quota. `--no_shrink` protects against a mistake | CAUTION | mgr rw | all | |
| `ceph fs subvolume authorize FS NAME ID` | Key for one subvolume | CAUTION | mgr rw | all | Prints the key |
| `ceph fs subvolume snapshot create FS NAME SNAP` | Snapshot | CAUTION | mgr rw | all | |
| `ceph fs clone status FS NAME` | Progress of a clone | SAFE | mgr r | all | |
| `ceph fs subvolume rm FS NAME` | Deletes it | CRITICAL | mgr rw | all | `--retain-snapshots` keeps the snapshots |

```bash
ceph fs subvolume create cephfs app --size 1073741824
ceph fs subvolume getpath cephfs app
ceph fs subvolume resize cephfs app 2147483648
ceph fs subvolume snapshot create cephfs app s1
ceph fs subvolume snapshot ls cephfs app
```

Lab output (19.2.3), from `getpath` and `snapshot ls`

```text
/volumes/_nogroup/app/6af78ce3-1569-4b36-94a4-668ebab12e19
[
    {
        "name": "s1"
    }
]
```

`ceph fs subvolume rm` fails with `ENOTEMPTY` while snapshots exist. Ceph CSI owns the group `csi`. Do not change it by hand.

## Clients

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph tell mds.FS:0 client ls` | Sessions with host, mount point, capabilities | SAFE | mds *, mon r | all | Long. Filter the JSON |
| `ceph tell mds.FS:0 client evict id=N` | Disconnects a client and blocklists it | CRITICAL | mds *, mon rw | all | Unwritten data is lost. The client must mount again. Without `id=` it evicts **all** clients |
| `ceph fs authorize FS ENTITY PATH rw` | Creates a client key | CAUTION | admin | all | All paths in one command. See [CephX users](../security/cephx-users.md#cephfs-client-for-one-directory) |

```bash
ceph tell mds.cephfs:0 client ls | python3 -c '
import json, sys
for c in json.load(sys.stdin):
    m = c["client_metadata"]
    print(c["id"], m.get("hostname"), m.get("mount_point"), "caps", c["num_caps"], c["state"])'
```

Mount with the current syntax:

```bash
FSID=REPLACE_WITH_FSID
sudo mount -t ceph "webapp@$FSID.cephfs=/web" /mnt/web -o "mon_addr=10.10.10.11:6789/10.10.10.12:6789,secretfile=/etc/ceph/webapp.secret"
```

## Quotas and layouts

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `getfattr -n ceph.quota.max_bytes DIR` | Shows the quota | SAFE | mount | all | `No such attribute` means none |
| `setfattr -n ceph.quota.max_bytes -v N DIR` | Sets it. 0 removes it | CAUTION | mds rwp | all | Enforced by the client, with a delay |
| `getfattr -n ceph.dir.rbytes DIR` | Size of the whole tree, at once | SAFE | mount | all | Much faster than `du` |
| `setfattr -n ceph.dir.layout.pool -v POOL DIR` | Pool for new files | CAUTION | mds rwp | all | Old files stay where they are |

```bash
getfattr -n ceph.dir.rbytes /mnt/web
```

## Snapshots and schedules

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `mkdir DIR/.snap/NAME` | Snapshot of a directory | CAUTION | mds rws | all | |
| `rmdir DIR/.snap/NAME` | Deletes it | CRITICAL | mds rws | all | No undo |
| `ceph fs snap-schedule add PATH 1h` | Automatic snapshots | CAUTION | mgr rw | all | Module `snap_schedule` must be enabled |
| `ceph fs snap-schedule retention add PATH h 24` | How many to keep | CAUTION | mgr rw | all | |
| `ceph fs snap-schedule status PATH` | State | SAFE | mgr r | all | |

```bash
ceph mgr module enable snap_schedule
ceph fs snap-schedule add / 1h
ceph fs snap-schedule retention add / h 24
ceph fs snap-schedule status /
```

## Check and repair

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph tell mds.FS:0 damage ls` | Known metadata damage | SAFE | mds * | all | |
| `ceph tell mds.FS:0 scrub start / recursive` | Checks metadata online | CAUTION | mds * | all | Load on the MDS |
| `ceph tell mds.FS:0 scrub start / recursive,repair` | Repairs what it can | CRITICAL | mds * | all | Without `repair` first |
| `ceph tell mds.FS:0 scrub status` | Progress | SAFE | mds * | all | |
| `cephfs-journal-tool`, `cephfs-data-scan` | Offline repair | CRITICAL | admin | all | Only with [CephFS recovery](../storage/cephfs/recovery.md) |

```bash
ceph tell mds.cephfs:0 scrub start / recursive
ceph tell mds.cephfs:0 scrub status
ceph tell mds.cephfs:0 damage ls
```

Lab output (19.2.3), from `scrub start`

```json
{
    "return_code": 0,
    "scrub_tag": "da692593-1881-44cf-8cbe-e396f6cb154e",
    "mode": "asynchronous"
}
```

## Related pages

- [File systems](../storage/cephfs/filesystems.md), [Clients](../storage/cephfs/clients.md), [Subvolumes and quotas](../storage/cephfs/subvolumes-quotas.md)
- <https://docs.ceph.com/en/umbrella/cephfs/administration/>
- <https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/>
