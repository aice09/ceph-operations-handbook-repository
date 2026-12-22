---
title: "Snapshots, clones and expansion"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Snapshots, clones and expansion

## What each operation costs

| Operation | RBD | CephFS |
|---|---|---|
| Snapshot | Fast; stored as a clone image `csi-snap-UUID` | Fast; a directory snapshot |
| Restore to a writable claim | Fast, copy-on-write | **Full copy**, time grows with data |
| Restore to `ReadOnlyMany` | Fast | Constant time, mounts the snapshot itself |
| Clone a claim directly | Fast, through a temporary image | Snapshot plus full copy |
| Expand | Image grows, then the node grows the file system | Quota changes |

Snapshots live in the same Ceph cluster and pool. They protect against a bad deployment, not against losing the cluster. For that see [backup and restore jobs](workloads.md#backup-and-restore).

## Install the snapshot controller once per cluster

ceph-csi ships the sidecar only. The CRDs and the snapshot-controller are shared by all CSI drivers, and many distributions already include them. Check first:

```bash
kubectl get crd | grep snapshot.storage.k8s.io
kubectl get pods -A | grep snapshot-controller
```

If nothing is there:

```bash
VERSION=v8.7.1
git clone --depth 1 --branch "$VERSION" https://github.com/kubernetes-csi/external-snapshotter.git
cd external-snapshotter
kubectl kustomize client/config/crd | kubectl create -f -
kubectl kustomize deploy/kubernetes/snapshot-controller | kubectl create -f -
kubectl -n kube-system rollout status deploy/snapshot-controller
```

The v8.7.1 tag still deploys the image `snapshot-controller:v8.6.0`, which is the version of the ceph-csi sidecar. Keep CRDs, controller and sidecar on matching versions, as ceph-csi asks. To upgrade CRDs use `kubectl replace`, never delete: deleting the CRD deletes every VolumeSnapshot object, and with `deletionPolicy: Delete` also the snapshots in Ceph.

Then create the classes:

```bash
FSID=REPLACE_WITH_FSID
for f in rbd cephfs; do
  sed "s/REPLACE_WITH_FSID/$FSID/" "examples/kubernetes/snapshots/$f-snapshotclass.yaml" | kubectl apply -f -
done
```

`deletionPolicy: Retain` keeps the Ceph snapshot when the Kubernetes object goes away. Use it for snapshots you rely on, and accept that someone must clean up.

## Consistency

A snapshot captures what has reached Ceph. Data in the node's page cache or in the application is not in it.

| Level | How |
|---|---|
| Crash-consistent | Snapshot a running pod. A journaling file system and a database with a write-ahead log recover, as after a power loss |
| Clean | Stop the pod, snapshot, start the pod |
| Several volumes at one instant | [Volume group snapshot](advanced.md#volume-group-snapshots) |

Upstream recommends snapshots while the claim is not in use.

## RBD

[`snapshots/rbd-snapshot-restore-clone.yaml`](../../../examples/kubernetes/snapshots/rbd-snapshot-restore-clone.yaml) contains a VolumeSnapshot, a claim restored from it, and a direct clone.

```bash
kubectl apply -f examples/kubernetes/snapshots/rbd-snapshot-restore-clone.yaml
kubectl -n storage-demo wait --for=jsonpath='{.status.readyToUse}'=true \
  volumesnapshot/rbd-pvc-snap --timeout=120s
kubectl -n storage-demo get volumesnapshot,pvc
```

Rules:

- The new claim is at least as large as the source.
- A direct clone must use the same pool and RADOS namespace. To move to another pool, restore from a snapshot.
- `volumeMode` stays the same.

What it creates in Ceph. Lab output (19.2.3):

```text
$ rbd children --all kubernetes/csi-vol-1eb6ca65-3c41-4b9e-8e11-816f8ead1f94
kubernetes/csi-snap-6657407c-0dec-4f22-afe8-557809fdf269
kubernetes/csi-vol-69c59648-5af3-4952-b26c-482c4fd1aa7b-temp
```

The snapshot is an image. The clone has a `-temp` image between source and clone; it belongs to the clone and must not be removed by hand. Kubernetes lets you delete the source claim first: the image waits in the RBD trash for its children.

Long clone chains slow reads, so the driver flattens in the background: soft limit 4, hard limit 8 levels. The limit for snapshots on one image is 450, where flattening starts and requests may be refused until it catches up. Keep fewer.

## CephFS

[`snapshots/cephfs-snapshot-restore.yaml`](../../../examples/kubernetes/snapshots/cephfs-snapshot-restore.yaml) shows both restore forms.

- **Writable restore** (`ReadWriteMany`): Ceph copies all files. The claim stays Pending with `clone from snapshot is pending`, and the sidecar retries. This is normal.
- **Read-only view** (`ReadOnlyMany`): the claim mounts the snapshot. Nothing is copied.

Watch a copy:

```bash
ceph fs clone status cephfs csi-vol-REPLACE_WITH_NEW_UUID --group_name csi
ceph config get mgr mgr/volumes/max_concurrent_clones
```

Only a few clones run at a time; the setting above is the limit. More of them load MDS and OSDs.

A read-only view keeps its snapshot alive. The driver tracks this, and the Ceph snapshot disappears after the last user does.

## Restore a volume in place

Kubernetes cannot roll a claim back. Restore beside it and switch:

1. Scale the workload to zero.
2. Create a claim from the snapshot and wait until it is Bound.
3. Start a temporary pod on it and check the data.
4. Point the workload at the new claim. A StatefulSet expects fixed names (`data-kv-0`): set both PVs to `Retain`, delete the old claim, clear `claimRef` on the restored PV, and create a claim with the expected name and `volumeName`.
5. Keep the old PV until the application owner confirms.

## Expansion

Requirements: `allowVolumeExpansion: true` in the class and the `controller-expand-secret` parameters. Classes can be patched to allow expansion later; the secret reference is copied into PVs at creation, so volumes made without it need it added by hand.

```bash
NS=storage-demo
PVC=rbd-pvc
SIZE=20Gi
kubectl -n "$NS" patch pvc "$PVC" --type merge \
  -p "{\"spec\":{\"resources\":{\"requests\":{\"storage\":\"$SIZE\"}}}}"
kubectl -n "$NS" get pvc "$PVC" -o jsonpath='{.status.capacity.storage}{"\n"}{.status.conditions}{"\n"}'
```

| State | Meaning |
|---|---|
| Condition `Resizing` | Controller is growing the image |
| Condition `FileSystemResizePending` | Image grown; waits for a pod to mount the volume |
| `capacity` equals the request | Done |

RBD needs the node step, so an unused claim stays at `FileSystemResizePending` until a pod starts. In a running pod the file system grows online, without restart.

You cannot shrink. If you asked for too much and the expansion *failed*, current Kubernetes versions let you lower the request again to a value above the actual size. If it succeeded, copy the data to a smaller volume.

A StatefulSet's `volumeClaimTemplates` is immutable: patch each claim, then recreate the StatefulSet object with `kubectl delete sts NAME --cascade=orphan` and the new template, which leaves pods and claims in place.

## Official references

- [Snapshots and clones](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/snap-clone.md)
- [Expanding PVCs](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/expand-pvc.md)
- [external-snapshotter v8.7.1](https://github.com/kubernetes-csi/external-snapshotter/blob/v8.7.1/README.md)
