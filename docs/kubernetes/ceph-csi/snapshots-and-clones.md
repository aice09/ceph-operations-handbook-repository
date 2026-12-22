---
title: "ceph-csi snapshots, restores and clones"
doc_type: guide
classification: CAUTION
applies_to: "ceph-csi v3.18.2; external-snapshotter v8.7.1 (CRDs and controller); Kubernetes v1.34-1.36"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi snapshots, restores and clones

> **CAUTION** — a snapshot of a PVC that is being written can be crash-consistent at best. Take snapshots and clones
> when the application is quiet or has flushed its data. Deleting a snapshot that still backs a restore or clone is
> refused or leaves a dependency behind; check before you delete.

Snapshots need three things: the `snapshot.storage.k8s.io/v1` CRDs, the snapshot controller, and the ceph-csi
`csi-snapshotter` sidecar (already in the driver chart). A `VolumeSnapshotClass` must name the driver and the
`clusterID`. Restores and clones are normal PVCs with a `dataSource`.

## Snapshot controller and CRDs

Install the CRDs and the controller from the same external-snapshotter tag. Two tags matter here:

- The ceph-csi v3.18.2 chart and its `build.env` pin the sidecar to `csi-snapshotter:v8.6.0`. The upstream docs ask for
  sidecar, controller and CRDs at the same version.
- The external-snapshotter tree reviewed for this handbook is v8.7.1. Its controller manifest also references
  `snapshot-controller:v8.6.0`.

Recommendation: use one tag for all three. For ceph-csi v3.18.2, use v8.6.0, which matches the tested sidecar. Use v8.7.1
only after you have tested it. UNVERIFIED: whether the v8.7.1 CRDs and controller work with the v8.6.0 sidecar; the
sources do not test that pairing.

```bash
git clone https://github.com/kubernetes-csi/external-snapshotter.git
cd external-snapshotter
git checkout v8.6.0
kubectl kustomize client/config/crd | kubectl create -f -
kubectl -n kube-system kustomize deploy/kubernetes/snapshot-controller | kubectl create -f -
kubectl get crds | grep snapshot
```

The snapshotter README says the controller manifests deploy to `default` for testing. Use `kube-system` or your own
system namespace for real clusters. Do not install the `csi-snapshotter` hostpath example under `deploy/kubernetes/csi-snapshotter`:
it is a demo driver.

The CRDs are served at `snapshot.storage.k8s.io/v1`. The v1beta1 API is deprecated in external-snapshotter 4.1 and later.
Use `v1` in every manifest.

## Snapshot classes

[`volumesnapshotclass.yaml`](../../../examples/kubernetes/ceph-csi/rbd/volumesnapshotclass.yaml) for RBD:

| Parameter | Value |
|---|---|
| `driver` | `rbd.csi.ceph.com` (or `cephfs.csi.ceph.com`) |
| `parameters.clusterID` | Same as the StorageClass |
| `parameters.snapshotNamePrefix` | Optional; default `csi-snap-` |
| `parameters.csi.storage.k8s.io/snapshotter-secret-name` and `-namespace` | The CephX Secret |
| `deletionPolicy` | `Delete` (remove the Ceph snapshot with the VolumeSnapshotContent) or `Retain` |

## Create, restore and clone

```bash
kubectl create -f volumesnapshotclass.yaml
kubectl -n APP_NAMESPACE create -f volumesnapshot.yaml
kubectl -n APP_NAMESPACE get volumesnapshot rbd-pvc-snapshot
```

A snapshot is `READYTOUSE true` when the controller and driver have created it. Restore it to a new PVC with
[`pvc-restore.yaml`](../../../examples/kubernetes/ceph-csi/rbd/pvc-restore.yaml), whose `dataSource.kind` is
`VolumeSnapshot`. The restore size must be at least the snapshot's `RESTORESIZE`.

Clone a PVC with [`pvc-clone.yaml`](../../../examples/kubernetes/ceph-csi/rbd/pvc-clone.yaml) (`dataSource.kind:
PersistentVolumeClaim`). The source and the clone must be in the same namespace.

Upstream RBD clone rule (from `docs/snap-clone.md`): cloning into a different pool (the StorageClass `pool`) or a
different `radosNamespace` is not supported. The clone can be created but flattening later fails, because the child is
looked up in the source pool and namespace. A different `dataPool` in the same pool and namespace is supported. To
move data to another pool, snapshot the source and restore into a StorageClass that names the destination pool.

## Clone depth and snapshot limits

The RBD provisioner flattens images whose clone chain is too deep. The chart values and driver flags:

| Setting | Chart key | Default |
|---|---|---|
| Hard limit on nested clones before flatten | `provisioner.hardMaxCloneDepth` (`--rbdhardmaxclonedepth`) | 8 |
| Soft limit on nested clones before flatten | `provisioner.softMaxCloneDepth` (`--rbdsoftmaxclonedepth`) | 4 |
| Snapshots per image before flatten | `provisioner.maxSnapshotsOnImage` (`--maxsnapshotsonimage`) | 450 |
| Minimum snapshots before flatten is triggered | `provisioner.minSnapshotsOnImage` | 250 |
| Skip forced flatten on kernels that map deep-flatten images | `--skipforceflatten` | false |

A flatten copies the whole image, so it costs time and capacity. Plan snapshot schedules to stay well under the limits.

A direct clone leaves a `-temp` image between the source and the clone. Check the chain with `rbd children`:

```bash
POOL=kubernetes
IMAGE=csi-vol-REPLACE_WITH_SOURCE_UUID
rbd children --all "$POOL/$IMAGE"
```

Lab output (19.2.3):

```text
$ rbd children --all kubernetes/csi-vol-1eb6ca65-3c41-4b9e-8e11-816f8ead1f94
kubernetes/csi-snap-6657407c-0dec-4f22-afe8-557809fdf269
kubernetes/csi-vol-69c59648-5af3-4952-b26c-482c4fd1aa7b-temp
```

The snapshot is an image. The `-temp` image belongs to the clone and must not be removed by hand. Kubernetes lets you delete
the source claim first: the image then waits in the RBD trash for its children.

## CephFS snapshots

CephFS snapshots use the same classes and restore flow with `driver: cephfs.csi.ceph.com`. The CephFS
`VolumeSnapshotClass` needs the same `clusterID` and the CephFS Secret. The CephFS volume group snapshot is alpha
(see [compatibility.md](compatibility.md)); the chart's `enableVolumeGroupSnapshots` is `false` by default.

## Deleting snapshots

Delete the restored PVCs first, then the VolumeSnapshot, and only then the class. With `deletionPolicy: Delete`, the
Ceph snapshot is deleted with its VolumeSnapshotContent. Snapshots that a clone still depends on cannot be removed
safely. [removal.md](removal.md) has the order of operations.

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/snap-clone.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/values.yaml>
- <https://github.com/kubernetes-csi/external-snapshotter/tree/v8.7.1>
- <https://kubernetes.io/docs/concepts/storage/volume-snapshots/>
