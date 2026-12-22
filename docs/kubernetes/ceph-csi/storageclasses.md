---
title: "ceph-csi StorageClass parameters"
doc_type: reference
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Kubernetes v1.34-1.36; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi StorageClass parameters

> **CAUTION** — several parameters change how a volume is created (`pool`, `imageFeatures`, `encrypted`, `fsName`).
> They are read at creation time. Changing them in a StorageClass does not change existing volumes, and changing
> `encrypted` on an existing class is unsafe (the upstream table says so).

A StorageClass names the driver in `provisioner`, and its `parameters` tell the driver where to create the volume and
which Secret to use. The tables below come from `docs/rbd/deploy.md` and `docs/cephfs/deploy.md` at v3.18.2. The
standalone manifests are in [`examples/kubernetes/ceph-csi`](../../../examples/kubernetes/ceph-csi/rbd/storageclass.yaml).

## RBD (`provisioner: rbd.csi.ceph.com`)

| Parameter | Required | Meaning |
|---|---|---|
| `clusterID` | yes | Key in `ceph-csi-config`. At most 36 bytes. Keep it stable. |
| `pool` | yes | Pool for the RBD image. With topology pools it is optional. |
| `dataPool` | no | Erasure-coded data pool. `pool` stays replicated for metadata. |
| `volumeNamePrefix` | no | Image name prefix. Default `csi-vol-`. |
| `snapshotNamePrefix` | no | Snapshot name prefix. Default `csi-snap-`. |
| `imageFeatures` | no | Comma-separated list of `layering`, `journaling`, `exclusive-lock`, `object-map`, `fast-diff`, `deep-flatten`. `deep-flatten` is added for clones. |

Features depend on each other: `exclusive-lock` ← `object-map` ← `fast-diff`. Setting `fast-diff` alone is refused by the
driver. Lab output (19.2.3):

```text
InvalidArgument desc = feature fast-diff requires object-map to be set
```

Use `layering,exclusive-lock,object-map,fast-diff,deep-flatten` for quick `rbd du` and incremental exports, or `layering` only
if a node kernel lacks a feature.
| `mkfsOptions` | no | Replaces the default `mkfs` options for the filesystem (ext4 default `-m0 -Enodiscard,lazy_itable_init=1,lazy_journal_init=1`; xfs default `-K`). |
| `mounter` | no | `rbd-nbd` uses the NBD mounter on nodes with `rbd-nbd` and `nbd`. Default is krbd. |
| `tryOtherMounters` | no | Fall back to another mounter if the first fails (krbd to rbd-nbd). |
| `mapOptions` / `unmapOptions` | no | Passed to `rbd map` and `rbd unmap`. Format `<mounter>:op1,op2;...`; an empty mounter means krbd. |
| `cephLogDir`, `cephLogStrategy` | no | Client log location and the `remove`, `compress` or `preserve` strategy. |
| `encrypted`, `encryptionType`, `encryptionKMSID`, `encryptionCipher`, `encryptionKeySize`, `encryptionSectorSize`, `integrityMode` | no | Encryption. See [encryption.md](encryption.md). `encrypted` is a string: `"true"`. |
| `stripeUnit`, `stripeCount`, `objectSize` | no | Image striping. Set `stripeUnit` and `stripeCount` together. `objectSize` must be a power of two. |
| `csi.storage.k8s.io/fstype` | no | `ext4` (default in the chart) or `xfs` (the `mkfsOptions` note lists both). |

Secrets for RBD (the upstream table requires the pair for each operation to name the same Secret):

