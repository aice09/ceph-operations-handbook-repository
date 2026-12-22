---
title: "Install the ceph-csi RBD driver with Helm"
doc_type: sop
classification: CAUTION
applies_to: "ceph-csi v3.18.2 (charts/ceph-csi-rbd); Kubernetes v1.34-1.36; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Install the ceph-csi RBD driver with Helm

> **CAUTION** — this creates a cluster-wide `CSIDriver`, ClusterRoles, a privileged DaemonSet on every worker that
> runs the chart's node plugin, and a StorageClass. Existing workloads are not changed, but a wrong `clusterID` or
> monitor list makes every new PVC fail.

## 1. Purpose

Install the upstream RBD driver (`rbd.csi.ceph.com`) from the v3.18.2 chart and verify that it can create, map and
mount one RBD volume. The chart is installed from a checkout of the tag, not from a chart repository, so the chart
version is the one reviewed here.

## 2. Scope

In scope: the RBD driver, its StorageClass and VolumeSnapshotClass, and one test PVC. Out of scope: Rook-managed
clusters ([rook-vs-upstream.md](rook-vs-upstream.md)), encryption ([encryption.md](encryption.md)), and the CephFS
driver ([install-cephfs.md](install-cephfs.md)). Snapshot CRDs and the snapshot controller are a prerequisite
([snapshots-and-clones.md](snapshots-and-clones.md)).

## 3. Applicable versions

- ceph-csi v3.18.2 (`quay.io/cephcsi/cephcsi:v3.18.2`), chart at the same tag.
- Kubernetes v1.34, v1.35 or v1.36 (tested upstream). See [compatibility.md](compatibility.md).
- Ceph Squid 19.2.x, Tentacle 20.2.x or Umbrella 21.2.x, all maintained.
- Kernel and `ceph-common` floors if you use `aes256k` keys.

## 4. Deployment method

Helm 3 from a local chart. Values come from [`examples/kubernetes/ceph-csi/rbd/values.yaml`](../../../examples/kubernetes/ceph-csi/rbd/values.yaml).
The Secret and StorageClass are applied as separate manifests (`secret.create` and `storageClass.create` are false).

```mermaid
flowchart TD
  A[Ceph prep done] --> B[Check cluster and nodes]
  B --> C[Check out tag v3.18.2]
  C --> D[Fill values and Secret]
  D --> E[helm install from ./charts/ceph-csi-rbd]
  E --> F{Pods Running?}
  F -- no --> T[Troubleshooting]
  F -- yes --> G[Apply StorageClass and snapshot class]
  G --> H[Test PVC and pod]
  H --> I{Bound and mounted?}
  I -- no --> T
  I -- yes --> J[Done]
```

## 5. Prerequisites

- Ceph side from [ceph-preparation.md](ceph-preparation.md): pool `csi` initialised for RBD, CephX user `csi-rbd`,
  `clusterID` (the `ceph fsid` value), monitor addresses.
- A Kubernetes cluster that allows privileged pods and shared mounts. The RBD deploy doc requires this of both the API
  server and kubelet (`--allow-privileged`) and of the container runtime (shared mount propagation).
- Snapshot CRDs and controller installed if you want snapshots (step 9 of [snapshots-and-clones.md](snapshots-and-clones.md)).
- `kubectl` and `helm` 3 with access to the cluster; a checkout of `https://github.com/ceph/ceph-csi` at tag `v3.18.2`.
- Each worker has the `rbd` kernel module, or the `rbd-nbd` and `nbd` modules if you use the NBD mounter.
- Filled values file and Secret, kept out of git.

## 6. Required privileges

- Cluster-admin for the install: the chart creates a `CSIDriver`, ClusterRoles, ClusterRoleBindings and a privileged
  DaemonSet.
- Ceph: only the `csi-rbd` user, never `client.admin`.
- The namespace must admit privileged pods. The node plugin sets `privileged: true` and `SYS_ADMIN`
  (`charts/ceph-csi-rbd/templates/nodeplugin-daemonset.yaml`). UNVERIFIED: the Pod Security Admission label for the
  namespace is not defined in these sources; check the policy in your cluster.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wrong `clusterID` in `csiConfig` vs StorageClass | Medium | Every PVC stays `Pending` with a config error | Use the `ceph fsid` value in both places; diff them before applying |
