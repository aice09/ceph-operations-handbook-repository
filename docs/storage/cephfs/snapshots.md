---
title: "CephFS snapshots"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephFS snapshots

A snapshot covers one directory tree. It is stored in the same pools, so it does not replace a backup.

For subvolumes, use the [`ceph fs subvolume snapshot` commands](subvolumes-quotas.md#snapshots-and-clones), not the methods on this page.

## By hand

```bash
mkdir /mnt/cephfs/web/.snap/before-deploy
ls /mnt/cephfs/web/.snap
cp -a /mnt/cephfs/web/.snap/before-deploy/config.yml /mnt/cephfs/web/config.yml
rmdir /mnt/cephfs/web/.snap/before-deploy
```

`.snap` does not appear in `ls -a`, but you can enter it. There is no rollback command: copy the files back. The client needs the `s` flag; see [client keys](clients.md#create-a-client-key).

A snapshot of a parent directory appears in the `.snap` of each child with a name that starts with `_`. Remove it from the directory where it was made.

To block new snapshots for a file system: `ceph fs set cephfs allow_new_snaps false`. `mkdir` in `.snap` then fails with `Operation not permitted`. Existing snapshots stay.

## Schedules

```bash
ceph mgr module enable snap_schedule
ceph fs snap-schedule add /web 1h --fs cephfs
ceph fs snap-schedule retention add /web 24h7d4w --fs cephfs
ceph fs snap-schedule activate /web --fs cephfs
ceph fs snap-schedule list / --recursive --fs cephfs
ceph fs snap-schedule status /web --fs cephfs --format json-pretty
```

```text
Lab output (19.2.3)
/web 1h 24h7d4w
```

| Rule | Detail |
|---|---|
| Intervals | `h`, `d`, `w`, `M` (month), `y`. Squid 19.2.3 rejects `m`: `invalid schedule specified - multiplier should be one of h,d,w,M,y` |
| Retention `24h7d4w` | Keeps 24 hourly, 7 daily and 4 weekly snapshots |
| Maximum | `mds_max_snaps_per_dir` minus 1, so 99 by default. An older sentence in the documentation says 50 |
| Names | `scheduled-2026-12-22-18_00_00_UTC` |
| `--fs` | Required if there is more than one file system |

A schedule without retention fills the limit, and then the module cannot add snapshots. Always set both. Without a start time (`ceph fs snap-schedule add /web 1d 02:30:00`), a schedule starts at midnight.

For a subvolume, pass the full path from `ceph fs subvolume getpath`. The documentation says that the commands no longer take a subvolume argument.

Check that snapshots really appear: compare `last` in the `status` output with the clock. Alert if it is older than two intervals.

## Cost

- Each snapshot keeps the old objects of files that changed or were deleted. The space is not in `ceph.dir.rbytes` of the live tree.
- Deleting snapshots starts `snaptrim` on the OSDs.
- Hard links to files outside the snapshot tree make snapshots slower. Many snapshots on one tree slow the MDS.

## Copy to another cluster

Snapshot-based mirroring (`cephfs-mirror`) copies directories to a second cluster. It needs a second cluster, so this handbook did not test it. See the reference below.

## Official references

- [Snapshots](https://docs.ceph.com/en/umbrella/dev/cephfs-snapshots/), [Snapshot use](https://docs.ceph.com/en/umbrella/cephfs/snapshots/)
- [Snapshot schedules](https://docs.ceph.com/en/umbrella/cephfs/snap-schedule/)
- [CephFS mirroring](https://docs.ceph.com/en/umbrella/cephfs/cephfs-mirroring/)
