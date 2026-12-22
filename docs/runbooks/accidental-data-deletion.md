---
title: "Accidental deletion of files, images or objects"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Accidental deletion of files, images or objects

## Impact and data-loss risk

What can be recovered depends on what was switched on **before** the mistake: snapshots, trash or versioning.
Replication does not protect against deletion. It copies the deletion to every replica.

| Deleted | Can it be recovered |
|---|---|
| RBD image moved to the trash | Yes, until it is purged |
| RBD image removed with `rbd rm` | No: restore from a backup or a mirror |
| Data inside an RBD image | From an RBD snapshot |
| CephFS file | From a `.snap` directory |
| CephFS subvolume removed with its snapshots kept | From those snapshots |
| S3 object in a versioned bucket | Yes: remove the delete marker |
| S3 object in an unversioned bucket | No |
| RADOS object | No |

> **STOP — CONFIRM** before any restore that overwrites current data:
>
> - [ ] Purge schedules and lifecycle rules that could remove the recoverable copy are paused.
> - [ ] The image or file is unmapped or closed on all clients.
> - [ ] A copy of the current state is taken first, and the owner accepts losing the changes since the snapshot.

## Decision tree

```mermaid
flowchart TD
  A[Data deleted] --> B[Pause writers and purge schedules]
  B --> C{Type}
  C -- RBD --> D{In the trash}
  D -- yes --> E[Restore from the trash]
  D -- no --> F{Snapshot exists}
  F -- yes --> G[Clone the snapshot and copy back]
  F -- no --> Z[Mirror or backup]
  C -- CephFS --> H{Snapshot has the file}
  H -- yes --> I[Copy from the .snap directory]
  H -- no --> Z
  C -- S3 --> J{Bucket versioned}
  J -- yes --> K[Delete the delete marker]
  J -- no --> Z
```

## Diagnosis

```bash
POOL=rbd
rbd trash ls -l $POOL
rbd trash purge schedule list --pool $POOL
rbd snap ls $POOL/vol
ls -la /mnt/cephfs/projects/.snap/
```

`Lab output (19.2.3)`: `rbd trash ls -l` for an image that was moved to the trash, and whose snapshot is protected:

```text
ID            NAME  SOURCE  DELETED_AT                STATUS                                    PARENT
275b4fdf8318  vol   USER    Tue Dec 22 18:20:13 2026  protected until Mon Jan  4 23:59:59 2027
```

The ID in the first column is what `rbd trash restore` needs.

## Remediation

### RBD image in the trash

Stop the purge schedule for the pool first, so the image is not purged while you restore it. Then restore by ID:

```bash
POOL=rbd
IMAGE_ID=275b4fdf8318
rbd trash purge schedule remove --pool $POOL 1d
rbd trash restore -p $POOL $IMAGE_ID
rbd ls $POOL
```

The interval in `rbd trash purge schedule remove` must match the interval that was added. Check the value with
`rbd trash purge schedule list --pool $POOL` before running it.

### Data inside an RBD image

Prefer a clone over a rollback. A rollback overwrites the current image, including everything written since the snapshot.
Clone the snapshot, map the clone, and copy back what is needed:

```bash
rbd snap ls rbd/vol
rbd clone rbd/vol@s1 rbd/vol-restore
rbd map rbd/vol-restore
```

If `rbd clone` answers `parent snapshot must be protected`, protect the snapshot first with `rbd snap protect rbd/vol@s1`, then
clone again.

Mount the clone read-only, copy the files back, unmap the clone, and remove it when you are done.

A rollback is right only when the whole image must go back to the snapshot:

> **STOP — CONFIRM**
>
> - [ ] The image is unmapped on all clients: `rbd status rbd/vol` shows no watchers.
> - [ ] A snapshot of the **current** state exists: `rbd snap create rbd/vol@before-rollback`.
> - [ ] The owner accepts losing all changes since the snapshot.

```bash
rbd snap rollback rbd/vol@s1
```

### CephFS

Copy the file out of the snapshot directory. Do not move it: snapshot directories are read-only.

```bash
cp -a /mnt/cephfs/projects/.snap/daily-2026-12-21/report /mnt/cephfs/projects/
```

### S3

List the versions of the object, and delete the delete marker that hides the older version:

```bash
aws s3api list-object-versions --bucket example-bucket --prefix report.pdf
aws s3api delete-object --bucket example-bucket --key report.pdf --version-id DELETE_MARKER_VERSION_ID
```

Pause lifecycle rules that expire old versions while you work. Versioning protects against accidents, not against a user who
can delete versions. For that, use the protections in [lifecycle and versioning](../storage/rgw/lifecycle-and-versioning.md).

### No snapshot, no trash

Restore from a backup. Ceph has no tool that brings back deleted RADOS objects.

## Prevention

Turn on trash for removed RBD images, with an expiry, and schedule purges:

```bash
rbd config pool set rbd rbd_move_to_trash_on_remove true
rbd config pool set rbd rbd_move_to_trash_on_remove_expire_seconds 604800
rbd trash purge schedule add --pool rbd 1d
```

Add [CephFS snapshot schedules](../storage/cephfs/snapshots.md) and bucket versioning. An image that has snapshots cannot be
removed by mistake: `rbd rm` refuses with `image has snapshots`, and the snapshots must be removed first.

## Validation

Check the restored data with the application: checksums, a file system check on the clone, or a database consistency check.

## Escalation

Escalate at once if a purge schedule or lifecycle rule may still be running, or if the deletion looks malicious.

## Official references

- [RBD snapshots](https://docs.ceph.com/en/umbrella/rbd/rbd-snapshot/)
- [rbd manual page](https://docs.ceph.com/en/umbrella/man/8/rbd/)
- [CephFS snapshots](https://docs.ceph.com/en/umbrella/cephfs/snapshots/)
- [Snapshot scheduling module](https://docs.ceph.com/en/umbrella/cephfs/snap-schedule/)
