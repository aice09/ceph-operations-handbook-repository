---
title: "CephFS volumes, subvolume groups and subvolumes"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# CephFS volumes, subvolume groups and subvolumes

> **CRITICAL** — `ceph fs subvolume rm` deletes the subvolume's data. With `--force` it also deletes a subvolume that is
> in use if the mount still exists. Use `--retain-snapshots` when snapshots must survive. Check the subvolume and its
> consumers before every removal.

## What the abstractions are

- **Volume**: a CephFS file system plus its pools, managed by the `volumes` mgr module. Created with `ceph fs volume create`
  ([create a file system](create-filesystem.md)).
- **Subvolume group**: a directory level above subvolumes, used to apply policy (layout, quota, pinning) to many
  subvolumes at once. The default group is used when `--group_name` is omitted.
- **Subvolume**: an independent directory tree with its own quota, optional size limit and CephX access. This is the unit
  that Manila and the Ceph CSI driver use ([CSI on CephFS](../../kubernetes/ceph-csi/install-cephfs.md)).

The `volumes` module requires a CephX user with `mon 'allow r'` and `mgr 'allow rw'`
([user management](https://docs.ceph.com/en/umbrella/rados/operations/user-management/)).

## Applicable versions

All three series. Subvolume snapshot clones use the `snapshot_clone_no_wait` option. Subvolume group snapshots are no
longer supported in mainline CephFS; existing ones can be listed and removed.

## Subvolume groups

```bash
VOL=cephfs
ceph fs subvolumegroup create $VOL csi --pool_layout cephfs_data --mode 755
ceph fs subvolumegroup ls $VOL
ceph fs subvolumegroup getpath $VOL csi
ceph fs subvolumegroup info $VOL csi
```

Setting a group quota is a size limit on the whole group, applied as an extended attribute (see
[quotas and layouts](quotas-and-layouts.md)):

```bash
ceph fs subvolumegroup resize $VOL csi 10T --no_shrink
```

Pin a group to MDS ranks with `ceph fs subvolumegroup pin <vol> <group> distributed 1` when many subvolumes overload a
single MDS. The `distributed` pin spreads subvolumes across active ranks.

## Subvolumes

```bash
VOL=cephfs
GROUP=csi
SUB=app01-data
ceph fs subvolume create $VOL $SUB --group_name $GROUP --size 100G --mode 750
ceph fs subvolume getpath $VOL $SUB --group_name $GROUP
ceph fs subvolume info $VOL $SUB --group_name $GROUP
ceph fs subvolume ls $VOL --group_name $GROUP
```

Illustrative output:

```text
/volumes/csi/app01-data/4c2f0e8a-0000-4a6e-9d2d-6e3a10000001
```

Give a client access to a subvolume. The access level is `rw` or `r`:

```bash
ceph fs subvolume authorize $VOL $SUB app01 --group_name $GROUP --access_level=rw
ceph fs subvolume authorized_list $VOL $SUB --group_name $GROUP
```

`authorize` returns the client's key once. Store it in a secret file; do not paste it into tickets. To cut access, use
`deauthorize`, and `evict` to end a live session.

Resize without changing the data:

```bash
ceph fs subvolume resize $VOL $SUB 200G --group_name $GROUP --no_shrink
```

## Removing a subvolume (destructive)

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph fs subvolume authorized_list` shows no active consumers, or each consumer is stopped by its owner.
> - [ ] The owner has confirmed the data can be deleted. If not, snapshot it and use `--retain-snapshots`.
> - [ ] A snapshot or backup is recorded in the change request.
> - [ ] The subvolume name and group match what you intend to delete.

```bash
ceph fs subvolume rm $VOL $SUB --group_name $GROUP
ceph fs subvolume rm $VOL $SUB --group_name $GROUP --retain-snapshots
```

With `--retain-snapshots`, the subvolume is hidden but its snapshots remain. `ceph fs subvolume info` then shows state
`snapshot-retained`, and the subvolume can be recreated from its snapshots.

## Snapshots and clones

```bash
ceph fs subvolume snapshot create $VOL $SUB before-upgrade --group_name $GROUP
ceph fs subvolume snapshot ls $VOL $SUB --group_name $GROUP
ceph fs subvolume snapshot clone $VOL $SUB before-upgrade $SUB-restore --group_name $GROUP
ceph fs clone status $VOL $SUB-restore --group_name $GROUP
```

A clone runs in the background. `ceph fs clone status` shows `pending`, `in-progress` or `complete`. Cancel a clone
that is not wanted with `ceph fs clone cancel`; the partial target is then removed with `subvolume rm --force`, which is
destructive to that target.

> **UNVERIFIED** — the exact clone-cancel cleanup sequence on 21.2.2. The doc example shows `cancel` followed by `status`;
> confirm on a test volume that the partial clone directory is removed before reusing its name.

Snapshot-level details, including `snapshot protect`, are in [snapshots](snapshots.md).

## Decision tree

```mermaid
flowchart TD
    A[Need storage for an app] --> B{Shared policy across many}
    B -->|Yes| C[Subvolume group with quota and layout]
    B -->|No| D[Subvolume in default group]
    C --> E[Create subvolume, authorize client]
    D --> E
    E --> F{Removal later}
    F -->|Keep history| G[rm with --retain-snapshots]
    F -->|Gone| H[STOP block, then rm]
```

## Official references

- <https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/>
- <https://docs.ceph.com/en/umbrella/cephfs/file-layouts/>
- <https://docs.ceph.com/en/umbrella/cephfs/client-auth/>
