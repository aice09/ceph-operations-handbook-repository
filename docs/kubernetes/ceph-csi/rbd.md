---
title: "RBD volumes in Kubernetes"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# RBD volumes in Kubernetes

An RBD volume is one image, formatted and mounted on one node at a time. It is the default choice for databases and anything that wants its own disk. This page is CRITICAL only because of its [deletion section](#delete).

## StorageClass

Full file: [`rbd/storageclass.yaml`](../../../examples/kubernetes/rbd/storageclass.yaml). It defines `csi-rbd-sc` (reclaim policy `Delete`) and `csi-rbd-retain` (`Retain`, xfs).

| Parameter | Meaning |
|---|---|
| `clusterID` | Entry in the `ceph-csi-config` ConfigMap |
| `pool` | Pool for image metadata, and for data unless `dataPool` is set |
| `dataPool` | Erasure-coded pool for data; needs overwrites enabled, see [data pools](../../storage/rbd/images.md) |
| `imageFeatures` | Comma-separated. Must be supported by the node kernels |
| `csi.storage.k8s.io/fstype` | `ext4` or `xfs` |
| `mkfsOptions` | Replaces the driver's default format options |
| `mounter` | Empty for krbd, `rbd-nbd` for the userspace client (Alpha) |
| `mapOptions`, `unmapOptions` | For example `krbd:queue_depth=1024` |
| `encrypted`, `encryptionKMSID` | [Encryption](security.md#encryption) |
| `volumeNamePrefix` | Default `csi-vol-`; keep it, the tools here rely on it |
| `stripeUnit`, `stripeCount`, `objectSize` | Rarely needed |

StorageClass parameters are immutable and are copied into each PV. To change one, create a new class; existing volumes keep their settings.

### Image features

Features depend on each other: `exclusive-lock` ← `object-map` ← `fast-diff`. Lab output (19.2.3) from the driver when `fast-diff` stands alone:

```text
InvalidArgument desc = feature fast-diff requires object-map to be set
```

The class here uses `layering,exclusive-lock,object-map,fast-diff,deep-flatten`, so `rbd du` and incremental exports are quick. If one node kernel lacks a feature, use `layering` only. Leaving `imageFeatures` out also works; the image then gets the Ceph defaults.

### File system type

| | ext4 | xfs |
|---|---|---|
| Shrink | Offline only, and not through CSI | Never |
| Small random I/O, databases | Good | Good |
| Large files, parallel writers | Good | Better |
| Restore a snapshot beside its source on one node | Works | Works; ceph-csi mounts with `nouuid` |

`mountOptions: [discard]` returns freed blocks to Ceph as files are deleted. The alternative is a scheduled [space reclaim](operations.md#reclaiming-space).

## Create and use a volume

Files: [`rbd/pvc.yaml`](../../../examples/kubernetes/rbd/pvc.yaml), [`rbd/pod.yaml`](../../../examples/kubernetes/rbd/pod.yaml).

```bash
kubectl apply -f examples/kubernetes/workloads/namespace.yaml
kubectl apply -f examples/kubernetes/rbd/pvc.yaml
kubectl -n storage-demo wait --for=jsonpath='{.status.phase}'=Bound pvc/rbd-pvc --timeout=60s
kubectl apply -f examples/kubernetes/rbd/pod.yaml
kubectl -n storage-demo wait --for=condition=Ready pod/rbd-pod --timeout=180s
kubectl -n storage-demo exec rbd-pod -- sh -c 'cat /data/started; df -h /data'
```

Find the image and look at it from the Ceph side:

```bash
PV=$(kubectl -n storage-demo get pvc rbd-pvc -o jsonpath='{.spec.volumeName}')
kubectl get pv "$PV" -o json | jq -r '.spec.csi.volumeAttributes | "\(.pool)/\(.imageName)"'
```

```bash
IMAGE=kubernetes/csi-vol-REPLACE_WITH_UUID
rbd info "$IMAGE"
rbd status "$IMAGE"
rbd du "$IMAGE"
```

`rbd status` shows a watcher while the image is mapped. The watcher address is the node's IP address.

Lab output (19.2.3), an unmapped image:

```text
$ rbd status kubernetes/csi-vol-29226545-1991-4b86-b6cd-1a21b53fef10
Watchers: none
$ rbd du kubernetes/csi-vol-29226545-1991-4b86-b6cd-1a21b53fef10
NAME                                          PROVISIONED  USED
csi-vol-29226545-1991-4b86-b6cd-1a21b53fef10      100 MiB   0 B
```

Images are thin: the pool fills as data is written, not as claims are made. Watch pool usage, because one full pool stops every volume in it.

## Volume modes and access modes

| Access mode | `volumeMode: Filesystem` | `volumeMode: Block` |
|---|---|---|
| `ReadWriteOnce` (one node) | Yes | Yes |
| `ReadWriteOncePod` (one pod) | Yes | Yes |
| `ReadOnlyMany` | Only from a snapshot or clone source | Same |
| `ReadWriteMany` | **No** | Yes, for software that coordinates writers itself (KubeVirt live migration, cluster file systems) |

An ext4 or xfs mounted read-write on two nodes is destroyed, so the driver refuses. Lab output (19.2.3):

```text
InvalidArgument desc = multi node access modes are only supported on rbd `block` type volumes
```

If you need a shared file system, use [CephFS](cephfs.md).

`ReadWriteOnce` limits **nodes**, not pods. Two pods on the same node can both write. Use `ReadWriteOncePod` for databases; the scheduler then keeps a second pod Pending.

Raw block with RWOP: [`rbd/block-rwop.yaml`](../../../examples/kubernetes/rbd/block-rwop.yaml). Note `volumeDevices` and `devicePath` in place of `volumeMounts` and `mountPath`.

## Expand, snapshot, clone

Growing is one patch; shrinking is impossible.

```bash
kubectl -n storage-demo patch pvc rbd-pvc --type merge \
  -p '{"spec":{"resources":{"requests":{"storage":"10Gi"}}}}'
kubectl -n storage-demo get pvc rbd-pvc -w
```

Details, snapshot objects and restore: [snapshots, clones and expansion](snapshots-clones-expansion.md).

## Use an existing image (static PV)

[`rbd/static-pv.yaml`](../../../examples/kubernetes/rbd/static-pv.yaml) exposes an image you created yourself. The rules:

- `volumeHandle` equals the image name, and `staticVolume: "true"` is set.
- The reclaim policy is `Retain`; the driver does not delete static images.
- The size in the PV is a label. Resize with `rbd resize`, then grow the file system yourself.
- No CSI snapshots or clones, and no `controllerPublishSecretRef`.
- Make sure nothing else has the image mapped: `rbd status kubernetes/legacy-data` shows no watchers.

## Delete

> **STOP — CONFIRM**
>
> With reclaim policy `Delete`, deleting a PVC deletes the image and its data. Ceph has no undo for this.
>
> - [ ] The claim's namespace and name are the ones you mean: `kubectl config current-context` is right.
> - [ ] `kubectl get pv` shows the reclaim policy you expect.
> - [ ] A restored and checked backup exists, or the data is worthless.
> - [ ] The owner of the application agreed.

If you are not sure, switch the PV to `Retain` first. This works at any time and is the cheapest protection there is:

```bash
PV=$(kubectl -n storage-demo get pvc rbd-pvc -o jsonpath='{.spec.volumeName}')
kubectl patch pv "$PV" -p '{"spec":{"persistentVolumeReclaimPolicy":"Retain"}}'
```

Then delete the pod before the claim:

```bash
kubectl -n storage-demo delete pod rbd-pod
kubectl -n storage-demo delete pvc rbd-pvc
```

A claim that is still used stays in `Terminating` until its pods are gone; that is protection, not an error. With `Retain` the PV becomes `Released`, and both image and bookkeeping remain in Ceph. To use the data again, create a new claim after you clear the old reference:

```bash
PV=pvc-REPLACE_WITH_PV_UID
kubectl patch pv "$PV" --type json -p '[{"op":"remove","path":"/spec/claimRef"}]'
```

The PV becomes `Available`; set `volumeName: <that PV>` and the same storage class in the new claim. To dispose of the image for good, follow [orphaned images](troubleshooting.md#orphaned-rbd-images).

In the lab, deleting a volume that still had a snapshot succeeded: the driver moved the image to the RBD trash, where it stayed until its children were gone. An image missing from `rbd ls` may therefore still use space; check `rbd trash ls -l kubernetes`.

## Official references

- [Example RBD StorageClass](https://github.com/ceph/ceph-csi/blob/v3.18.2/examples/rbd/storageclass.yaml)
- [Static PVCs](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/static-pvc.md)
- [rbd(8)](https://docs.ceph.com/en/umbrella/man/8/rbd/)
