---
title: "Advanced Ceph CSI features"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Advanced Ceph CSI features

Several features here are Alpha in ceph-csi. Test them with your versions and keep a way back.

## Volume group snapshots

A group snapshot captures several volumes at one instant, for example data and WAL on separate claims.

Requirements: group snapshot CRDs (they are in the external-snapshotter 8.7.1 CRD directory), the snapshot-controller, and the chart value `provisioner.snapshotter.args.enableVolumeGroupSnapshots: true`. With the operator set `snapshotPolicy: volumeGroupSnapshot`.

[`snapshots/rbd-group-snapshot.yaml`](../../../examples/kubernetes/snapshots/rbd-group-snapshot.yaml) selects claims by label. For CephFS the class takes `fsName` in place of `pool`.

```bash
FSID=REPLACE_WITH_FSID
sed "s/REPLACE_WITH_FSID/$FSID/" examples/kubernetes/snapshots/rbd-group-snapshot.yaml | kubectl apply -f -
kubectl -n storage-demo get volumegroupsnapshot orders-db-group
kubectl -n storage-demo get volumesnapshot
```

One VolumeSnapshot per claim appears; restore each one as usual. The snapshotter's sources disagree on whether the feature gate is on by default in the controller, so check its log for `CSIVolumeGroupSnapshot`.

> **UNVERIFIED** — RBD group snapshots. The lab build of the driver reported "not enabling VolumeGroupSnapshot service capability", because it was compiled against an older librbd API. The CephFS driver enabled the capability. Check the published image with `kubectl -n ceph-csi-rbd logs deploy/ceph-csi-rbd-provisioner -c csi-rbdplugin | grep -i groupsnapshot`.

## csi-addons

