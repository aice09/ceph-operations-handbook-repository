---
title: "RBD snapshots and clones"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RBD snapshots and clones

A snapshot is a read-only point in time of one image, stored in the same pool. It is not a backup: it is lost with the pool. For a second copy use [export](trash-export-import.md#export-and-import) or [mirroring](mirroring.md).

## Take a consistent snapshot

A snapshot of a running disk is crash-consistent. For an application-consistent one, freeze the file system first:

```bash
fsfreeze -f /mnt/vm-01
rbd snap create rbd-prod/vm-01@pre-upgrade
fsfreeze -u /mnt/vm-01
rbd snap ls rbd-prod/vm-01
```

Writes hang while the file system is frozen. Always run the unfreeze, even if the snapshot fails. For VMs, use the hypervisor's quiesce function.

For several images that must match, use a group. The snapshot covers all members at one moment:

```bash
rbd group create rbd-prod/db
rbd group image add rbd-prod/db rbd-prod/db-data
rbd group image add rbd-prod/db rbd-prod/db-wal
rbd group snap create rbd-prod/db@nightly
rbd group snap ls rbd-prod/db
```

## Limits and size

```bash
rbd snap limit set --limit 10 rbd-prod/vm-01
rbd du rbd-prod/vm-01
rbd diff --from-snap pre-upgrade rbd-prod/vm-01 | awk '{s+=$2} END {print s/1048576 " MiB changed"}'
```

Each snapshot keeps the old data of every object that changes later. Deleting many snapshots starts trimming (`snaptrim` PG state), which competes with client I/O.

## Get files back without a rollback

Clone the snapshot, mount the clone and copy what you need. The live image is not touched.

```bash
rbd clone rbd-prod/vm-01@pre-upgrade rbd-prod/vm-01-restore
rbd device map rbd-prod/vm-01-restore --id app01
```

An XFS clone has the same UUID as the original. On the same host, mount it with `-o nouuid`.

## Roll back

Rollback overwrites the image with the snapshot. **Everything written after the snapshot is lost**, and the time grows with the image size. A clone is faster and reversible, so prefer it.

1. Stop the client and unmount. `rbd status` must show no watchers.
2. Take a safety snapshot.
3. Roll back.

```bash
rbd status rbd-prod/vm-01
rbd snap create rbd-prod/vm-01@before-rollback
rbd snap rollback rbd-prod/vm-01@pre-upgrade
```

## Clones: v1 and v2

A clone is a writable image that reads unchanged blocks from its parent snapshot.

| | Clone v1 | Clone v2 |
|---|---|---|
| Needs `rbd snap protect` | Yes | No |
| Delete the parent snapshot while clones exist | Refused | Allowed. The snapshot moves to a hidden trash and is removed with the last clone |
| Requires | Any client | `require-min-compat-client` at `mimic` or later |

Check and set it. The command refuses if older clients are connected:

```bash
ceph osd dump | grep min_compat_client
ceph features
ceph osd set-require-min-compat-client mimic
```

In the lab, a cluster at the default (`luminous`) made v1 clones. After the change, a clone without protection worked and `rbd info` showed `op_features: clone-child`.

### Remove a parent

| State | Lab result (19.2.3) |
|---|---|
| Delete a protected snapshot | `rbd: snapshot 'pre-upgrade' is protected from removal.` |
| Unprotect with a v1 child | `cannot unprotect: at least 1 child(ren) [...] in pool` |
| Delete a snapshot with a v2 child | Works. `rbd snap ls --all` shows `trash (user pre-upgrade)` |
| Delete the parent image with a v2 child | `image has snapshots with linked clones - these must be deleted or flattened before the image can be removed.` |
| `rbd trash mv` on that parent image | Works |

Find the children, then copy the parent's data into them:

```bash
rbd children --all rbd-prod/vm-01
rbd flatten rbd-prod/vm-01-restore
```

`flatten` copies all shared data. It uses space and I/O. After it, the clone no longer needs the parent.

## Remove snapshots

```bash
rbd snap rm rbd-prod/vm-01@pre-upgrade
```

`rbd snap purge rbd-prod/vm-01` removes **all** unprotected snapshots of the image. It does not ask.

Do not delete snapshots named `.mirror.*` by hand. Mirroring owns them.

## Official references

- [Snapshots](https://docs.ceph.com/en/umbrella/rbd/rbd-snapshot/)
- [Exclusive locks](https://docs.ceph.com/en/umbrella/rbd/rbd-exclusive-locks/)
