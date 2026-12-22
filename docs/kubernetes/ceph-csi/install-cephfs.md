---
title: "Install the ceph-csi CephFS driver with Helm"
doc_type: sop
classification: CAUTION
applies_to: "ceph-csi v3.18.2 (charts/ceph-csi-cephfs); Kubernetes v1.34-1.36; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Install the ceph-csi CephFS driver with Helm

> **CAUTION** — this creates a cluster-wide `CSIDriver`, ClusterRoles and a privileged node DaemonSet. Existing workloads
> are not changed, but a missing subvolume group or wrong `fsName` leaves every new PVC `Pending`.

## 1. Purpose

Install the upstream CephFS driver (`cephfs.csi.ceph.com`) from the v3.18.2 chart, and verify that a ReadWriteMany
volume can be created, shared by two pods and deleted. The chart is installed from a checkout of the tag.

## 2. Scope

In scope: the CephFS driver, its StorageClass and snapshot class, and one RWX test. Out of scope: the RBD driver
([install-rbd.md](install-rbd.md)), Rook ([rook-vs-upstream.md](rook-vs-upstream.md)), and the NFS driver (alpha).
The filesystem and subvolume group are prepared in [ceph-preparation.md](ceph-preparation.md).

## 3. Applicable versions

- ceph-csi v3.18.2 and the chart at the same tag.
- Kubernetes v1.34, v1.35 or v1.36 (tested upstream).
- A maintained Ceph series (Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x). Volume group snapshots are not covered here.
- Kernel 4.17 or newer for the kernel mounter. Older kernels fall back to FUSE, which the upgrade guide warns about.

## 4. Deployment method

Helm 3 from a local chart with [`examples/kubernetes/ceph-csi/cephfs/values.yaml`](../../../examples/kubernetes/ceph-csi/cephfs/values.yaml).
`secret.create` and `storageClass.create` are false; the Secret and StorageClass are separate manifests.

```mermaid
flowchart TD
  A[Filesystem and subvolume group exist] --> B[Check out tag v3.18.2]
  B --> C[Fill values and Secret]
  C --> D[helm install from ./charts/ceph-csi-cephfs]
  D --> E{Pods Running?}
  E -- no --> T[Troubleshooting]
  E -- yes --> F[Apply StorageClass]
  F --> G[RWX test PVC shared by two pods]
  G --> H{Bound and shared?}
  H -- no --> T
  H -- yes --> I[Done]
```

## 5. Prerequisites