[csi-addons](https://github.com/csi-addons/kubernetes-csi-addons) is a separate controller plus a sidecar in the ceph-csi pods. It provides operations that CSI does not define:

| Resource | Purpose |
|---|---|
| `ReclaimSpaceJob`, `ReclaimSpaceCronJob` | [fstrim and sparsify](operations.md#reclaiming-space) |
| `NetworkFence` | Blocklist node addresses in Ceph |
| `VolumeReplication`, `VolumeReplicationClass` | Control RBD mirroring per claim |
| `EncryptionKeyRotationJob` | Rotate LUKS keys |

The operator and Rook deploy the sidecar with `deployCsiAddons: true`. Install the controller in the version the operator release names.

## Mirroring and failover

RBD mirroring copies images to a second Ceph cluster. ceph-csi can enable it per claim. The Ceph side, peers and `rbd-mirror` daemons, is in [RBD mirroring](../../storage/rbd/mirroring.md).

```yaml
apiVersion: replication.storage.openshift.io/v1alpha1
kind: VolumeReplicationClass
metadata:
  name: rbd-replication-5m
spec:
  provisioner: rbd.csi.ceph.com
  parameters:
    mirroringMode: snapshot
    schedulingInterval: 5m
    replication.storage.openshift.io/replication-secret-name: csi-rbd-secret
    replication.storage.openshift.io/replication-secret-namespace: ceph-csi-rbd
---
apiVersion: replication.storage.openshift.io/v1alpha1
kind: VolumeReplication
metadata:
  name: rbd-pvc
  namespace: storage-demo
spec:
  volumeReplicationClass: rbd-replication-5m
  replicationState: primary
  dataSource:
    apiGroup: ""
    kind: PersistentVolumeClaim
    name: rbd-pvc
```

These follow upstream examples and are not schema-validated here.

What to know before you rely on it:

- Mirroring moves images, **not** Kubernetes objects. Copy PVC and PV definitions to the second cluster, without `claimRef.uid`, as in the [backup section](operations.md#back-up-the-kubernetes-side).
- A volumeHandle contains the first cluster's ID and pool ID. The second cluster needs `cluster-mapping.json` in the ConfigMap `ceph-csi-config`:

```json
[
  {
    "clusterIDMapping": {"PRIMARY_FSID": "SECONDARY_FSID"},
    "RBDPoolIDMapping": [{"6": "9"}]
  }
]
```

- Snapshot mode loses up to one interval of data in an unplanned failover.
- **Planned move:** stop the application, set `secondary` on site A, wait until the copy is complete, set `primary` on site B, start there.
- **Disaster:** set `primary` on site B, which promotes by force. When A returns, its images are out of date and must be set to `secondary` and then `resync`, which discards A's differences. Never start applications on both sites.

Use snapshot-based mirroring with krbd. Journal-based mirroring needs the `journaling` feature, which krbd does not support.

## Topology-aware provisioning

Use it when each zone has its own pool, so that a volume is created in the zone where its pod runs. If one pool spans all zones, you do not need it.

1. Label nodes with `topology.kubernetes.io/zone`.
2. Chart value `topology.domainLabels: ["topology.kubernetes.io/zone"]`.
3. A StorageClass with `topologyConstrainedPools` and `WaitForFirstConsumer`: [`rbd/storageclass-topology.yaml`](../../../examples/kubernetes/rbd/storageclass-topology.yaml). `domainLabel` is the label name without its prefix: `zone`.

```bash
kubectl get csinode -o json | jq '.items[] | {node:.metadata.name, keys:[.spec.drivers[] | select(.name=="rbd.csi.ceph.com") | .topologyKeys]}'
```

A volume in a zone-local pool is lost for as long as that zone is down. Changed labels only take effect after the node plugin restarts.

## Read affinity

Reads normally go to the primary OSD. With read affinity the kernel (5.8 or later) reads from an OSD in the same zone, which saves cross-zone traffic. Writes are unaffected.

```yaml
csiConfig:
  - clusterID: REPLACE_WITH_FSID
    monitors: ["10.10.10.11:3300", "10.10.10.12:3300", "10.10.10.13:3300"]
    readAffinity:
      enabled: true
      crushLocationLabels:
        - topology.kubernetes.io/zone
```

The label values must equal the bucket names in the CRUSH map, with the same type name. Compare `kubectl get nodes -L topology.kubernetes.io/zone` with `ceph osd tree`.

## Limiting volumes (QoS)

A VolumeAttributesClass changes limits on existing claims. Kubernetes 1.34 made it generally available; in ceph-csi it is Alpha.

| Mounter | Mechanism | Requirement |
|---|---|---|
| krbd | cgroup v2 `io.max` in the pod | `node-publish-secret` in the StorageClass |
| rbd-nbd | librbd limits | `mounter: rbd-nbd` |

```bash
kubectl apply -f examples/kubernetes/rbd/volumeattributesclass.yaml
kubectl -n storage-demo patch pvc rbd-pvc --type merge -p '{"spec":{"volumeAttributesClassName":"rbd-standard"}}'
kubectl -n storage-demo get pvc rbd-pvc -o jsonpath='{.status.currentVolumeAttributesClassName}{"\n"}'
```

krbd limits apply at the **next pod start**. `"max"` removes a limit and `"0"` stops I/O completely. Claims made with a class that had no modify secret need the PV annotations `volume.kubernetes.io/controller-modify-secret-name` and `-namespace`.

## CephFS metadata pinning

With several active MDS ranks, a VolumeAttributesClass can pin a subvolume, using **one** of `mds-pin-export` (rank number, `-1` removes), `mds-pin-distributed` (`0` or `1`) and `mds-pin-random` (0.0 to 1.0).

```yaml
apiVersion: storage.k8s.io/v1
kind: VolumeAttributesClass
metadata:
  name: cephfs-distributed
driverName: cephfs.csi.ceph.com
parameters:
  mds-pin-distributed: "1"
```

It only helps when one MDS rank is saturated while others are idle: check `ceph fs status` first.

## Performance

Measure from the bottom up, and change one thing at a time:

1. `rados bench` and `rbd bench` on a Ceph client, outside Kubernetes. If this is slow, CSI is not the cause.
2. `fio` on a mapped image on one worker node.
3. `fio` in a pod.

| Setting | Effect |
|---|---|
| `mapOptions: "krbd:queue_depth=1024"` | More parallel requests per image (default 128); helps with deep queues only |
| `mapOptions: "krbd:read_from_replica=balance"` | Spreads reads over replicas; for replicated pools |
| Several volumes in place of one | More parallel queues in the kernel |
| `fsGroupChangePolicy: OnRootMismatch` | Faster pod start on volumes with many files |
| CephFS: larger files, fewer directories with millions of entries | Less MDS load |
| Jumbo frames, enough CPU for the network | See [network design](../../networking/design.md) |

New volumes write slowly at first when each 4 MiB object is allocated. Precondition before you benchmark.

## Image features and kernels

| Feature | Benefit | Cost or limit |
|---|---|---|
| `layering` | Required for snapshots and clones | none |
| `exclusive-lock` | One writer; base for the next ones | Lock handover when a client dies |
| `object-map` | Quick delete, resize, `rbd du` | More metadata writes; not for concurrent writers |
| `fast-diff` | Quick `export-diff` | Needs object-map |
| `deep-flatten` | Clones become independent, including their snapshots | Cannot be enabled later |
| `journaling` | Journal-based mirroring | Doubles writes; not in krbd |

Kernel versions: [compatibility](compatibility.md#node-kernels).

## Multipath

ceph-csi volumes do not need dm-multipath. An RBD image is mapped once, and the client itself has connections to every OSD, so there are no redundant paths to combine. For network redundancy, use [bonding or routed links](../../networking/bonding-vlan-mtu.md) on the node.

Two related points:

- If `multipathd` runs on the nodes for other storage, keep it away from RBD devices. It can claim them, after which the unmap fails with "device busy". In `/etc/multipath.conf`:

```text
blacklist {
    devnode "^rbd[0-9]*"
}
```

- The NVMe-oF driver, Alpha in 3.18, connects through gateways. There, native NVMe multipath matters.

## RADOS namespaces and several clusters

One driver installation can serve several Ceph clusters: add one entry per cluster to `csiConfig`, and one StorageClass and Secret each. Several Kubernetes clusters can share a pool if each has its own [RADOS namespace](security.md#rados-namespaces) or its own pool. Do not let two Kubernetes clusters share one namespace: they cannot see each other's volumes, and orphan checks become dangerous.

## Official references

- [Disaster recovery with ceph-csi](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/disaster-recovery.md)
- [Network fencing](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/networkfence.md)
- [VolumeAttributesClass](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/volumeattributesclass.md)
- [RBD mirroring](https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/)
- [rbd(8) kernel options](https://docs.ceph.com/en/umbrella/man/8/rbd/)
