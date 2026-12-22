---
title: "ceph-csi workload patterns"
doc_type: guide
classification: SAFE
applies_to: "ceph-csi v3.18.2; Kubernetes v1.34-1.36; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi workload patterns

Pick the storage type from the access pattern, then pick the workload object. The manifests named below are in
[`examples/kubernetes/ceph-csi`](../../../examples/kubernetes/ceph-csi/rbd/pvc.yaml).

| Need | Storage | Access mode | Workload |
|---|---|---|---|
| One database replica per pod, its own disk | RBD (filesystem) | `ReadWriteOnce` | StatefulSet with `volumeClaimTemplates` |
| Several pods share one directory | CephFS | `ReadWriteMany` | Deployment with a shared PVC |
| Application manages its own block device | RBD (block) | `ReadWriteOnce` | Pod with `volumeDevices` |
| Only one pod at a time may use the volume, across the cluster | RBD or CephFS | `ReadWriteOncePod` (alpha) | Pod with a PVC of this mode |
| Scratch data that lives with one pod | RBD or CephFS | `ReadWriteOnce` | Generic ephemeral volume |

## StatefulSet with RBD

[`statefulset.yaml`](../../../examples/kubernetes/ceph-csi/rbd/statefulset.yaml) creates one PVC per replica, named
`data-<name>-<ordinal>`. Each volume is a separate RBD image. Scaling down does not delete the PVCs; their deletion
follows the StatefulSet's PVC retention settings and the `reclaimPolicy`. Read [removal.md](removal.md) before you scale
down a database.

Replicas on different nodes can each map one RBD image. An RBD image is `ReadWriteOnce`: it cannot be mounted by two
nodes at once, so do not share it between pods with a Deployment.

## Shared directory with CephFS

[`pvc-rwx.yaml`](../../../examples/kubernetes/ceph-csi/cephfs/pvc-rwx.yaml) and
[`deployment-rwx.yaml`](../../../examples/kubernetes/ceph-csi/cephfs/deployment-rwx.yaml) show two replicas mounting one
subvolume. CephFS is the only file type here that supports `ReadWriteMany`. The application must handle concurrent
writers; CephFS does not add locking for you.

If a pod stays on a node where a previous CephFS plugin pod was restarted, see [troubleshooting.md](troubleshooting.md)
for the stale-mount case.

## Raw block devices

A block PVC uses `volumeMode: Block` ([`pvc-block.yaml`](../../../examples/kubernetes/ceph-csi/rbd/pvc-block.yaml)). The
pod gets a device node instead of a filesystem. The upstream example pod declares the device with `volumeDevices`:

```yaml
spec:
  containers:
    - name: app
      image: REPLACE_WITH_IMAGE
      volumeDevices:
        - name: data
          devicePath: /dev/xvda
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: raw-block-pvc
```

The application writes to `devicePath`. Filesystem options (`mkfsOptions`, `fstype`) do not apply. Expansion still works
(see [volume-expansion.md](volume-expansion.md)); the application must re-read the device size.

An ext4 or xfs filesystem mounted read-write on two nodes is destroyed, so the driver refuses a multi-node access mode for a
filesystem volume. Lab output (19.2.3):

```text
InvalidArgument desc = multi node access modes are only supported on rbd `block` type volumes
```

`ReadWriteOnce` limits **nodes**, not pods. Two pods on the same node can both write; use `ReadWriteOncePod` for databases.
For a shared file system, use CephFS.

## ReadWriteOncePod

`ReadWriteOncePod` restricts the volume to one pod across the cluster. The ceph-csi README lists it as Alpha for RBD
and CephFS from ceph-csi 3.5.0 and Kubernetes 1.22. Example manifests: `examples/rbd/pvc-rwop.yaml` and
`examples/cephfs/pvc-rwop.yaml`. Do not use it for production until the feature status changes.

## Generic ephemeral volumes

The volume is created with the pod and deleted with it. The upstream example is `examples/rbd/pod-ephemeral.yaml` and
`examples/cephfs/pod-ephemeral.yaml`. The volume is an ordinary PVC underneath, so the StorageClass rules still apply.
Rook's Ceph-CSI page notes the `GenericEphemeralVolume` feature gate.

## Pods and node placement

- Keep the StorageClass `topologyConstrainedPools` and `--domainlabels` settings consistent with the node labels
  (see [storageclasses.md](storageclasses.md)). A mismatch can leave volumes unmountable on some nodes.
- RBD read affinity (`read_from_replica=localize`) needs `--enable-read-affinity` and CRUSH location labels on the
  nodes. Check [compatibility.md](compatibility.md) for the kernel note.
- `fsGroup`: the chart sets `CSIDriver.fsGroupPolicy: File`, so Kubernetes can change the group ownership of files on
  the volume to match the pod's `fsGroup`. Large volumes can take a long time at first mount; the sources do not measure
  this (UNVERIFIED for your volume sizes).

## Validation

- The StatefulSet pods are `Running` and each has its own PVC `Bound`.
- The RWX pods on two nodes read each other's writes (`cat` a file across pods).
- The raw block pod sees the device: `ls -l /dev/xvda` inside the container.

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/examples/README.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/examples/rbd/raw-block-pod.yaml>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md>
- <https://kubernetes.io/docs/concepts/storage/persistent-volumes/#access-modes>
