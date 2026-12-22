---
title: "CephFS snapshots, snap-schedule and cephfs-mirror"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# CephFS snapshots, snap-schedule and cephfs-mirror

> **CAUTION** — snapshots take space and count against `mds_max_snaps_per_dir` (default 100). A schedule that is never
> pruned fills the file system's metadata. Set retention when you create the schedule. Removing a snapshot removes the
> point in time for good.

## Applicable versions

All three series. The `snap_schedule` module is a mgr module and must be enabled. Snapshots are enabled by default on new
file systems; older ones need `ceph fs set <fs> allow_new_snaps true`.

## Manual snapshots

Snapshots are made with `mkdir` inside the hidden `.snap` directory of any directory:

```bash
cd /mnt/app01
mkdir .snap/before-upgrade
ls .snap
rmdir .snap/before-upgrade
```

The `snapdir` client setting changes the hidden directory's name. Snapshot removal uses `rmdir` on the same
`.snap` entry.

## snap-schedule

```bash
ceph mgr module enable snap_schedule
ceph fs snap-schedule add / 1h
ceph fs snap-schedule retention add / h 24
ceph fs snap-schedule retention add / d 7
ceph fs snap-schedule status /
ceph fs snap-schedule list / --recursive=true
```

`add / 1h` schedules hourly snapshots of the root. The retention `h 24` keeps 24 hourly snapshots, and `d 7` keeps 7
daily ones. A path has exactly one retention policy, so list every rule in one `retention add` call when you need more
than one, for example `retention add / 24h4w`.

Times are UTC unless a zone is given. A start time such as `11:55` places the first snapshot at that time:

```bash
ceph fs snap-schedule add /app01 1d 02:30
ceph fs snap-schedule activate /app01
ceph fs snap-schedule deactivate /app01 1d
```

> **Path** — paths passed to snap-schedule start at the CephFS root, not at the client mount point. `/app01` means the
> directory `/app01` inside the file system.

With more than one file system, `--fs` is required. The module keeps a maximum of 50 snapshots per directory for
retention purposes.

## Restore a file from a snapshot

Snapshots are read-only directories under `.snap`:

```bash
cp /mnt/app01/.snap/snap-2026-12-23-0200/report.csv /mnt/app01/report.csv
```

## cephfs-mirror (async replication)

`cephfs-mirror` copies directory snapshots to a peer cluster. It runs as a daemon, and replication is per directory.

```bash
ceph mgr module enable mirroring
ceph fs snapshot mirror enable cephfs
ceph fs snapshot mirror add cephfs /app01
ceph orch apply cephfs-mirror --placement="1 backup-mirror-01"
ceph fs snapshot mirror peer_bootstrap create cephfs client.mirror_remote site-b
```

The `peer_bootstrap` token contains a key. Pass it to the remote site through a protected channel. On the remote side,
`ceph fs snapshot mirror peer_bootstrap import <fs> <token>` completes the peering. Check progress with:

```bash
ceph fs snapshot mirror status cephfs /app01
ceph fs snapshot mirror peer_list cephfs
```

Mirroring commands are module commands (`ceph fs snapshot mirror ...`). Monitor-level `ceph fs mirror` commands are not
the supported path and can leave the mirror daemon in a failed state.

The `peer_bootstrap create` argument order (`<fs_name> <client_entity> <site-name>`) and the token format (a JSON object with a `token` key) come from `doc/cephfs/cephfs-mirroring.rst` in 21.2.2.

## Decision tree

```mermaid
flowchart TD
    A[Protect files] --> B{Need point in time history}
    B -->|Yes| C[snap-schedule with retention]
    B -->|No| D[Backup elsewhere]
    C --> E{Second site needed}
    E -->|Yes| F[cephfs-mirror for scheduled snapshots]
    E -->|No| G[Done]
```

## Official references

- <https://docs.ceph.com/en/umbrella/cephfs/snapshots/>
- <https://docs.ceph.com/en/umbrella/cephfs/snap-schedule/>
- <https://docs.ceph.com/en/umbrella/cephfs/cephfs-mirroring/>
