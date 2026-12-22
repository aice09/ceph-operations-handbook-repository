---
title: "Ceph CSI architecture"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Ceph CSI architecture

A CSI driver has two halves. The **controller** half talks to Ceph to create, grow, snapshot and delete volumes; it can run anywhere that reaches the cluster. The **node** half runs on every worker and maps or mounts volumes with the node's own kernel. Most diagnosis starts with deciding which half failed.

## Components

```mermaid
flowchart TB
  subgraph cp[Kubernetes control plane]
    api[API server]
    adc[attach-detach controller]
    snapc[snapshot-controller<br/>one per cluster, installed separately]
  end
  subgraph ctrl["Controller Deployment (3 replicas, one leader per sidecar)"]
    prov[csi-provisioner]
    att[csi-attacher]
    res[csi-resizer]
    snap[csi-snapshotter]
    plug[cephcsi controller server]
    prov & att & res & snap -- unix socket --> plug
  end
  subgraph node["Every worker node"]
    kubelet
    reg[node-driver-registrar]
    np["cephcsi node server<br/>(DaemonSet, privileged, hostNetwork)"]
    kern[krbd / kernel CephFS client]
    reg -- registers socket --> kubelet
    kubelet -- unix socket --> np --> kern
  end
  api <--> prov & att & res & snap & snapc & adc & kubelet
  plug -- librbd, librados, mgr commands --> ceph[(Ceph cluster)]
  kern -- mon, OSD, MDS traffic --> ceph
```

RBD and CephFS are separate drivers with separate Deployments, DaemonSets, Secrets and names. You can install only one.

| Component | Runs in | Watches | Does |
|---|---|---|---|
| `csi-provisioner` | controller | PVC | Calls `CreateVolume`/`DeleteVolume`, creates the PV |
| `csi-attacher` | controller | VolumeAttachment | Calls `ControllerPublishVolume` and marks the volume attached. The Ceph work happens on the node; the driver uses this call for fencing metadata |
| `csi-resizer` | controller | PVC size, VolumeAttributesClass | Calls `ControllerExpandVolume`/`ControllerModifyVolume` |
| `csi-snapshotter` | controller | VolumeSnapshotContent | Calls `CreateSnapshot`/`DeleteSnapshot` |
| `snapshot-controller` | cluster-wide, **not part of ceph-csi** | VolumeSnapshot | Creates VolumeSnapshotContent. Without it snapshots never progress |
| `csi-rbdplugin`, `csi-cephfsplugin` | both | nothing; it serves gRPC | The driver itself, image `quay.io/cephcsi/cephcsi` |
| `csi-rbdplugin-controller` | RBD controller | PV | Regenerates RBD omap data for mirrored volumes after failover |
| `driver-registrar` | node | nothing | Registers the driver socket with kubelet; CSINode then lists the driver |
| `liveness-prometheus` | both | nothing | Exposes `csi_liveness` |

## From PVC to a mounted RBD volume

```mermaid
sequenceDiagram
  participant U as User
  participant K as API server
  participant P as csi-provisioner
  participant D as cephcsi controller
  participant C as Ceph
  participant A as attacher
  participant L as kubelet
  participant N as cephcsi node plugin
  U->>K: create PVC
  P->>K: sees PVC, reads StorageClass and provisioner Secret
  P->>D: CreateVolume(name, size, parameters, secret)
  D->>C: reserve name in omap csi.volumes.default
  D->>C: create image csi-vol-UUID
  D-->>P: volumeHandle
  P->>K: create PV, PVC becomes Bound
  U->>K: create Pod, scheduler picks a node
  K->>A: VolumeAttachment
  A->>D: ControllerPublishVolume
  A->>K: attached = true
  L->>N: NodeStageVolume(node-stage secret)
  N->>C: rbd map, mkfs on first use, mount to the global staging path
  L->>N: NodePublishVolume
  N->>N: bind-mount into the pod directory
  L->>K: Pod Running
```

Staging happens once per node and volume, publishing once per pod. This is why two pods on the *same* node can share a `ReadWriteOnce` volume, and why `ReadWriteOncePod` exists.

## CephFS differences

| Step | RBD | CephFS |
|---|---|---|
| Backend object | Image `csi-vol-UUID` in a pool | Subvolume `csi-vol-UUID` in a subvolume group (default `csi`) |
| Created through | librbd | `ceph-mgr` volumes module, so a healthy active manager is needed |
| Bookkeeping | omap objects in the pool | omap objects in the metadata pool, RADOS namespace `csi` |
| Node stage | `rbd map`, mkfs, mount | kernel `mount -t ceph` or `ceph-fuse` of the subvolume path |
| Size limit | Image size | Directory quota |
| Restore from snapshot | Copy-on-write clone, fast | Full copy, unless the claim is `ReadOnlyMany` |
| Access modes | RWO, RWOP, ROX; RWX for raw block only | RWO, RWX, ROX, RWOP |

## Reading a volumeHandle

The handle in the PV names the Ceph object without asking Ceph.

```text
0001-0024-c07e8a22-86cf-4aab-a805-b44b58056c92-0000000000000006-57adf748-54d4-4afb-8a02-57f0614246bb
|    |    |                                    |                |
|    |    clusterID (0x24 = 36 characters)     |                object UUID: csi-vol-<UUID>
|    length of clusterID, hexadecimal          pool ID, 16 hex digits (CephFS: file system ID)
encoding version
```

The last 36 characters are always the UUID. The PV also stores `imageName` and `pool` (RBD) or `subvolumeName` and `subvolumePath` (CephFS) in `spec.csi.volumeAttributes`.

```bash
PV=pvc-REPLACE_WITH_PV_UID
kubectl get pv "$PV" -o json | jq '.spec.csi | {driver, volumeHandle, volumeAttributes}'
```

The pool part is an **ID**, not a name. If a pool is renamed volumes still resolve; if it is deleted and recreated they do not.

## What ceph-csi stores in Ceph

Lab output (19.2.3), after creating one RBD volume and one snapshot:

```text
csi.volumes.default            omap: csi.volume.<PV name>      -> UUID
csi.volume.<UUID>              omap: csi.imageid, csi.imagename, csi.volname
csi.snaps.default              omap: csi.snap.<snapshot name>  -> UUID
csi.snap.<UUID>                omap: snapshot bookkeeping
csi-vol-<UUID>                 the volume's image
csi-snap-<UUID>                the snapshot: a clone image of the volume
```

`default` is the driver's `--instanceid`. The name-to-UUID map makes `CreateVolume` idempotent: a retry after a timeout finds the same image instead of creating a second one. Do not edit these objects by hand; removal of confirmed orphans is in [troubleshooting](troubleshooting.md#orphaned-rbd-images).

## Official references

- [ceph-csi RBD deployment](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md)
- [ceph-csi CephFS deployment](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md)
- [RBD snapshot and clone design](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/design/proposals/rbd-snap-clone.md)