- `ceph fs ls` lists the filesystem named in `fsName`, and `ceph fs subvolumegroup ls <fs>` lists `csi`.
- CephX user `csi-cephfs` with the caps in [ceph-preparation.md](ceph-preparation.md#cephfs-user).
- The Kubernetes cluster allows privileged pods; the node plugin runs with `hostNetwork: true` and `SYS_ADMIN`.
- Worker kernel: CephFS kernel client present, or the FUSE client if you accept the FUSE limits in [upgrades.md](upgrades.md).

## 6. Required privileges

- Cluster-admin for the install.
- Ceph: only `csi-cephfs`, never `client.admin`.
- Namespace that admits privileged pods (see [install-rbd.md](install-rbd.md#6-required-privileges); the Pod Security
  label is UNVERIFIED in these sources).

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Subvolume group `csi` missing | Medium | PVCs stay `Pending` | Create it first (ceph-preparation step 4) |
| `fsName` wrong | Medium | Provisioning fails | Compare with `ceph fs ls` |
| Node without CephFS kernel client falls back to FUSE | Low | Mounts disconnect on plugin restart | Plan the node restart, see [upgrades.md](upgrades.md#9-procedure) |
| Key in shared logs | Low | Credential exposure | `umask 077`; no `kubectl get secret -o yaml` |

## 8. Pre-operation health checks

```bash
ceph -s
ceph fs ls
ceph fs subvolumegroup ls cephfs
ceph mon dump
```

```bash
kubectl get csidriver
kubectl get storageclass
```

Stop if `cephfs.csi.ceph.com` already exists from another install. Plan an upgrade instead.

## 9. Procedure

### Step 1 — Check out the tag

```bash
git clone https://github.com/ceph/ceph-csi.git
cd ceph-csi
git checkout v3.18.2
```

### Step 2 — Namespace and Secret

```bash
kubectl create namespace ceph-csi-cephfs
cp ~/ceph-operations-handbook-repository/examples/kubernetes/ceph-csi/cephfs/secret.yaml ./cephfs-secret.yaml
```

Set `userID: csi-cephfs` and `userKey` in `cephfs-secret.yaml` (outside git), then `kubectl create -f cephfs-secret.yaml`
and `rm -f cephfs-secret.yaml`.

### Step 3 — Values

Copy `examples/kubernetes/ceph-csi/cephfs/values.yaml` to `cephfs-values.yaml`. Replace `clusterID`, the three monitor
addresses, `storageClass.fsName` and the subvolume group in `csiConfig[].cephFS.subvolumeGroup` (`csi` by default).

### Step 4 — Install

```bash
helm install --namespace ceph-csi-cephfs ceph-csi-cephfs ./charts/ceph-csi-cephfs -f cephfs-values.yaml
kubectl -n ceph-csi-cephfs get all
```

### Step 5 — StorageClass and RWX test

```bash
kubectl create -f ~/ceph-operations-handbook-repository/examples/kubernetes/ceph-csi/cephfs/storageclass.yaml
kubectl create namespace cephfs-test
kubectl -n cephfs-test create -f ~/ceph-operations-handbook-repository/examples/kubernetes/ceph-csi/cephfs/pvc-rwx.yaml
kubectl -n cephfs-test get pvc cephfs-pvc
```

Start two replicas of [`deployment-rwx.yaml`](../../../examples/kubernetes/ceph-csi/cephfs/deployment-rwx.yaml) (or two pods
on different nodes), write a file from one, and read it from the other.

## 10. Expected output

Illustrative output of `kubectl -n cephfs-test get pvc cephfs-pvc`:

```text
NAME         STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS
cephfs-pvc   Bound    pvc-95308c75-6c93-4928-a551-6b5137192209   10Gi       RWX            csi-cephfs-sc
```

The CephFS node pods show the same container set as the RBD node pods (driver, registrar, liveness) with `3/3 Running`.

## 11. Validation

- The PVC is `Bound` and the two pods are `Running` on different nodes.
- A file written by one pod is visible to the other.
- On the Ceph side, `ceph fs subvolume ls cephfs --group_name csi` lists a `csi-vol-…` subvolume (see
  [subvolumes.md](../../storage/cephfs/subvolumes.md)).

## 12. Rollback

Delete the test workload, then the PVC, then the StorageClass. Do not uninstall the driver while volumes are mounted.

```bash
kubectl delete -f storageclass.yaml
helm uninstall --namespace ceph-csi-cephfs ceph-csi-cephfs
```

Dynamically provisioned CephFS volumes are deleted by the driver when their PVC is deleted with `reclaimPolicy: Delete`.
Statically provisioned volumes from plugin versions up to 1.0.0 are not deleted by the driver (CephFS deploy doc). Read
[removal.md](removal.md) first.

## 13. Escalation

Escalate to the storage owner for pods that cannot mount on several nodes, `Pending` PVCs with no provisioner error, or
any change to the filesystem or subvolume group. Provide the chart tag, values without the key, and logs.

## 14. Post-operation checks

- `kubectl get csidriver cephfs.csi.ceph.com` shows the expected `fsGroupPolicy`.
- StorageClass `clusterID` and `fsName` match the values file.
- Record chart tag, image tags and `clusterID` in the change record.

## 15. Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-cephfs/README.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-cephfs/values.yaml>
- <https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/>
