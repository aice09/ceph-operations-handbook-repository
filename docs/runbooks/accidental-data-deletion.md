---
title: "Accidental deletion of files, images or objects"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Accidental deletion of files, images or objects

## Impact and data-loss risk

Depends on what was switched on **before** the mistake: snapshots, trash or versioning. Replication does not protect against deletion;
it deletes three copies.

| Deleted | Can it be recovered? |
|---|---|
| RBD image moved to trash | Yes, until purged |
| RBD image removed with `rbd rm` | No (backup or mirror) |
| Data inside an RBD image | From an RBD snapshot |
| CephFS file | From `.snap` |
| CephFS subvolume with `--retain-snapshots` | From its snapshots |
| S3 object in a versioned bucket | Yes: remove the delete marker |
| S3 object without versioning | No |
| RADOS object | No |

## Decision tree

```mermaid
flowchart TD
  A[Data deleted] --> B[Stop writers and purge schedules]
  B --> C{Type}
  C -- RBD --> D{In trash?}
  D -- yes --> E[trash restore]
  D -- no --> F{Snapshot?}
  F -- yes --> G[Clone the snapshot, copy back]
  F -- no --> Z[Mirror or backup]
  C -- CephFS --> H{.snap has it?}
  H -- yes --> I[Copy from .snap]
  H -- no --> Z
  C -- S3 --> J{Versioning?}
  J -- yes --> K[Delete the marker]
  J -- no --> Z
```

## Diagnosis

```bash
POOL=rbd
rbd trash ls -l $POOL
rbd trash purge schedule ls --pool $POOL
rbd snap ls $POOL/vol
ls -la /mnt/cephfs/projects/.snap/
```

`Lab output (19.2.3)`

```text
ID            NAME  SOURCE  DELETED_AT                STATUS                                    PARENT
275b4fdf8318  vol   USER    Tue Dec 22 18:20:13 2026  protected until Mon Jan  4 23:59:59 2027
```

## Remediation

### RBD image in the trash

```bash
POOL=rbd
rbd trash purge schedule rm --pool $POOL
rbd trash restore -p $POOL 275b4fdf8318
rbd ls $POOL
```

### Data inside an image

Prefer a clone over a rollback. A rollback overwrites the current image, including everything written since the snapshot:

```bash
rbd snap ls rbd/vol
rbd clone --rbd-default-clone-format 2 rbd/vol@s1 rbd/vol-restore
rbd map rbd/vol-restore
```

Mount the clone read-only, copy the files back, unmap it and remove it. Without the option, a
cluster whose `require-min-compat-client` is older than `mimic` answers `parent snapshot must be protected`, as our lab did.

A rollback is right only when the whole image must go back:

> **STOP — CONFIRM**
>
> - [ ] The image is unmapped on all clients: `rbd status rbd/vol` shows no watchers.
> - [ ] A snapshot of the **current** state was taken.
> - [ ] The owner accepts losing all changes since the snapshot.

```bash
rbd snap create rbd/vol@before-rollback
rbd snap rollback rbd/vol@s1
```

### CephFS

```bash
cp -a /mnt/cephfs/projects/.snap/daily-2026-12-21/report /mnt/cephfs/projects/
```

No `mv`: snapshots are read-only.

### S3

```bash
aws s3api list-object-versions --bucket example-bucket --prefix report.pdf
aws s3api delete-object --bucket example-bucket --key report.pdf --version-id DELETE_MARKER_VERSION_ID
```

Pause lifecycle rules that expire old versions. Object lock is the only protection against a user with delete rights:
[object lock](../storage/rgw/object-lock.md).

### No snapshot, no trash

Restore from backup. Ceph has no tool that brings back deleted RADOS objects.

### Prevention

```bash
rbd config pool set rbd rbd_move_to_trash_on_remove true
rbd config pool set rbd rbd_move_to_trash_on_remove_expire_seconds 604800
rbd trash purge schedule add --pool rbd 1d
```

Add [CephFS snapshot schedules](../storage/cephfs/snapshots.md) and bucket versioning. An image that has snapshots cannot be removed by
mistake: `rbd: image has snapshots - these must be deleted with 'rbd snap purge' before the image can be removed`.

## Validation

Check the restored data with the application: checksums, `fsck -n` on the clone, database consistency check.

## Escalation

Escalate at once if purge schedules or lifecycle rules may still be running, or if the deletion looks malicious.

## Official references

- [Snapshots](https://docs.ceph.com/en/umbrella/rbd/rbd-snapshot/)
- [rbd -- manage rados block device (RBD) images](https://docs.ceph.com/en/umbrella/man/8/rbd/)
- [CephFS Snapshots](https://docs.ceph.com/en/umbrella/cephfs/snapshots/)
- [Snapshot Scheduling Module](https://docs.ceph.com/en/umbrella/cephfs/snap-schedule/)