| Monitor list incomplete | Medium | Map and mount fail on nodes that cannot reach the listed mons | List all mons; check reachability from a worker (see [troubleshooting.md](troubleshooting.md#network-to-the-monitors)) |
| Key pasted into a shared file | Low | Credential exposure | Use `umask 077`; never `kubectl get secret -o yaml` in a log |
| Chart installed with `--reuse-values` on upgrade | Low now | Defaults change silently | The chart README recommends against `--reuse-values` |
| Node plugin cannot load `rbd` module | Medium | Pods mount fail on that node only | Check `lsmod`/`modprobe` on a test node before installing |

## 8. Pre-operation health checks

On the Ceph side (read-only):

```bash
ceph -s
ceph fsid
ceph mon dump
ceph osd pool ls detail | grep -A3 "csi"
```

On the Kubernetes side:

```bash
kubectl version
kubectl get nodes -o wide
kubectl get csidriver
kubectl get storageclass
```

Stop if `csidriver` already lists `rbd.csi.ceph.com` from a different install, or if a StorageClass already uses that
provisioner with a different `clusterID`. Both mean an existing deployment; plan an upgrade instead
([upgrades.md](upgrades.md)).

## 9. Procedure

### Step 1 — Check out the chart at the tag

```bash
git clone https://github.com/ceph/ceph-csi.git
cd ceph-csi
git checkout v3.18.2
```

### Step 2 — Create the namespace and the Secret

```bash
kubectl create namespace ceph-csi-rbd
cp ~/ceph-operations-handbook-repository/examples/kubernetes/ceph-csi/rbd/secret.yaml ./rbd-secret.yaml
```

Edit `rbd-secret.yaml` (outside git): set `userID` to `csi-rbd` and `userKey` to the key from step 6 of
[ceph-preparation.md](ceph-preparation.md). Then:

```bash
kubectl create -f rbd-secret.yaml
rm -f rbd-secret.yaml
```

### Step 3 — Fill the values file

Copy `examples/kubernetes/ceph-csi/rbd/values.yaml` to `rbd-values.yaml` and replace every `REPLACE_WITH_…` value:
`clusterID`, the three monitor addresses, and `storageClass.pool`. Keep `secret.create: false` and
`storageClass.create: false`.

### Step 4 — Install the chart

```bash
helm install --namespace ceph-csi-rbd ceph-csi-rbd ./charts/ceph-csi-rbd -f rbd-values.yaml
helm status --namespace ceph-csi-rbd ceph-csi-rbd
```

### Step 5 — Wait for the plugin pods

```bash
kubectl -n ceph-csi-rbd get all
```

The node plugin runs one pod per worker; the provisioner runs `replicaCount` pods (three by default). Both must reach
`Running` with all containers ready.

### Step 6 — Create the StorageClass and the snapshot class

Edit `examples/kubernetes/ceph-csi/rbd/storageclass.yaml` and `volumesnapshotclass.yaml` with the same `clusterID`
and pool, then:

```bash
kubectl create -f storageclass.yaml
kubectl create -f volumesnapshotclass.yaml
```

The snapshot class is only accepted when the snapshot CRDs exist ([snapshots-and-clones.md](snapshots-and-clones.md)).

### Step 7 — Run a test PVC and pod

```bash
kubectl create namespace rbd-test
kubectl -n rbd-test create -f ~/ceph-operations-handbook-repository/examples/kubernetes/ceph-csi/rbd/pvc.yaml
kubectl -n rbd-test get pvc rbd-pvc
```

Wait for `Bound`. Mount it in a throwaway pod (use the workloads example in [workloads.md](workloads.md)), write a
file, and read it back. Then delete the test pod and the PVC with the rules in [removal.md](removal.md).

## 10. Expected output

Illustrative output of `kubectl -n ceph-csi-rbd get all`, shaped after the upstream deploy doc:

```text
NAME                              READY   STATUS    RESTARTS   AGE
pod/ceph-csi-rbd-nodeplugin-fptqr           3/3     Running   0          21s
pod/ceph-csi-rbd-provisioner-0   7/7     Running   0          22s
```

Illustrative output of the test PVC:

```text
NAME      STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS
rbd-pvc   Bound    pvc-7f3c9a2e-5b1d-4c8e-9a61-2d0e4b8f1c3a   10Gi       RWO            csi-rbd-sc
```

The v3.18.2 raw manifests (`deploy/rbd/kubernetes`, names `csi-rbdplugin-provisioner` and `csi-rbdplugin`) put seven containers in the provisioner pod (driver, provisioner,
snapshotter, attacher, resizer, controller helper and liveness) and three in each node pod. The chart renders its own
container list, so compare with `helm template` output or the pod spec of your release.

## 11. Validation

- Both the provisioner and node plugin pods are `Running`.
- `kubectl get pvc rbd-pvc` shows `Bound`.
- `rbd ls` on a Ceph admin host lists an image named `csi-vol-…` in pool `csi`, and it shows the same image size.
- The test pod mounts `/var/lib/www/html` (or your path) as an `ext4` filesystem: `df -h` inside the container.
- Provisioner logs show no CephX or permission errors: `kubectl -n ceph-csi-rbd logs deploy/ceph-csi-rbd-provisioner -c csi-rbdplugin`
  (the name follows the chart's fullname; check `kubectl get deploy`).

## 12. Rollback

Remove the test workload first, then the StorageClass. Do not uninstall the driver while PVCs created from it are
still mounted: the mounts are served by the node plugin.

```bash
kubectl delete -f storageclass.yaml
helm uninstall --namespace ceph-csi-rbd ceph-csi-rbd
```

RBD images that were created stay in Ceph. Deleting a PVC with `reclaimPolicy: Delete` deletes its image. Read
[removal.md](removal.md) before deleting any PVC.

## 13. Escalation

Escalate to the storage owner when:

- Pods fail to start on several nodes at once, or the monitors are unreachable from workers.
- A CephX error appears in the provisioner or node logs after the key was verified.
- The Pod Security policy blocks the privileged pods and the policy owner has not approved an exception.

Give them the chart tag, the values file (without the key), `kubectl get all` output, and the container logs.

## 14. Post-operation checks

- `kubectl get csidriver rbd.csi.ceph.com` shows `FSGROUPPOLICY File` and `ATTACHREQUIRED true` (the chart's values).
- The StorageClass and snapshot class reference the same `clusterID`.
- Metrics endpoints respond on the service in the release namespace (chart `httpMetrics`).
- Record the chart tag, image tags and the `clusterID` in the change record.

## 15. Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/README.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/values.yaml>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/examples/README.md>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-kubernetes/>
