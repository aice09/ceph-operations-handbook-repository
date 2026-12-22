---
title: "CephFS unavailable or damaged"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephFS unavailable or damaged

## Impact and data-loss risk

All mounts of the file system hang. If the cause is RADOS or a missing MDS, nothing is lost. If the journal or metadata is damaged, the
**repair** is what can lose data: the tools rewrite the only copy of your directory tree.

## Decision tree

```mermaid
flowchart TD
  A[Mounts hang] --> B{Metadata or data pool PGs inactive?}
  B -- yes --> I[inactive-pgs: fix RADOS first]
  B -- no --> C{ceph fs ls shows the file system?}
  C -- no --> R[FS map lost: recreate with --recover]
  C -- yes --> D{Joinable and an MDS running?}
  D -- no --> E[fs set joinable true, start MDS]
  D -- yes --> F{Rank damaged or MDS crashes in replay?}
  F -- no --> M[mds-failure]
  F -- yes --> G[Fail the fs, export the journal]
  G --> H{Journal integrity}
  H -- OK --> K[Read the MDS log, escalate]
  H -- DAMAGED --> S[STOP: recover dentries, then reset]
```

## Diagnosis

```bash
FS=cephfs
ceph fs ls
ceph fs status $FS
ceph fs get $FS | grep -E "flags|failed|damaged|laggy"
ceph health detail
ceph pg ls-by-pool cephfs_metadata | head
```

`Lab output (19.2.3)`

```text
HEALTH_ERR 1 filesystem is degraded; 1 filesystem is offline
[ERR] MDS_ALL_DOWN: 1 filesystem is offline
    fs cephfs is offline because no MDS is active for it.
```

## Remediation

### File system was failed on purpose

`ceph fs fail`, some upgrades and shutdown procedures leave it not joinable:

```bash
ceph fs set cephfs joinable true
```

### Damaged journal

`Lab output (19.2.3)` — 30 kB of the journal overwritten. The MDS crashed in replay, and the health status said only
`FS_DEGRADED`, a warning:

```text
RANK  STATE   MDS
 0    replay   a
$ cephfs-journal-tool --rank=cephfs:0 journal inspect
Overall journal integrity: DAMAGED
Corrupt regions:
  0x401d63-ffffffffffffffff
```

Take the file system down and make copies. These steps are safe:

```bash
FS=cephfs
ceph fs fail $FS
cephfs-journal-tool --rank=$FS:0 journal export /root/$FS-rank0-journal.bin
cephfs-journal-tool --rank=$FS:0 journal inspect
cephfs-journal-tool --rank=$FS:0 event get summary
```

Repeat for each rank. If you have the space, copy the metadata pool too: `rados -p cephfs_metadata export /root/metadata.bin`.

**What is lost:** everything that was only in the journal and cannot be read back: recent creates, renames and deletes. The data
objects stay in the data pool, but no directory points to them.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] All PGs of the metadata and data pools are `active+clean`. Damage caused by a missing PG must be fixed in RADOS.
> - [ ] `journal inspect` says `DAMAGED`, or the MDS crashes at the same journal position every time. A slow replay is **not** a reason.
> - [ ] The journal export of every rank is stored outside the cluster.
> - [ ] All clients are unmounted or blocked.
> - [ ] There is a recent backup, or the owner accepts losing recent changes, and expert help was asked.

Do the steps in this order. Never reset before recovering the dentries:

```bash
FS=cephfs
cephfs-journal-tool --rank=$FS:0 event recover_dentries summary
cephfs-journal-tool --rank=$FS:0 journal reset --yes-i-really-really-mean-it
cephfs-table-tool $FS:0 reset session
ceph mds repaired $FS:0
ceph fs set $FS joinable true
ceph tell mds.$FS:0 scrub start / recursive,repair,force
```

On Tentacle and Umbrella add `--max-rss BYTES` to `recover_dentries` when the journal is large; the tool can use a lot of memory.

`Lab output (19.2.3)`

```text
old journal was 4194304~82197
new journal start will be 8388608 (4112107 bytes past old end)
done
$ ceph health detail
HEALTH_OK
# the root directory held 20 files before
5 ['.', '..', 'f0', 'f1', 'f2']
```

Seventeen of twenty files were gone from the directory, and the cluster was `HEALTH_OK`. Their data was still in the data pool.

### Rebuild missing metadata from the data pool

The scan tools can bring such files back, without their names. They go to `lost+found`, named by inode number:

```bash
FS=cephfs
ceph fs fail $FS
cephfs-data-scan init --filesystem $FS
cephfs-data-scan scan_extents --filesystem $FS cephfs_data
cephfs-data-scan scan_inodes --filesystem $FS cephfs_data
cephfs-data-scan scan_links --filesystem $FS
ceph fs set $FS joinable true
```

Run each phase to its end before the next. On a big pool this takes days; use several workers with
`--worker_n` and `--worker_m`.

`Lab output (19.2.3)`

```text
/lost+found 19 ['.', '..', '100000001fb', '100000001fc'...
100000001fb  b'hello 7'
```

All 17 files returned with their content. Afterwards the cluster went to `HEALTH_ERR` with `MDS_DAMAGE` for entries in `lost+found`: copy the
files out, then restore the original names from backup lists or content.

### Damage that does not stop service

```bash
ceph tell mds.cephfs:0 damage ls
ceph tell mds.cephfs:0 scrub start /path/to/dir recursive,repair
ceph tell mds.cephfs:0 scrub status
```

The damage table shows paths. Restore those from a snapshot or a backup. `ceph tell mds.cephfs:0 damage rm ID` only removes the
entry, it repairs nothing.

### File system map lost with the monitors

After a [monitor rebuild](mon-quorum-loss.md#no-monitor-survives) the pools exist, but not the file system. `--recover` is essential:
without it a new, empty root would overwrite the old one.

> **STOP — CONFIRM**
>
> - [ ] `ceph fs ls` is empty and no MDS is running.
> - [ ] The pool names are correct: metadata first, data second.
> - [ ] The file system had one active rank. Recovery with several ranks is not covered upstream.

```bash
ceph fs new cephfs cephfs_metadata cephfs_data --force --recover
ceph fs set cephfs joinable true
ceph fs status cephfs
```

This worked in the lab with all files intact. Add `--fscid ID` with the old ID if ceph-csi or other clients refer to it, then
set `max_mds`, extra data pools and other settings again. MDS keys must also be recreated.

## Validation

```bash
ceph fs status
ceph tell mds.cephfs:0 damage ls
ceph tell mds.cephfs:0 scrub status
```

Compare the file count with your backup catalogue. Do not trust `HEALTH_OK` here.

## Escalation

Upstream says it clearly: without expert knowledge of CephFS internals, get help before you use these tools. If any step fails, stop.
Do not try the next one.

## Official references

- [Advanced: Metadata repair tools](https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery-experts/)
- [Disaster recovery](https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/)
- [Recovering the file system after catastrophic Monitor store loss](https://docs.ceph.com/en/umbrella/cephfs/recover-fs-after-mon-store-loss/)
- [Troubleshooting](https://docs.ceph.com/en/umbrella/cephfs/troubleshooting/)
