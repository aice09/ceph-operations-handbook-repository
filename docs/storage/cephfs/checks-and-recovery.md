---
title: "CephFS checks, scrub and data recovery"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (command syntax checked against 21.2.2 source)"
deployment: "any"
verified: "2026-12-23"
---

# CephFS checks, scrub and data recovery

This page covers the checks that are safe on a running file system, and what to do when data PGs are lost. Tools that
change metadata offline (`cephfs-journal-tool`, `cephfs-table-tool`, `cephfs-data-scan` in its repair modes) can destroy
a file system. Those steps belong to the runbooks and to the upstream disaster-recovery guide, not to routine work.

> **CAUTION** — `scrub start ... repair` changes metadata. Run a forward scrub without `repair` first and save the
> `damage ls` output before you repair anything.

## Where to go

| Symptom | Go to |
|---|---|
| No active MDS, or an MDS restarts again and again | [CephFS MDS issues](../../runbooks/cephfs-mds-issues.md) |
| `FS_DEGRADED` after an OSD failure | [Inactive PGs](../../runbooks/inactive-pgs.md). The MDS waits for RADOS |
| Files deleted by mistake | [Accidental data deletion](../../runbooks/accidental-data-deletion.md), then a [snapshot](snapshots.md) |
| Pool or cluster full | [Near full and full](../../runbooks/nearfull-full.md) |
| Monitor store lost | [Monitor store recovery](../../runbooks/mon-store-recovery.md) |

Restore RADOS first. An MDS cannot run correctly while PGs of its metadata pool are inactive.

## Forward scrub

A forward scrub walks the tree and checks the metadata. It runs online and adds load on the MDS and the OSDs, so start it
in a quiet period. The MDS commands go to rank 0 of the file system. Syntax from the 21.2.2 MDS daemon commands:

```bash
FS=cephfs
ceph tell mds.$FS:0 scrub start / recursive
ceph tell mds.$FS:0 scrub status
ceph tell mds.$FS:0 damage ls
```

`scrub status` reports the scrubs in progress. `damage ls` lists the metadata damage that the MDS has detected; the
`MDS_DAMAGE` health message refers to the same list. To pause, resume or stop a scrub, use `scrub pause`,
`scrub resume` or `scrub abort`:

```bash
ceph tell mds.$FS:0 scrub abort
```

`repair` is an option of `scrub start` and is not run by default. Save the `damage ls` output to a file before you start a
repairing scrub, because the list changes as the scrub fixes entries:

```bash
ceph tell mds.$FS:0 damage ls > damage-before.json
```

A `damage rm <damage_id>` removes an entry from the damage table. Do not remove an entry until you know the file it
refers to is handled.

## Lost data PGs

If PGs of a **data** pool are lost, the file system keeps running, but reads of the affected files can return zeros.
`cephfs-data-scan pg_files` lists the files that may have been damaged. It reads the layouts below a path and changes
nothing. The MDS must be active.

```bash
cephfs-data-scan pg_files /home/bob 1.4 4.5
```

The output is a list of paths, one per line. Upstream says that restoring a damaged file must **remove** it and place a
fresh copy from backup. Do not overwrite a damaged file in place.

## Before you need it

- Back up the files. A copy of the pools of a running file system is not consistent.
- Record the output of `ceph fs dump` and the directory layouts with each configuration backup. The upstream guide
  [recovers a file system map after a monitor store loss](https://docs.ceph.com/en/umbrella/cephfs/recover-fs-after-mon-store-loss/)
  and needs these values.
- Run a standby MDS, and test a failover of rank 0 with `ceph mds fail`:

```bash
ceph mds fail $FS:0
```

  Check the confirmation requirements for `ceph mds fail` in the upstream administration guide before you run it, and
  run it only when a standby is present.

> **UNVERIFIED** — how long clients pause during a failover of rank 0 was not measured for this page. Measure it on a
> test file system before you plan a maintenance window.

## Official references

- [Scrub](https://docs.ceph.com/en/umbrella/cephfs/scrub/)
- [Disaster recovery](https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/)
- [Troubleshooting](https://docs.ceph.com/en/umbrella/cephfs/troubleshooting/)
- [MDS daemon commands](https://docs.ceph.com/en/umbrella/cephfs/mds-daemon-commands/)
