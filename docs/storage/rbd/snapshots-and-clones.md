---
title: "RBD snapshots, protection and clones"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RBD snapshots, protection and clones

> **CRITICAL** — `snap rollback` overwrites the current contents of the image with the snapshot, and the data written
> since the snapshot is lost. `snap rm` and `snap purge` cannot be undone. Take a fresh snapshot before any rollback.

## Applicable versions

All three series. Clone format is controlled by `rbd_default_clone_format` (`auto` uses format 2 when clients are
Mimic or newer). Format 2 lets a parent snapshot be removed while clones still exist.

## Snapshots

```bash
POOL=rbd-fast
IMAGE=vol-app01
rbd snap create $POOL/$IMAGE@before-upgrade
rbd snap ls $POOL/$IMAGE
rbd snap limit set $POOL/$IMAGE --limit 50
```

A snapshot is read-only and does not copy data at creation time. Space grows as the image changes. Use `rbd du` to see
the cost; it needs the `fast-diff` feature to be quick.

Snapshots are crash-consistent unless the guest filesystem is quiesced first. For databases, flush or freeze the
application before you snapshot.

## Rollback (destructive)

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The image has no mapped client, or the owner has stopped the consumer (VM, pod, host).
> - [ ] A new snapshot of the current state was taken, and its name is recorded in the change request.
> - [ ] The owner has accepted that data written after `$SNAP` is lost.
> - [ ] The rollback has been tried on a copy first when the image is larger than 1 TB.

```bash
SNAP=before-upgrade
rbd snap create $POOL/$IMAGE@pre-rollback-$(date +%Y%m%d%H%M)
rbd snap rollback $POOL/$IMAGE@$SNAP
```

## Removing snapshots

```bash
rbd snap rm $POOL/$IMAGE@$SNAP
rbd snap purge $POOL/$IMAGE
```

A snapshot that is protected cannot be removed. Unprotect it first, and only when no clone depends on it.

## Protect, clone and flatten

Clones are copy-on-write children of a protected snapshot. Use them for golden images, such as a base OS image copied
to many VM disks.

```bash
BASE=images/ubuntu-24.04
rbd snap create $BASE@golden
rbd snap protect $BASE@golden
rbd clone $BASE@golden $POOL/vm-web01
rbd children $BASE@golden
```

Flattening copies the parent's blocks into the clone and detaches it from the parent. After a flatten the clone no
longer needs the parent snapshot:

```bash
rbd flatten $POOL/vm-web01
rbd snap unprotect $BASE@golden       # only when rbd children shows nothing
```

Illustrative output:

```text
rbd: clone (images/ubuntu-24.04@golden) has children; unprotect refused
```

`rbd children` must return an empty list before `snap unprotect` will run. A long-lived clone should be flattened
during a quiet period, because flatten copies every block that is not yet in the clone.

## Clone formats

With format 1, the parent snapshot stays protected until every clone is removed or flattened. Format 2 removes that
restriction. Check the current setting with `ceph config get client rbd_default_clone_format`. Changing the default does
not change existing clones.

## Decision tree

```mermaid
flowchart TD
    A[Need a point in time] --> B{Revert the image or copy from it}
    B -->|Revert| C[Take a safety snapshot, confirm STOP block, roll back]
    B -->|Copy| D[Protect snapshot and clone]
    D --> E{Clone long lived}
    E -->|Yes| F[Flatten in a quiet window]
    E -->|No| G[Keep as copy-on-write child]
```

## Official references

- <https://docs.ceph.com/en/umbrella/rbd/rbd-snapshot/>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-config-ref/>
- <https://docs.ceph.com/en/umbrella/man/8/rbd/>
