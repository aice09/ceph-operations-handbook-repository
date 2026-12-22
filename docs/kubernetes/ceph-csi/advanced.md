---
title: "Advanced Ceph CSI features"
doc_type: guide
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Advanced Ceph CSI features

This page covers features beyond a basic install: volume group snapshots, csi-addons, RBD mirroring, topology,
read affinity, QoS, CephFS metadata pinning, and several clusters. Check the maturity table before you use one in
production, because several are Alpha in ceph-csi v3.18.2. Each feature was checked against the ceph-csi v3.18.2
charts, docs and examples, external-snapshotter v8.7.1, the Rook v1.21.5 docs, and Ceph Umbrella 21.2.2. Nothing on
this page was run against a cluster.

Basics first: [snapshots and clones](snapshots-and-clones.md), [StorageClass parameters](storageclasses.md) and
[security](security.md).

## Maturity at a glance

| Feature | Status in v3.18.2 | Limits | Section |
|---|---|---|---|
| Volume group snapshots, CephFS | Alpha | ceph-csi 3.11.0 or later; Squid 19.0.0 or later; Kubernetes 1.31 or later | [below](#volume-group-snapshots) |
| Volume group snapshots, RBD | UNVERIFIED | Chart flag and example exist; the support table has no RBD row | [below](#volume-group-snapshots) |
| Topology-aware provisioning, RBD | Alpha | ceph-csi 2.1.0 or later | [below](#topology-aware-provisioning) |
| RBD-NBD QoS by VolumeAttributesClass | Alpha | ceph-csi 3.17.0 or later; Kubernetes 1.34 or later | [below](#limiting-volumes-qos) |
| krbd cgroup v2 QoS | UNVERIFIED | Cgroup v2 on every node | [below](#limiting-volumes-qos) |
| CephFS MDS pinning through VolumeAttributesClass | UNVERIFIED | Several active MDS ranks | [below](#cephfs-metadata-pinning) |
| csi-addons (reclaim, fencing, replication, key rotation) | Not in the support table | Separate csi-addons controller | [below](#csi-addons) |
| RBD read affinity | Not in the support table | Kernel 5.8 or later (chart comment) | [below](#read-affinity) |

> **UNVERIFIED** — The maturity of the RBD volume group snapshot, the krbd cgroup QoS and the CephFS pinning is not
> stated in the v3.18.2 support table (`README.md`). Check the release notes of the tag and the driver logs of the
> image you deploy before you rely on them.

## Volume group snapshots

A group snapshot takes crash-consistent snapshots of several claims at one point in time, for example the data and
the WAL of one database on separate volumes.

Three pieces are needed:

1. The VolumeGroupSnapshot CRDs from external-snapshotter v8.7.1, group `groupsnapshot.storage.k8s.io/v1`, with the
   snapshot controller. They are installed with the other snapshot CRDs, see [snapshots](snapshots-and-clones.md).
2. The chart value `provisioner.snapshotter.args.enableVolumeGroupSnapshots`, default `false`. It sets
   `--feature-gates=CSIVolumeGroupSnapshot` on the snapshotter sidecar and adds the RBAC rules. The RBD and CephFS
   charts both have it.
3. A VolumeGroupSnapshotClass and a VolumeGroupSnapshot. The upstream examples are `examples/rbd/groupsnapshotclass.yaml`
   and `examples/rbd/groupsnapshot.yaml` in the ceph-csi repository at v3.18.2.

In external-snapshotter, `CSIVolumeGroupSnapshot` is GA and on by default. The chart sets the flag explicitly from the
value above, so with the chart default it is off.

If you use the Rook `ceph-csi-drivers` chart, set `snapshotPolicy: volumeGroupSnapshot` on each driver instead.
The default `none` disables the csi-snapshotter sidecar (Rook docs).

```yaml
apiVersion: groupsnapshot.storage.k8s.io/v1
kind: VolumeGroupSnapshotClass
metadata:
  name: csi-rbdplugin-groupsnapclass
driver: rbd.csi.ceph.com
parameters:
  clusterID: REPLACE_WITH_FSID
  pool: REPLACE_WITH_POOL
  csi.storage.k8s.io/group-snapshotter-secret-name: csi-rbd-secret
  csi.storage.k8s.io/group-snapshotter-secret-namespace: ceph-csi-rbd
deletionPolicy: Delete
---
apiVersion: groupsnapshot.storage.k8s.io/v1
kind: VolumeGroupSnapshot
metadata:
  name: orders-db-group
  namespace: APP_NAMESPACE
spec:
  source:
    selector:
      matchLabels:
        group: orders-db
  volumeGroupSnapshotClassName: csi-rbdplugin-groupsnapclass
```

The group selects the claims by label, so label each claim that belongs to the group with `group: orders-db`. Then
check the result:

```bash
APP_NAMESPACE=REPLACE_WITH_NAMESPACE
kubectl -n "$APP_NAMESPACE" get volumegroupsnapshot orders-db-group
kubectl -n "$APP_NAMESPACE" get volumesnapshot
```

Confirm that each labelled claim has its own VolumeSnapshot. Restore each one as in [snapshots](snapshots-and-clones.md).

For CephFS, the VolumeGroupSnapshotClass takes `fsName` in place of `pool` (upstream `examples/cephfs/groupsnapshotclass.yaml`).

## csi-addons

[csi-addons](https://github.com/csi-addons/kubernetes-csi-addons) is a separate controller. The ceph-csi driver
serves its endpoint, but the v3.18.2 charts do not deploy the controller. The csi-addons resources are in the
`csiaddons.openshift.io/v1alpha1` group, and these are the ones ceph-csi documents:

| Resource | Purpose | Reference |
|---|---|---|
| `ReclaimSpaceJob`, `ReclaimSpaceCronJob` | Trim a filesystem volume | [operations](operations.md#reclaiming-space) |
| `NetworkFence` | Block CIDR ranges in Ceph through the OSD blocklist | [networkfence.md](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/networkfence.md) |
| `VolumeReplicationClass`, `VolumeReplication` | Per-claim RBD mirroring (`replication.storage.openshift.io/v1alpha1`) | [mirroring](#mirroring-and-failover) |
| `EncryptionKeyRotationJob` | Rotate the LUKS keys of an encrypted volume | [encryption](encryption.md) |

Rook turns the sidecar on with `deployCsiAddons: true` on the `OperatorConfig` or on the RBD `Driver`, and it
enables fencing with `enableFencing: true` on the RBD `Driver` (Rook docs). The csi-addons controller version to
install is the one the release names. Rook's docs cite csi-addons v0.15.1.

## Mirroring and failover

RBD mirroring copies images to a second Ceph cluster. ceph-csi can request it per claim with a
VolumeReplicationClass. The Ceph side (peers, `rbd-mirror` daemons, promotion) is described in
[RBD mirroring](../../storage/rbd/mirroring.md) and in the upstream
[RBD mirroring](https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/) page.

```yaml
apiVersion: replication.storage.openshift.io/v1alpha1
kind: VolumeReplicationClass
metadata:
  name: rbd-replication-12m
spec:
  provisioner: rbd.csi.ceph.com
  parameters:
    mirroringMode: snapshot
    schedulingInterval: "12m"
    replication.storage.openshift.io/replication-secret-name: csi-rbd-secret
    replication.storage.openshift.io/replication-secret-namespace: ceph-csi-rbd
---
apiVersion: replication.storage.openshift.io/v1alpha1
kind: VolumeReplication
metadata:
  name: rbd-pvc-replication
  namespace: APP_NAMESPACE
spec:
  volumeReplicationClass: rbd-replication-12m
  replicationState: primary
  dataSource:
    apiGroup: ""
    kind: PersistentVolumeClaim
    name: rbd-pvc
```

The shape follows the upstream [disaster-recovery](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/disaster-recovery.md)
example. `schedulingInterval` takes the suffix `m`, `h` or `d`. This page uses snapshot mode, as the upstream example
does.

What to know before you rely on it:

- Mirroring moves images, not Kubernetes objects. The PV and PVC definitions must be copied to the second cluster
  separately. See [back up the Kubernetes side](operations.md#back-up-the-kubernetes-side).
- A volume handle contains the cluster ID and the pool ID of the first cluster. The second cluster needs a mapping in
  the `cluster-mapping.json` key of the ConfigMap `ceph-csi-config`. The chart renders it from the Helm value
  `csiMapping` (the chart template `csiplugin-configmap.yaml`):

```json
[
  {
    "clusterIDMapping": {"REPLACE_WITH_PRIMARY_FSID": "REPLACE_WITH_SECONDARY_FSID"},
    "RBDPoolIDMapping": [{"REPLACE_WITH_PRIMARY_POOL_ID": "REPLACE_WITH_SECONDARY_POOL_ID"}]
  }
]
```

Read the pool IDs on each cluster with `ceph osd lspools`, which prints `id name` pairs.

- Snapshot mode is asynchronous. Data written after the last mirror snapshot is not on the peer, so an unplanned
  failover loses at most that window.
- Planned move, in the order of the upstream document: stop the application, set `replicationState: secondary` on
  site A, wait until the copy is complete, set `primary` on site B, and start the application there.
- Disaster: setting `primary` on site B forces the promotion. The peers then split. When site A returns, its copies
  are out of date. Demote them there and request a resync, as the rbd-mirroring page describes. The resync brings the
  old copy in line with the new primary, so writes made only on the old site are lost. Confirm that with the data owner
  before you run it.
- Never start the application on both sites.

> **UNVERIFIED** — The sources do not state whether `cluster-mapping.json` is read by the v3.18.2 driver in every
> deployment mode, or whether journal-based mirroring is supported for krbd. Check the driver logs after the mapping is
> in place, and test a failover on a non-production image first.

## Topology-aware provisioning

Use it when each zone has its own Ceph pool, so that a volume is created in a pool that the pod's zone can use. If one
pool spans all zones, you do not need it. The feature is Alpha in v3.18.2.

1. Choose the node labels that name the domains, for example `topology.kubernetes.io/zone`. Set them in the chart
   value `topology.domainLabels`. The chart comment uses that label as its example. The driver docs use
   `failure-domain/zone` in their `--domainlabels` example.
2. Describe the pools per zone in the StorageClass parameter `topologyConstrainedPools`. The `pool` parameter is
   optional when this parameter is set (chart values comment). Use `WaitForFirstConsumer` so that the volume is created
   after the pod is scheduled. The upstream example `examples/rbd/storageclass.yaml` comments this out.

```yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: csi-rbd-zoned
provisioner: rbd.csi.ceph.com
parameters:
  clusterID: REPLACE_WITH_FSID
  topologyConstrainedPools: |
    [{"poolName":"REPLACE_WITH_POOL_ZONE1",
      "domainSegments":[{"domainLabel":"zone","value":"zone1"}]},
     {"poolName":"REPLACE_WITH_POOL_ZONE2",
      "domainSegments":[{"domainLabel":"zone","value":"zone2"}]}]
  csi.storage.k8s.io/provisioner-secret-name: csi-rbd-secret
  csi.storage.k8s.io/provisioner-secret-namespace: ceph-csi-rbd
  csi.storage.k8s.io/controller-expand-secret-name: csi-rbd-secret
  csi.storage.k8s.io/controller-expand-secret-namespace: ceph-csi-rbd
  csi.storage.k8s.io/node-stage-secret-name: csi-rbd-secret
  csi.storage.k8s.io/node-stage-secret-namespace: ceph-csi-rbd
reclaimPolicy: Delete
allowVolumeExpansion: true
volumeBindingMode: WaitForFirstConsumer
```

> **UNVERIFIED** — The sources use `zone` as the `domainLabel` and `failure-domain/zone` as a `--domainlabels` value.
> They do not state the exact rule that maps a node label to a `domainLabel`. Check after the node plugins restart
> that the driver advertises the zone key:

```bash
kubectl get csinode -o json | jq '.items[] | {node: .metadata.name, keys: [.spec.drivers[] | select(.name=="rbd.csi.ceph.com") | .topologyKeys]}'
```

A volume in a zone-specific pool is reachable only while its zone is available. Do not use the feature for data that
must survive a zone outage without a mirror or a second copy.

## Read affinity

With read affinity, krbd maps the image with `read_from_replica=localize` and a CRUSH location built from node labels.
Reads are then served by the OSD closest in the CRUSH map. The chart comment recommends it on kernel 5.8 or later. Writes
are not affected.

Turn it on in the chart and name the labels that match the CRUSH map:

```yaml
readAffinity:
  enabled: true
  crushLocationLabels:
    - topology.kubernetes.io/region
    - topology.kubernetes.io/zone
```

These chart values set the node plugin flags `--enable-read-affinity` and `--crush-location-labels`. Per cluster, the
same keys sit inside a `csiConfig` entry, and they override the command-line labels for that cluster
(`docs/rbd/deploy.md`):

```yaml
csiConfig:
  - clusterID: REPLACE_WITH_FSID
    monitors:
      - "10.10.10.11:3300"
      - "10.10.10.12:3300"
      - "10.10.10.13:3300"
    readAffinity:
      enabled: true
      crushLocationLabels:
        - topology.kubernetes.io/region
        - topology.kubernetes.io/zone
```

Label values must match bucket names in the CRUSH map, and dots in label values are replaced with dashes. Compare the
two sides before you enable it:

```bash
kubectl get nodes -L topology.kubernetes.io/region -L topology.kubernetes.io/zone
ceph osd tree
```

> **UNVERIFIED** — Whether an already mapped volume picks up the setting only after it is remapped, and whether the
> `enabled` value in `csiConfig` must be a string in the JSON form, are not settled in these sources. The v3.18.2 sample
> file quotes it as a string. Check the rendered `ceph-csi-config` ConfigMap and a remapped volume's krbd options.

## Limiting volumes (QoS)

A VolumeAttributesClass (`storage.k8s.io/v1`) changes the limits of an existing claim. Kubernetes 1.34 is the first
release where it is GA. The class names the driver and carries the parameters. ceph-csi has two families. Do not mix
them in one class.

| Family | Mounter | Parameters | Requirement |
|---|---|---|---|
| Traditional (rbd-nbd) | `mounter: rbd-nbd` in the StorageClass | `baseIops`, `maxIops`, `baseBps`, `maxBps`, `iopsPerGiB`, `bpsPerGiB`, `baseVolSizeBytes` | rbd-nbd on the nodes |
| Cgroup v2 (krbd) | krbd (default) | `maxReadIops`, `maxWriteIops`, `maxReadBps`, `maxWriteBps` | Cgroup v2 on every node; the node-publish secret set in the StorageClass or the CSI ConfigMap |

Each cgroup value is a non-negative integer, `"max"` removes the limit, and `"0"` throttles I/O completely.

```yaml
apiVersion: storage.k8s.io/v1
kind: VolumeAttributesClass
metadata:
  name: rbd-cgroup-qos
driverName: rbd.csi.ceph.com
parameters:
  maxReadIops: "1000"
  maxWriteIops: "2000"
  maxReadBps: "104857600"
  maxWriteBps: "209715200"
```

```bash
APP_NAMESPACE=REPLACE_WITH_NAMESPACE
kubectl apply -f rbd-cgroup-qos.yaml
kubectl -n "$APP_NAMESPACE" patch pvc rbd-pvc --type merge -p '{"spec":{"volumeAttributesClassName":"rbd-cgroup-qos"}}'
kubectl -n "$APP_NAMESPACE" get pvc rbd-pvc -o jsonpath='{.status.currentVolumeAttributesClassName}{"\n"}'
```

The class needs its modify secret. Its StorageClass parameters are `csi.storage.k8s.io/controller-modify-secret-name`
and `-namespace`. A claim made without them can be changed only after the PV carries the annotations
`volume.kubernetes.io/controller-modify-secret-name` and `volume.kubernetes.io/controller-modify-secret-namespace`.
The stage and publish secrets cannot be added to an existing PV (VolumeAttributesClass docs).

The upstream docs require csi-provisioner v6.1 or later and csi-resizer v2.1 or later for secret support in this path.
Check the sidecar versions in the chart you deploy.

## CephFS metadata pinning

With several active MDS ranks, a VolumeAttributesClass can pin a CephFS subvolume. Set exactly one of these parameters
(`docs/cephfs/deploy.md`, `examples/cephfs/volumeattributesclass.yaml`):

| Parameter | Value | Meaning |
|---|---|---|
| `mds-pin-export` | integer of -1 or more | Pin to that MDS rank; `-1` removes the pin |
| `mds-pin-distributed` | `"1"` or `"0"` | Distributed pin on or off |
| `mds-pin-random` | `0.0` to `1.0` | Random ephemeral pin with that probability |

```yaml
apiVersion: storage.k8s.io/v1
kind: VolumeAttributesClass
metadata:
  name: cephfs-distributed
driverName: cephfs.csi.ceph.com
parameters:
  mds-pin-distributed: "1"
```

The driver runs `ceph fs subvolume pin` for the subvolume. Pinning helps only when one rank is saturated while others
are idle. Look at the ranks first:

```bash
FS_NAME=REPLACE_WITH_FS_NAME
ceph fs status "$FS_NAME"
```

## Performance

Measure from the bottom up and change one thing at a time:

1. Benchmark the pool from a Ceph client, outside Kubernetes. If this is slow, CSI is not the cause. `rbd bench`
   measures an image; the image must be a test image.
2. Map a test image on one worker node and run `fio` on the mapped device.
3. Run `fio` in a pod that uses a claim from the same StorageClass.

krbd map options are set in the StorageClass `mapOptions` parameter, in the form `krbd:option,option`. The upstream
StorageClass comments show `krbd:lock_on_read,queue_depth=1024`. Set one option and measure again.

```bash
POOL=REPLACE_WITH_POOL
IMAGE=REPLACE_WITH_TEST_IMAGE
rbd bench --io-type write --io-size 4K --io-threads 16 --io-total 1G "$POOL/$IMAGE"
```

> **UNVERIFIED** — The default krbd queue depth and the effect of `read_from_replica=balance` are not stated in the
> sources read for this page. Check `rbd` kernel option documentation before you tune them.

## Image features

The StorageClass parameter `imageFeatures` sets the features of new images. The driver supports `layering`,
`journaling`, `exclusive-lock`, `object-map`, `fast-diff` and `deep-flatten`. The parameter applies when the image is
created; changing the StorageClass does not change existing images. `deep-flatten` is added for cloned images. Each
feature's dependencies are in the [Ceph RBD configuration reference](https://docs.ceph.com/en/umbrella/rbd/rbd-config-ref/).

## Several Ceph clusters

One driver installation can serve several Ceph clusters. Add one entry per cluster to `csiConfig` in the chart values.
Each entry has its own `clusterID` and monitors. Create one StorageClass and one set of Secrets per cluster. The
`rbd.rados-namespace` option of the sample ConfigMap stores images and metadata in a RADOS namespace of the pool; the
namespace must already exist. Clones across
RADOS namespaces are not supported; see [snapshots](snapshots-and-clones.md#clone-depth-and-snapshot-limits).

## Official references

- [ceph-csi v3.18.2 README (support table)](https://github.com/ceph/ceph-csi/blob/v3.18.2/README.md)
- [VolumeAttributesClass](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/volumeattributesclass.md)
- [Disaster recovery with csi-addons](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/disaster-recovery.md)
- [Network fencing](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/networkfence.md)
- [RBD read affinity and deploy options](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md)
- [CephFS deploy options and pinning](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md)
- [Volume group snapshots (Rook)](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Ceph-CSI/ceph-csi-volume-group-snapshot.md)
- [RBD mirroring](https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/)
- [RBD image features](https://docs.ceph.com/en/umbrella/rbd/rbd-config-ref/)
- [rbd(8)](https://docs.ceph.com/en/umbrella/man/8/rbd/)
