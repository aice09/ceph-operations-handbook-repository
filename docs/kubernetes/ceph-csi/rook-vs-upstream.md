---
title: "Rook, the CSI operator, or upstream ceph-csi"
doc_type: guide
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi, ceph-csi-operator, Rook"
verified: "2026-12-22"
---

# Rook, the CSI operator, or upstream ceph-csi

All options run the **same driver image**. They differ in who writes the Deployment, DaemonSet and ConfigMap, and in the names you see afterwards.

## Choose

```mermaid
flowchart TD
  A{Is Rook installed or planned?} -- yes --> R[Let Rook deploy CSI.<br/>Never add a second ceph-csi by hand]
  A -- no --> B{Can you run an operator?}
  B -- yes --> O[ceph-csi-operator<br/>recommended by upstream]
  B -- no --> C{Is Helm available?}
  C -- yes --> H[Helm charts]
  C -- no --> M[Raw manifests]
```

| | Raw manifests | Helm charts | ceph-csi-operator | Rook |
|---|---|---|---|---|
| Upstream position | Deprecated, being phased out | Deprecated, being phased out | Recommended | Its own project; uses the operator |
| Configuration | You edit YAML | values file | Custom resources | CephCluster and Driver resources |
| Creates Ceph pools and users | No | No | No | Yes, for clusters it manages; an export script for external ones |
| Driver name | `rbd.csi.ceph.com` | `rbd.csi.ceph.com` | Name of the Driver resource | `rook-ceph.rbd.csi.ceph.com` (operator namespace prefix) |
| `clusterID` | Your choice, use the fsid | same | **Name of the ClientProfile** | Usually the namespace, `rook-ceph` |
| Pods | `csi-rbdplugin-*` | `ceph-csi-rbd-provisioner-*`, `-nodeplugin-*` | `rbd.csi.ceph.com-ctrlplugin-*`, `-nodeplugin-*` | same pattern with the `rook-ceph.` prefix |
| Snapshot sidecar | On | On | `snapshotPolicy`, default `none` | `snapshotPolicy` |

The sources are not consistent: the Ceph documentation recommends the operator and marks charts and manifests as deprecated, while the operator's repository still calls its own Helm installation experimental. The manifest installation of the operator, shown below, does not carry that label.

This handbook documents charts and manifests in detail because many running clusters use them and because they show every part.

## Why the names matter

`driver` and `volumeHandle` are written into each PV and cannot be changed. Changing the driver name or the `clusterID` leaves existing volumes that nothing can mount. When you move between methods, keep:

- the same driver name (`rbd.csi.ceph.com`),
- the same `clusterID`,
- the Secrets **in the same namespace with the same names**, because PVs point at them.

Moving into or out of Rook changes the driver name. Existing PVs then need a copy of the data, or new static PVs made with care; there is no in-place switch.

## ceph-csi-operator in short

```bash
VERSION=v1.1.2
kubectl create -f "https://raw.githubusercontent.com/ceph/ceph-csi-operator/$VERSION/deploy/all-in-one/install.yaml"
kubectl -n ceph-csi-operator-system get pods
```

Then apply [`operator-rbd.yaml`](../../../examples/kubernetes/rbd/operator-rbd.yaml), after you change the monitors. It holds two Driver resources, a CephConnection and a ClientProfile named `ceph-main`.

```bash
kubectl apply -f examples/kubernetes/rbd/operator-rbd.yaml
kubectl -n ceph-csi-operator-system get driver,cephconnection,clientprofile
kubectl get csidriver
```

StorageClasses must then say `clusterID: ceph-main` instead of the fsid. If you migrate from charts, name the ClientProfile after the `clusterID` that your PVs already carry.

Resources:

| Resource | Purpose |
|---|---|
| OperatorConfig | Defaults for every driver: log level, images |
| Driver | One driver to deploy: snapshot policy, encryption, client type, resources |
| CephConnection | Monitor list, read affinity |
| ClientProfile | The clusterID: connection plus CephFS group, RADOS namespace |
| ClientProfileMapping | Pool and cluster ID translation after a mirroring failover |

### Migrating from charts or manifests

The [operator's migration guide](https://github.com/ceph/ceph-csi-operator/blob/v1.1.2/docs/migration.md) removes the old driver before the new one runs. During that window running pods with kernel mounts continue, but no pod can start with a volume, and restarted pods fail to mount. Plan a maintenance window, back up the ConfigMaps, RBAC and CSIDriver objects, and never delete the old namespace: the Secrets that existing PVs use live there. Neither guide nor this handbook tested that migration on your versions; rehearse it.

## Rook with an existing external Ceph cluster

Rook can manage only the CSI side of a cluster built with cephadm. Its [export script](https://github.com/rook/rook/blob/v1.21.5/Documentation/CRDs/Cluster/external-cluster/provider-export.md) creates separate provisioner and node users and prints the values to import. Rook then maintains the monitor list, which is its main advantage over a static ConfigMap.

## Official references

- [Ceph CSI deployment options](https://docs.ceph.com/en/latest/csi/deployment/)
- [ceph-csi-operator v1.1.2](https://github.com/ceph/ceph-csi-operator/tree/v1.1.2)
- [Rook: Ceph CSI drivers](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Ceph-CSI/ceph-csi-drivers.md)
