---
title: "CephFS checks and recovery"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephFS checks and recovery

This page covers checks that are safe on a running file system. Tools that change metadata offline (`cephfs-journal-tool`, `cephfs-table-tool`, `cephfs-data-scan`) can destroy a file system. They belong to the runbooks.

## Where to go

| Symptom | Go to |
|---|---|
| No active MDS, or an MDS restarts again and again | [MDS failure](../../runbooks/mds-failure.md) |
| Clients hang, MDS looks healthy | [CephFS unavailable](../../runbooks/cephfs-unavailable.md) |
| `MDS_DAMAGE` or a `damaged` rank | [MDS failure](../../runbooks/mds-failure.md). Do not run `repaired` before you have read it |
| `FS_DEGRADED` after an OSD failure | [Inactive PGs](../../runbooks/inactive-pgs.md) first. The MDS waits for RADOS |
| Files deleted by mistake | A [snapshot](snapshots.md), then the backup. See [accidental data deletion](../../runbooks/accidental-data-deletion.md) |
| Quota or pool full | [Full cluster](../../runbooks/full-cluster.md) |

Restore RADOS first. An MDS cannot start correctly while PGs of the metadata pool are inactive.

## Scrub

A forward scrub walks the tree and checks the metadata. It runs online and adds MDS and OSD load, so start it at a quiet time.

```bash
ceph tell mds.cephfs:0 scrub start / recursive
ceph tell mds.cephfs:0 scrub status
ceph tell mds.cephfs:0 damage ls
```

Send scrub commands to rank 0. An empty list `[]` from `damage ls` means that no damage is known. To stop: `ceph tell mds.cephfs:0 scrub abort`.

`scrub start / recursive,repair` also fixes some problems, such as wrong recursive statistics. Take a copy of the `damage ls` output before you use it, because the evidence changes.

## Lost data PGs

If a PG of a **data** pool is lost, the file system keeps running, but parts of files read as zeros. Find the affected files:

```bash
cephfs-data-scan pg_files /home 1.4 4.5
```

It reads all layouts below the path and changes nothing. The MDS must be active. For each file in the list, **delete the file and restore it** from backup. Do not write over it: the damaged inode stays otherwise.

## Prepare before you need it

- Back up the files, not only the pools. A copy of the pools of a running file system is not consistent.
- Keep the metadata pool at size 3 on hosts in different failure domains.
- Record pool names, `ceph fs dump` and directory layouts with each configuration backup. You need them to [recreate the file system map](https://docs.ceph.com/en/umbrella/cephfs/recover-fs-after-mon-store-loss/) after a monitor loss.
- Run at least one standby MDS and test a failover: `ceph mds fail cephfs:0` moves the rank to a standby. Clients pause for some seconds. Only do this with a standby present.

## Official references

- [Scrub](https://docs.ceph.com/en/umbrella/cephfs/scrub/)
- [Disaster recovery](https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/)
- [Troubleshooting](https://docs.ceph.com/en/umbrella/cephfs/troubleshooting/)
