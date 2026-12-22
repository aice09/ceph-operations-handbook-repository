---
title: "ceph-csi architecture"
doc_type: reference
classification: SAFE
applies_to: "ceph-csi v3.18.2; Kubernetes v1.34-1.36 (tested)"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi architecture

ceph-csi is the Ceph implementation of the [Container Storage Interface](https://github.com/container-storage-interface/spec).
One binary, `cephcsi`, runs in two roles: as a controller that talks to the Ceph cluster for provisioning, and as a
node plugin that maps and mounts volumes on each worker. Kubernetes sidecars do the Kubernetes-facing work and call
the binary over a Unix socket. This page shows which pod holds what, using the v3.18.2 chart and manifests.

```mermaid
flowchart TD
  A[PVC created] --> B[csi-provisioner sidecar]
  B --> C[cephcsi controller: CreateVolume]
  C --> D[Ceph: RBD image or CephFS subvolume]
  E[Pod scheduled] --> F[kubelet]
  F --> G[cephcsi node plugin: NodeStage and NodePublish]
  G --> H[rbd map or mount.ceph on the node]
  H --> D
  I[csi-attacher] --> C
  J[csi-resizer] --> C
  K[csi-snapshotter] --> C
```

## Driver names

| Driver | `provisioner` in StorageClass | `--type` | Source |
|---|---|---|---|
| RBD | `rbd.csi.ceph.com` | `rbd` | `deploy/rbd/kubernetes/csidriver.yaml`, chart `driverName` |
| CephFS | `cephfs.csi.ceph.com` | `cephfs` | `deploy/cephfs/kubernetes/csidriver.yaml` |

The `CSIDriver` object sets `attachRequired: true`, `podInfoOnMount: true`, `seLinuxMount: true` and
`fsGroupPolicy: File` (RBD manifest). Pods can see their ServiceAccount name in the volume context because of
`podInfoOnMount`; CephFS uses that for [ServiceAccount-based access](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md#kubernetes-serviceaccount-based-volume-access).

## Controller (Deployment)

The chart's provisioner Deployment has three replicas by default (`provisioner.replicaCount: 3`). Each replica runs
the driver container plus sidecars. The sidecar versions below are from `charts/ceph-csi-rbd/values.yaml` at the tag;
the CephFS chart uses the same versions.

| Container | Image (chart default) | Role |
|---|---|---|
| `csi-rbdplugin` / `csi-cephfsplugin` | `quay.io/cephcsi/cephcsi:v3.18.2` | Runs with `--controllerserver=true`. Creates, deletes, expands volumes and snapshots against Ceph. |
| `csi-provisioner` | `registry.k8s.io/sig-storage/csi-provisioner:v6.3.0` | Watches PVCs and calls CreateVolume and DeleteVolume. Default `--timeout=150s` in the manifests. |
| `csi-attacher` | `registry.k8s.io/sig-storage/csi-attacher:v4.13.0` | Calls ControllerPublish and ControllerUnpublish. |
| `csi-resizer` | `registry.k8s.io/sig-storage/csi-resizer:v2.2.1` | Calls ControllerExpandVolume when a PVC grows. |
| `csi-snapshotter` | `registry.k8s.io/sig-storage/csi-snapshotter:v8.6.0` | Calls CreateSnapshot and DeleteSnapshot. Needs the snapshot CRDs and controller. |

The controller reads the provisioner, expand and publish Secrets named in the StorageClass.

## Node plugin (DaemonSet)

One pod per worker. The chart sets `hostNetwork: true` on the nodeplugin pod, and the driver container runs
`privileged: true` with `SYS_ADMIN`.

| Container | Image | Role |
|---|---|---|
| `csi-rbdplugin` / `csi-cephfsplugin` | `quay.io/cephcsi/cephcsi:v3.18.2` | Runs with `--nodeserver=true`. Maps RBD images, mounts CephFS, formats filesystems. |
| `driver-registrar` | `registry.k8s.io/sig-storage/csi-node-driver-registrar:v2.18.0` | Registers the driver socket with kubelet. |
| `liveness-prometheus` | `quay.io/cephcsi/cephcsi:v3.18.2` | Serves liveness and metrics (the chart exposes HTTP metrics on port 8080 by default). |

The node plugin mounts the kubelet plugin directory and `/dev`, `/sys` and `/lib/modules` from the host. The
`/var/log/ceph` host path is used for client logs (`cephLogDir`).

## Configuration objects

| Object | Namespace | Contents | Read by |
|---|---|---|---|
| `ceph-csi-config` ConfigMap | driver namespace | `config.json`: one entry per `clusterID` with monitors, optional `rbd` and `cephFS` options, read-affinity | controller and node plugin |
| `ceph-config` ConfigMap | driver namespace | `ceph.conf` (from the chart value `cephconf`) and an empty `keyring` | both |
| `ceph-csi-encryption-kms-config` ConfigMap | driver namespace | KMS definitions keyed by `encryptionKMSID` | both, only for encrypted classes |
| CephX Secret | any, referenced per StorageClass | `userID` and `userKey`; RBD also reads `encryptionPassphrase` | both |

The chart renders `ceph-csi-config` from `csiConfig`. The rendered JSON is the source of truth at run time; the
plugin reloads it without a pod restart (the sample in `deploy/csi-config-map-sample.yaml` notes this).

Each StorageClass or VolumeSnapshotClass names a `clusterID`. That value must match an entry in `ceph-csi-config`.
Changing a `clusterID` in use breaks the mapping between the Kubernetes objects and the Ceph volumes.

## Object naming in Ceph

| Kubernetes object | Ceph object | Default name |
|---|---|---|
| RBD PVC | RBD image in `pool` | `csi-vol-<uuid>` (`volumeNamePrefix`) |
| RBD snapshot | RBD snapshot on the image | `csi-snap-<uuid>` (`snapshotNamePrefix`) |
| CephFS PVC | subvolume in the subvolume group | `csi-vol-<uuid>` |
| Volume metadata | omap key `csi.volume.<pv-name>` in the object `csi.volumes.default` (the suffix is the `--instanceid`) | per PV |

The omap key layout is documented in [troubleshooting.md](troubleshooting.md#stale-metadata-after-retain).

The shape of the objects, after creating one RBD volume and one snapshot. The commands used to list them were not recorded
with this capture, so use it as a layout reference, not as a command recipe:

Lab output (19.2.3):

```text
csi.volumes.default            omap: csi.volume.<PV name>      -> UUID
csi.volume.<UUID>              omap: csi.imageid, csi.imagename, csi.volname
csi.snaps.default              omap: csi.snap.<snapshot name>  -> UUID
csi.snap.<UUID>                omap: snapshot bookkeeping
csi-vol-<UUID>                 the volume's image
csi-snap-<UUID>                the snapshot: a clone image of the volume
```

`default` is the driver's `--instanceid`. The name-to-UUID map makes `CreateVolume` idempotent: a retry after a timeout finds
the same image instead of creating a second one. Do not edit these objects by hand.

## Related

- [compatibility.md](compatibility.md) for version floors.
- [ceph-preparation.md](ceph-preparation.md) for the pools and CephX users these objects depend on.
- [rook-vs-upstream.md](rook-vs-upstream.md) if Rook manages the cluster.

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/values.yaml>
- <https://kubernetes-csi.github.io/docs/sidecar-containers.html>
