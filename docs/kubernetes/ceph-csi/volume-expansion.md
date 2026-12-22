---
title: "ceph-csi volume expansion"
doc_type: guide
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Kubernetes v1.34-1.36; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi volume expansion

> **CAUTION** — expansion is one-way. A PVC cannot be shrunk, and an RBD image that has been expanded cannot be made
> smaller through Kubernetes. Expand by the amount you need, and check quota on the Ceph side first.

Expansion is driven by the `csi-resizer` sidecar (v2.2.1 in the v3.18.2 chart) through `ControllerExpandVolume`, then the
node plugin grows the filesystem. The steps below are the upstream steps.

## Prerequisites

- The StorageClass has `allowVolumeExpansion: true` (chart default, also in the examples).
- `csi.storage.k8s.io/controller-expand-secret-name` and `controller-expand-secret-namespace` are set in the
  StorageClass ([storageclasses.md](storageclasses.md)).
- Kubernetes: the upstream expand doc says filesystem expansion needs 1.15 or later, block expansion 1.16 or later, and
  the `ExpandCSIVolumes` gate. The gate text is historical; UNVERIFIED in these sources which release made the feature
  GA, so check the Kubernetes release notes for your version.
- The Ceph pool or filesystem has enough capacity and quota for the new size.

## Procedure

### RBD filesystem volume

1. Note the current size and check the mount.

   ```bash
   kubectl -n APP_NAMESPACE get pvc rbd-pvc
   kubectl -n APP_NAMESPACE exec -it POD_NAME -- df -h /var/lib/app
   ```

2. Edit the PVC and raise `spec.resources.requests.storage`.

   ```bash
   kubectl -n APP_NAMESPACE edit pvc rbd-pvc
   ```

3. Wait for the controller to expand the image. The PVC shows a condition `FileSystemResizePending` when the
   controller has finished and the node still needs to grow the filesystem. The message says it is waiting for the
   pod to restart or for the node to resize.

4. If the condition stays, restart the pod that mounts the volume. The kubelet resizes the filesystem on mount. Then
   check again inside the pod.

   ```bash
   kubectl -n APP_NAMESPACE get pvc rbd-pvc -o wide
   kubectl -n APP_NAMESPACE exec -it POD_NAME -- df -h /var/lib/app
   ```

The upstream expand doc shows the PVC `capacity` and the mount size both growing (for example 5G to 10G); those are the
two checks that count.

### RBD block volume

The application owns the device. Expand the PVC as above, then the application must detect the new device size. The
upstream doc has a block section; its steps are the same as the filesystem case up to the resize.

### CephFS

The upstream CephFS expand doc uses the same procedure: edit the PVC, then check `df -h` in the pod. CephFS size is a
subvolume quota, and the kernel and FUSE mounts reflect it. The upstream example changes a 5 GiB PVC to 10 GiB.

## Validation

- `kubectl get pvc` shows the new `CAPACITY`.
- The pod's `df -h` shows the new size for filesystem volumes.
- On Ceph, `rbd info POOL/IMAGE` (RBD) or `ceph fs subvolume info` (CephFS) shows the new size.

## Rollback

Expansion cannot be rolled back. Restore from a snapshot to a smaller PVC if you need a smaller volume, or move the data.
[snapshots-and-clones.md](snapshots-and-clones.md) shows the restore flow.

## Troubleshooting

- PVC stuck in `Resizing` with no progress: check the `csi-resizer` container logs in the provisioner pod:
  `kubectl -n NAMESPACE logs deploy/ceph-csi-rbd-provisioner -c csi-resizer` (the Rook troubleshooting page uses this
  form).
- `FileSystemResizePending` after a restart: check the node plugin logs on the node where the pod runs.
- Expansion denied by the controller with a secret error: the `controller-expand-secret` keys are missing from the
  StorageClass.

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/expand-pvc.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Ceph-CSI/ceph-csi-drivers.md>