| Key | Used for |
|---|---|
| `csi.storage.k8s.io/provisioner-secret-name` and `-namespace` | CreateVolume and DeleteVolume |
| `csi.storage.k8s.io/controller-expand-secret-name` and `-namespace` | ControllerExpandVolume |
| `csi.storage.k8s.io/controller-publish-secret-name` and `-namespace` | ControllerPublishVolume (required for the CephFS ServiceAccount restriction) |
| `csi.storage.k8s.io/node-stage-secret-name` and `-namespace` | NodeStageVolume (map) |
| `csi.storage.k8s.io/controller-modify-secret-name` and `-namespace` | Modifying a volume (VolumeAttributesClass) |
| `csi.storage.k8s.io/node-publish-secret-name` and `-namespace` | NodePublishVolume (needed for krbd QoS per the example manifest) |

If a `-namespace` key is absent, the chart uses the release namespace (`.Release.Namespace` in the chart templates).

Quality-of-service keys (`baseIops`, `maxIops`, `baseReadIops`, `maxWriteBps`, `iopsPerGiB`, `bpsPerGiB`,
`baseVolSizeBytes` and the read and write variants) are listed in the upstream RBD table. The upstream example that
sets them is a VolumeAttributesClass (`examples/rbd/volumeattributesclass.yaml`, `driverName: rbd.csi.ceph.com`), and
Rook's RBD QoS page configures them the same way. UNVERIFIED: whether v3.18.2 reads them from the StorageClass as
well. Use the VolumeAttributesClass path shown in the examples.

Example VolumeAttributesClass from the upstream examples (keys as written there):

```yaml
apiVersion: storage.k8s.io/v1
kind: VolumeAttributesClass
metadata:
  name: qos-vac
driverName: rbd.csi.ceph.com
parameters:
  baseIops: "1000"
```

Rook's RBD QoS page adds `controller-modify` and `node-publish` Secret keys to the StorageClass for this to work. The
Rook names differ from the upstream example, so use the names your install created.

## CephFS (`provisioner: cephfs.csi.ceph.com`)

| Parameter | Required | Meaning |
|---|---|---|
| `clusterID` | yes | Key in `ceph-csi-config`. |
| `fsName` | yes | Name of the CephFS filesystem (`ceph fs ls`). |
| `pool` | no | Data pool for the subvolumes. |
| `mounter` | no | `kernel` or `fuse`. Default is the driver's default mounter. |
| `kernelMountOptions` | no | Mount options for the kernel client (see `mount.ceph`). The upstream flag text says a value in `ceph-csi-config` replaces the driver flag. |
| `fuseMountOptions` | no | Mount options for `ceph-fuse`. |
| `volumeNamePrefix`, `snapshotNamePrefix` | no | Name prefixes. |
| `backingSnapshot` | no | Snapshot-backed volumes; see the design proposal in the ceph-csi tree. |
| `encrypted`, `encryptionKMSID` | no | fscrypt encryption. See [encryption.md](encryption.md). |
| Secrets | yes (for Kubernetes) | Same `csi.storage.k8s.io/*` keys as RBD, with the CephFS user. |

The upstream table lists the CephFS secrets as provisioner and node-stage (plus the expand and publish keys in the chart).
Use all four in the StorageClass, as the examples do.

## Reclaim policy and expansion

| Field | Default in the chart | Effect |
|---|---|---|
| `reclaimPolicy` | `Delete` | Deleting the PVC deletes the volume. `Retain` keeps the image or subvolume and leaves omap metadata behind ([troubleshooting.md](troubleshooting.md#stale-metadata-after-retain)). |
| `allowVolumeExpansion` | `true` | Required for PVC growth ([volume-expansion.md](volume-expansion.md)). |
| `mountOptions` | `[]` | Mount options for the filesystem. The RBD example uses `discard`. |
| `volumeBindingMode` | commented out | `WaitForFirstConsumer` is the topology-aware mode in the example. |

## Choosing `clusterID`

Use the `ceph fsid` value. It is unique, it is 36 bytes, and it does not change for the life of the cluster. A short
label you pick yourself also works if it is unique across all clusters the Kubernetes cluster uses.

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/examples/rbd/storageclass.yaml>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/examples/cephfs/storageclass.yaml>
- <https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Block-Storage-RBD/rbd-qos.md>
