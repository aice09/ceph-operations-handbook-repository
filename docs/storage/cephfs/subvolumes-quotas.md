---
title: "CephFS subvolumes and quotas"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephFS subvolumes and quotas

A subvolume is a managed directory with its own quota, key and snapshots. Use one for each tenant or application. OpenStack Manila and ceph-csi use the same feature: do not change their subvolumes (group `csi`) by hand.

## Create

```bash
ceph fs subvolumegroup create cephfs teams --size 1099511627776
ceph fs subvolume create cephfs home1 --group_name teams --size 107374182400 --mode 0750 --uid 1001 --gid 1001
ceph fs subvolume getpath cephfs home1 --group_name teams
ceph fs subvolume info cephfs home1 --group_name teams
```

`--size` is in bytes and sets the quota. `getpath` returns the path to mount, for example `/volumes/teams/home1/3f0c...`. The UUID part is required.

```text
Lab output (19.2.3), trimmed
    "bytes_pcent": "0.00",
    "bytes_quota": 1073741824,
    "bytes_used": 0,
    "data_pool": "cephfs.cephfs.data",
    "features": ["snapshot-clone", "snapshot-autoprotect", "snapshot-retention"],
    "path": "/volumes/teams/home2-clone/8bd80611-c86c-49a3-8343-3b58d4b34e9c",
    "state": "complete",
```

| Option | Use |
|---|---|
| `--pool_layout cephfs-ec` | Put the data in another data pool |
| `--namespace-isolated` | Own RADOS namespace, so that the key of one tenant cannot read objects of another |
| `--normalization`, `--casesensitive` | Name handling for SMB clients. In 19.2.8, Tentacle and later; not in 19.2.3 |

## Give access

```bash
ceph fs subvolume authorize cephfs home1 team1 --group_name teams --access_level=rw
ceph fs subvolume authorized_list cephfs home1 --group_name teams
```

The first command creates `client.team1` if needed and prints its key. Treat the output as a secret. The capability covers only this path and its data pool.

To remove access, both steps are needed. `deauthorize` stops new mounts; `evict` ends the existing ones:

```bash
ceph fs subvolume deauthorize cephfs home1 team1 --group_name teams
ceph fs subvolume evict cephfs home1 team1 --group_name teams
```

## Resize

```bash
ceph fs subvolume resize cephfs home1 214748364800 --group_name teams
ceph fs subvolume resize cephfs home1 53687091200 --group_name teams --no_shrink
```

`--no_shrink` refuses a size below the **used** space only. On an empty subvolume, the lab accepted a size of 1 byte. A quota below the used space does not delete data, but blocks new writes.

## Quotas on plain directories

```bash
setfattr -n ceph.quota.max_bytes -v 100Gi /mnt/cephfs/web
setfattr -n ceph.quota.max_files -v 1000000 /mnt/cephfs/web
getfattr -n ceph.quota.max_bytes /mnt/cephfs/web
getfattr -n ceph.dir.rbytes /mnt/cephfs/web
```

Value `0` removes a quota. The recursive statistics `ceph.dir.rbytes`, `rfiles`, `rsubdirs` and `rctime` replace a slow `du`. They lag by some seconds.

With a 10 MiB quota, the lab client wrote 10 MiB and then got:

```text
Lab output (19.2.3)
[Errno 122] Disk quota exceeded
```

Know the limits:

- The **client** enforces the quota. A modified client can ignore it. Do not use it against hostile users.
- Enforcement is late by some seconds, so a fast writer can go over.
- Kernel clients need Linux 4.17 or later.
- If a client mounts a subdirectory **below** the directory with the quota, and its key cannot read the quota directory, it does not see the quota. Set the quota on the directory that the client mounts.

## Snapshots and clones

```bash
ceph fs subvolume snapshot create cephfs home1 daily-1 --group_name teams
ceph fs subvolume snapshot ls cephfs home1 --group_name teams
ceph fs subvolume snapshot clone cephfs home1 daily-1 home1-restore --group_name teams --target_group_name teams
ceph fs clone status cephfs home1-restore --group_name teams
```

A CephFS clone is a **full copy**, unlike an RBD clone. It uses time and space. Use the target only when the state is `complete`:

```json
{"status": {"state": "complete"}}
```

If the state stays `pending`, check that every file system has an active MDS. See the note in [File systems](filesystems.md#create).

## Remove

> **STOP — CONFIRM**
> This deletes the tenant's files. Confirm the group and the name with `ceph fs subvolume info`, that no client uses it, and that a backup or snapshot exists.

```bash
ceph fs subvolume info cephfs home1 --group_name teams
ceph fs subvolume rm cephfs home1 --group_name teams
```

A subvolume with snapshots is refused with `Error ENOTEMPTY: subvolume 'home2' has snapshots`. With `--retain-snapshots`, the files are removed and the snapshots stay (`state` becomes `snapshot-retained`). You can clone from them. The subvolume goes away with its last snapshot. Space is released in the background.

## Official references

- [FS volumes and subvolumes](https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/)
- [Quotas](https://docs.ceph.com/en/umbrella/cephfs/quota/)
