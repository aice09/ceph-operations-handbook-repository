---
title: "Install ceph-csi from raw manifests"
doc_type: guide
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Kubernetes v1.34-1.36; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Install ceph-csi from raw manifests

> **CAUTION** — this creates a cluster-wide `CSIDriver`, ClusterRoles and ClusterRoleBindings, a privileged Deployment
> and a privileged DaemonSet. It does not change existing workloads. A wrong namespace, ConfigMap or `clusterID` leaves
> the driver pods unable to start, and nothing else is affected.

## 1. Purpose

Install the RBD driver from the raw YAML in the v3.18.2 tree, without Helm. Use this when a chart is not allowed, or when
you want to read exactly what runs. Each file is applied with `kubectl`, so every object is visible in review.

## 2. Scope

In scope: the RBD driver manifests and the configuration objects they mount. Out of scope: the CephFS driver (the same
pattern, with the files listed in section 12), StorageClasses and the test PVC ([install-rbd.md](install-rbd.md), steps 6
and 7), and Rook-managed clusters ([rook-vs-upstream.md](rook-vs-upstream.md)).

The ceph-csi documentation says the operator is "the preferred way to deploy Ceph-CSI on Kubernetes"
([docs/index.md](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/index.md)). The Helm chart and these manifests are the
manual paths.

## 3. Applicable versions

- ceph-csi v3.18.2: `quay.io/cephcsi/cephcsi:v3.18.2` and the sidecar images pinned in the manifests.
- Kubernetes v1.34, v1.35 or v1.36 ([compatibility.md](compatibility.md)).
- Ceph Squid 19.2.x, Tentacle 20.2.x or Umbrella 21.2.x.

## 4. Prerequisites and site values

Finish [external-cluster.md](external-cluster.md) first. It creates the CephX user and its Secret, and it explains the
ConfigMap and the monitor ports. The Secret `csi-rbd-secret` must exist in the driver namespace before you create the
StorageClass.

```bash
# Site values: replace every REPLACE_WITH_ value.
NS=ceph-csi-rbd
FSID=REPLACE_WITH_FSID                      # ceph fsid, external-cluster.md section 6
CSI_TAG=v3.18.2
MANIFEST_DIR="$HOME/ceph-csi-rbd-manifests" # edited copies; keep in Git without Secrets
WORK_DIR=$(mktemp -d)                       # clone and scratch files
umask 077
```

Your Kubernetes cluster must allow privileged pods. The upstream RBD deploy guide requires `--allow-privileged` on the API
server and the kubelet, and shared mount propagation in the container runtime
([rbd/deploy.md](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md)).

