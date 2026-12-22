---
title: "Cheatsheet: CephFS filesystems, MDS, subvolumes and client caps"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Cheatsheet: CephFS filesystems, MDS, subvolumes and client caps

> **CAUTION** — the commands below change filesystem layout, rank counts or client access. `ceph fs rm`,
> `ceph fs reset`, `ceph fs fail` with no standby, and metadata-pool surgery are CRITICAL and live in
> [danger commands](danger-commands.md).

Background: [create a filesystem](../storage/cephfs/create-filesystem.md), [subvolumes](../storage/cephfs/subvolumes.md),
[client mounts](../storage/cephfs/mount-clients.md).

```bash
FS=cephfs
CLIENT=client.webapp
```

## Read only

| Command | What it does | Class |
|---|---|---|
| `ceph fs ls` | Filesystems with metadata and data pools. | SAFE |
| `ceph fs get <fs>` | Detail for one filesystem: max_mds, flags, ranks. | SAFE |
| `ceph fs dump [epoch]` | Full FSMap, including standbys. | SAFE |
| `ceph fs status [fs]` | Ranks, states and client counts (mgr command, used in the upstream docs). | SAFE |
| `ceph fs lsflags <fs>` | Flags such as `joinable`, `allow_new_snaps`. | SAFE |
| `ceph mds stat` | Short MDS summary. | SAFE |
| `ceph fs subvolume ls <vol> [--group_name G]` | Subvolumes in a volume. | SAFE |

```bash
ceph fs status
```

Lab output (19.2.3), `ceph fs status`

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

## Filesystem and rank changes

| Command | What it does | Class |
|---|---|---|
| `ceph fs new <fs> <metadata-pool> <data-pool>` | Creates a filesystem on two existing pools. Mounts are impossible until ranks start. | CAUTION |
| `ceph fs volume create <vol>` | Creates a volume with pools and MDS placement chosen by the mgr (volumes module). | CAUTION |
| `ceph fs set <fs> max_mds <n>` | Changes the number of active ranks. Ranks shrink one at a time. | CAUTION |
| `ceph fs set <fs> allow_standby_replay <bool>` | Enables standby-replay for faster failover. | CAUTION |
| `ceph fs set <fs> standby_count_wanted <n>` | Desired number of standby daemons. | CAUTION |
| `ceph fs set <fs> joinable <bool>` | Whether standbys may take a rank. Set `false` only during controlled recovery. | CAUTION |
| `ceph fs set <fs> refuse_client_session <bool>` | Refuses new client sessions. Clients see errors on mount. | CAUTION |
| `ceph fs set <fs> allow_new_snaps <bool>` | Enables snapshots on the filesystem. | CAUTION |
| `ceph fs set <fs> max_file_size <bytes>` | Upper bound on a file's size. | CAUTION |
| `ceph fs set <fs> enable_multiple <bool>` | Allows more than one filesystem in the cluster. | CAUTION |

`max_mds` is documented as unsafe to change while the cluster is unhealthy. Check `ceph health detail` first. See
the [CephFS admin guide](https://docs.ceph.com/en/umbrella/cephfs/administration/).

## Client access (caps)

`ceph fs authorize` creates or updates a client with the caps CephFS needs. It is preferred over hand-written caps.

| Command | What it does | Class |
|---|---|---|
| `ceph fs authorize <fs> <client> <path> rw` | Read-write on `<path>` only. Use `/` for the whole filesystem. | CAUTION |
| `ceph fs authorize <fs> <client> / r /bar rw` | Read on `/`, read-write on `/bar` (two pairs). | CAUTION |
| `ceph auth get <client>` | Shows the caps the client holds. | SAFE |
| `ceph auth caps <client> <daemon> '<cap>'...` | Replaces caps. Existing clients lose any cap not repeated. | CAUTION |
| `ceph auth rm <client>` | Deletes the client. Its mounts fail at the next reconnect. | CAUTION |

Example from the upstream client guide:

```bash
ceph fs authorize "$FS" "$CLIENT" / rw
ceph auth get "$CLIENT"
```

A path-restricted client also needs a mount path in the mount command. See
[CephX users and caps](../security/cephx-users-and-caps.md) for the full caps reference.

## Subvolumes and snapshots

| Command | What it does | Class |
|---|---|---|
| `ceph fs subvolumegroup create <vol> <group>` | Creates a subvolume group. | CAUTION |
| `ceph fs subvolume create <vol> <sub> [--size <bytes>] [--group_name G]` | Creates a subvolume, optionally with a quota. | CAUTION |
| `ceph fs subvolume getpath <vol> <sub>` | Path to mount for a subvolume. | SAFE |
| `ceph fs subvolume snapshot create <vol> <sub> <snap> [--group_name G]` | Snapshot of one subvolume. | CAUTION |
| `ceph fs subvolume rm <vol> <sub>` | Deletes a subvolume and its data. Its effect on data and any trash handling are in the [subvolumes guide](../storage/cephfs/subvolumes.md). | CRITICAL (see danger commands) |

```bash
ceph fs subvolume getpath cephfs app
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

## Filesystem snapshots

Snapshots are made with the POSIX `.snap` directory: `mkdir /mnt/cephfs/dir/.snap/before-upgrade`. Removing a snapshot
is `rmdir` on the same path. Check [snapshots](../storage/cephfs/snapshots.md) for the limits and the
`allow_new_snaps` requirement.

## Health

Scrub one file system tree on the MDS. This runs in the background and returns at once:

```bash
ceph tell mds.cephfs:0 scrub start / recursive
```

Lab output (19.2.3), from `scrub start`

```json
{
    "return_code": 0,
    "scrub_tag": "da692593-1881-44cf-8cbe-e396f6cb154e",
    "mode": "asynchronous"
}
```

MDS health messages are listed in the upstream [health messages](https://docs.ceph.com/en/umbrella/cephfs/health-messages/)
page. The Prometheus alerts for filesystems (`CephFilesystemDegraded`, `CephFilesystemOffline`,
`CephFilesystemDamaged`, `CephFilesystemReadOnly`) are described in [alerts](../monitoring/alerts.md).

## Related

- [Danger commands](danger-commands.md), [config and auth](config-and-auth.md), [RBD](rbd.md).
- Upstream: [CephFS administration](https://docs.ceph.com/en/umbrella/cephfs/administration/),
  [client auth](https://docs.ceph.com/en/umbrella/cephfs/client-auth/),
  [FS volumes](https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/).