> **UNVERIFIED** — the Pod Security admission label that the namespace needs is not defined in these sources. Check the
> policy in your cluster, as [install-rbd.md](install-rbd.md#6-required-privileges) also notes.

## 5. Three traps in the upstream manifests

1. **The namespace is hard-coded.** Service accounts, ClusterRoleBinding subjects, the provisioner Role and the workloads
   say `namespace: default`, each with the comment "replace with non-default namespace name". Rewrite them to your
   namespace before you apply anything. Passing `-n` to `kubectl` does not override the namespace written in a file.
2. **Two ConfigMaps are not in `deploy/rbd/kubernetes`.** Both pod templates mount `ceph-config` (shipped as
   `deploy/ceph-conf.yaml`) and `ceph-csi-encryption-kms-config` (not shipped for RBD). Neither mount is marked optional,
   so the pods do not start until both exist.
3. **The shipped `csi-config-map.yaml` is an empty list.** It holds `config.json: []`. Replace it with your cluster entry
   before the pods start, or the drivers have no monitor list.

## 6. Fetch the tag and copy the manifests

```bash
git clone --depth 1 --branch "$CSI_TAG" https://github.com/ceph/ceph-csi.git "$WORK_DIR/ceph-csi"
SRC="$WORK_DIR/ceph-csi/deploy"
mkdir -p "$MANIFEST_DIR"
cp "$SRC/rbd/kubernetes/csidriver.yaml" \
   "$SRC/rbd/kubernetes/csi-provisioner-rbac.yaml" \
   "$SRC/rbd/kubernetes/csi-nodeplugin-rbac.yaml" \
   "$SRC/rbd/kubernetes/csi-rbdplugin-provisioner.yaml" \
   "$SRC/rbd/kubernetes/csi-rbdplugin.yaml" \
   "$SRC/ceph-conf.yaml" \
   "$MANIFEST_DIR/"
rm -f "$MANIFEST_DIR/csi-config-map.yaml"
sed -i "s/namespace: default/namespace: $NS/" "$MANIFEST_DIR"/*.yaml
grep -n 'namespace: default' "$MANIFEST_DIR"/*.yaml || echo "no default namespace left"
```

The upstream `csi-config-map.yaml` is not copied, because it holds only an empty list. The ConfigMap you create in
section 7 replaces it.

Check the images the manifests pin. They must all be the v3.18.2 driver image and the sidecar tags in the tree:

```bash
grep -h 'image:' "$MANIFEST_DIR"/*.yaml | sort -u
```

## 7. Create the namespace and the configuration objects

Create the namespace, then the ConfigMaps that the pods mount. All of them go into the driver namespace, because the
manifests do not name a namespace for them.

```bash
kubectl create namespace "$NS"
kubectl -n "$NS" apply -f "$MANIFEST_DIR/ceph-conf.yaml"
```

Write `config.json` with your cluster entry. Use the JSON in
[external-cluster.md, section 11](external-cluster.md#11-the-cluster-configmap), with the same `clusterID` and monitors
as the StorageClass. Then create the ConfigMap from the file:

```bash
kubectl -n "$NS" create configmap ceph-csi-config --from-file=config.json="$WORK_DIR/config.json"
```

The encryption KMS ConfigMap is mounted by both pods. Without encryption it holds an empty object, which is the default
`encryptionKMSConfig: {}` in the chart ([values.yaml](https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/values.yaml)):

```bash
kubectl -n "$NS" create configmap ceph-csi-encryption-kms-config --from-literal=config.json='{}'
```

Encryption is covered in [encryption.md](encryption.md). Replace this ConfigMap's content there before you enable encryption.

## 8. Apply the cluster objects, the RBAC, then the workloads

Apply in this order. The CSIDriver and RBAC come first, and the workloads last, because the workloads mount the
ConfigMaps from section 7.

```bash
kubectl apply -f "$MANIFEST_DIR/csidriver.yaml"
kubectl apply -f "$MANIFEST_DIR/csi-provisioner-rbac.yaml"
kubectl apply -f "$MANIFEST_DIR/csi-nodeplugin-rbac.yaml"
kubectl apply -f "$MANIFEST_DIR/csi-rbdplugin-provisioner.yaml"
kubectl apply -f "$MANIFEST_DIR/csi-rbdplugin.yaml"
```

The order matches the upstream RBD deploy guide. The guide creates the ConfigMaps between the RBAC and the workloads;
creating them first, as here, avoids pods that wait on a missing mount.

## 9. Check

```bash
kubectl -n "$NS" rollout status deployment/csi-rbdplugin-provisioner --timeout=5m
kubectl -n "$NS" rollout status daemonset/csi-rbdplugin --timeout=5m
kubectl -n "$NS" get pods -o wide
kubectl -n "$NS" logs deployment/csi-rbdplugin-provisioner -c csi-rbdplugin --tail=20
kubectl get csidriver rbd.csi.ceph.com
```

The provisioner Deployment sets `replicas: 3`, and each provisioner pod has seven containers. The node DaemonSet has one
pod per node that it can schedule on, with three containers each. The manifests add no tolerations, so tainted nodes get
no node pod unless you add them.

Illustrative output of `kubectl -n ceph-csi-rbd get pods`, shaped after the replica count and container count above:

```text
NAME                                         READY   STATUS    RESTARTS   AGE
csi-rbdplugin-4kd8p                          3/3     Running   0          41s
csi-rbdplugin-provisioner-5d9c7f6b8-2xk4q    7/7     Running   0          41s
csi-rbdplugin-provisioner-5d9c7f6b8-7mbnz    7/7     Running   0          41s
csi-rbdplugin-provisioner-5d9c7f6b8-w9jtd    7/7     Running   0          41s
```

Look at the provisioner log for CephX or monitor errors. A `permission denied` line usually means the caps in
[external-cluster.md](external-cluster.md#9-cephx-users-and-caps) or the Secret key is wrong.

## 10. Differences from the Helm chart

The chart renders its own objects from values. The manifests are fixed files. Other pages use the chart's names, so
translate with this table.

| Item | Manifests (v3.18.2) | Chart (`charts/ceph-csi-rbd`) |
|---|---|---|
| Provisioner Deployment | `csi-rbdplugin-provisioner`, `replicas: 3` | Name derived from the Helm release ([_helpers.tpl](https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/templates/_helpers.tpl)); `replicaCount: 3` by default |
| Node DaemonSet | `csi-rbdplugin` | Name derived from the release |
| Pod labels | `app=csi-rbdplugin-provisioner`; `app=csi-rbdplugin` | `app` set to the chart name, plus a `component` label |
| Volume group snapshots | `--feature-gates=CSIVolumeGroupSnapshot=true` on `csi-snapshotter` | `enableVolumeGroupSnapshots: false` by default |
| Tolerations | None | `tolerations: []` by default; set your own |
| `ceph-csi-config` ConfigMap | You create it (section 7) | Rendered from `csiConfig` |
| `ceph-csi-encryption-kms-config` ConfigMap | You create it (section 7) | Rendered from `encryptionKMSConfig` |

## 11. Continue

Create the StorageClass and the snapshot class with the same `clusterID` and pool, then run the test PVC and pod, as in
[install-rbd.md](install-rbd.md), steps 6 and 7. The example files are
[`examples/kubernetes/ceph-csi/rbd/storageclass.yaml`](../../../examples/kubernetes/ceph-csi/rbd/storageclass.yaml) and
[`examples/kubernetes/ceph-csi/rbd/secret.yaml`](../../../examples/kubernetes/ceph-csi/rbd/secret.yaml).

Keep the edited files in Git, but never a Secret: the `config.json` holds monitor addresses and the cluster ID only, and
the CephX keys stay in the Secrets. Each upgrade needs the same namespace edit applied to the new tag's files.

## 12. CephFS

The CephFS driver uses the same pattern with files from `deploy/cephfs/kubernetes`: `csidriver.yaml` (name
`cephfs.csi.ceph.com`), `csi-provisioner-rbac.yaml` and `csi-nodeplugin-rbac.yaml` (names prefixed `cephfs-`),
`csi-cephfsplugin-provisioner.yaml` and `csi-cephfsplugin.yaml`. It mounts the same `ceph-config`,
`ceph-csi-config` and `ceph-csi-encryption-kms-config` ConfigMaps. Its RBAC names do not clash with the RBD ones.

> **UNVERIFIED** — whether the CephFS manifests need the same namespace edits and apply order as RBD. The sources were
> checked for the RBD path only. Read `deploy/cephfs/kubernetes/cephfs.md` at the tag and grep the CephFS files before you
> apply them.

## 13. Rollback

Delete the workloads first, then the cluster objects. Do not delete the CSIDriver while PVCs from it are mounted: the
node plugin serves those mounts.

```bash
kubectl delete -f "$MANIFEST_DIR/csi-rbdplugin.yaml"
kubectl delete -f "$MANIFEST_DIR/csi-rbdplugin-provisioner.yaml"
```

Remove the RBAC, the CSIDriver and the ConfigMaps only after you confirm that no PVC still uses the driver. Read
[removal.md](removal.md) first. Deleting a PVC with `reclaimPolicy: Delete` deletes its RBD image.

## Official references

- [RBD deployment guide (v3.18.2)](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md)
- [CephFS deployment guide (v3.18.2)](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md)
- [RBD manifests (v3.18.2)](https://github.com/ceph/ceph-csi/tree/v3.18.2/deploy/rbd/kubernetes)
- [CephFS manifests (v3.18.2)](https://github.com/ceph/ceph-csi/tree/v3.18.2/deploy/cephfs/kubernetes)
- [RBD chart (v3.18.2)](https://github.com/ceph/ceph-csi/tree/v3.18.2/charts/ceph-csi-rbd)
- [Ceph-CSI documentation index (v3.18.2)](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/index.md)
