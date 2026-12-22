---
title: "Install Ceph CSI with Helm"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi Helm charts"
verified: "2026-12-22"
---

# Install Ceph CSI with Helm

Two charts, one per driver. Finish [external cluster configuration](external-cluster.md) first: this page assumes the namespaces and Secrets exist.

Upstream now recommends the [CSI operator](rook-vs-upstream.md) for new clusters and is phasing the charts out. Do not use the charts in a cluster where Rook runs.

## Before you start

- [Compatibility checklist](compatibility.md#checklist-before-an-install-or-upgrade) done.
- No other instance of the driver: `kubectl get csidriver` shows neither `rbd.csi.ceph.com` nor `cephfs.csi.ceph.com`. Two installations with one driver name overwrite each other's node socket.
- Cluster-admin rights, because the charts create ClusterRoles and CSIDriver objects.
- The driver namespaces admit privileged pods. If Pod Security Admission is enforced:

```bash
for ns in ceph-csi-rbd ceph-csi-cephfs; do
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f -
  kubectl label namespace "$ns" pod-security.kubernetes.io/enforce=privileged --overwrite
done
```

## 1. Add the repository and pin the version

```bash
CHART_VERSION=3.18.2
helm repo add ceph-csi https://ceph.github.io/csi-charts
helm repo update
helm search repo ceph-csi --versions | head
helm show chart ceph-csi/ceph-csi-rbd --version "$CHART_VERSION"
```

> **UNVERIFIED** — that the repository carries chart version 3.18.2. It was not reachable while this page was written; the charts were tested from the `v3.18.2` source tag, where the chart version is a placeholder. The search command above shows what exists.

If the repository is not reachable for you either, install from the tag:

```bash
git clone --depth 1 --branch v3.18.2 https://github.com/ceph/ceph-csi.git
helm lint ceph-csi/charts/ceph-csi-rbd
```

and use `ceph-csi/charts/ceph-csi-rbd` as the chart path, without `--version`.

## 2. Edit the values

Start from [`rbd/values-ceph-csi-rbd.yaml`](../../../examples/kubernetes/rbd/values-ceph-csi-rbd.yaml) and [`cephfs/values-ceph-csi-cephfs.yaml`](../../../examples/kubernetes/cephfs/values-ceph-csi-cephfs.yaml). Replace the fsid and the monitor addresses.

| Value | Default | Comment |
|---|---|---|
| `csiConfig` | `[]` | Becomes the cluster ConfigMap |
| `provisioner.replicaCount` | 3 | Anti-affinity allows one per node: with two nodes, one replica stays Pending |
| `nodeplugin.tolerations` | none | The plugin must run on every node that runs stateful pods |
| `nodeplugin.updateStrategy` | `RollingUpdate` | Use `OnDelete` if you use FUSE mounts |
| `nodeplugin.httpMetrics`, `provisioner.httpMetrics` | on | Metrics service |
| `secret.create`, `storageClass.create` | `false` | Keep false: a Secret in values ends up in Helm's release history |
| `provisioner.snapshotter.args.enableVolumeGroupSnapshots` | `false` | [Group snapshots](advanced.md#volume-group-snapshots) |
| `rbac.leastPrivileges` (CephFS) | `true` | Leave on |
| `topology.domainLabels` | `[]` | [Topology](advanced.md#topology-aware-provisioning) |

Check the rendered output before it reaches the cluster:

```bash
helm template ceph-csi-rbd ceph-csi/ceph-csi-rbd --version "$CHART_VERSION" \
  --namespace ceph-csi-rbd -f examples/kubernetes/rbd/values-ceph-csi-rbd.yaml > /tmp/rbd-rendered.yaml
grep -E 'image:|clusterID' /tmp/rbd-rendered.yaml | sort | uniq -c
```

## 3. Install

```bash
CHART_VERSION=3.18.2
helm install ceph-csi-rbd ceph-csi/ceph-csi-rbd --version "$CHART_VERSION" \
  --namespace ceph-csi-rbd --create-namespace \
  -f examples/kubernetes/rbd/values-ceph-csi-rbd.yaml --wait --timeout 5m
helm install ceph-csi-cephfs ceph-csi/ceph-csi-cephfs --version "$CHART_VERSION" \
  --namespace ceph-csi-cephfs --create-namespace \
  -f examples/kubernetes/cephfs/values-ceph-csi-cephfs.yaml --wait --timeout 5m
```

## 4. Check the installation

```bash
kubectl get csidriver
kubectl -n ceph-csi-rbd get deploy,ds,pods -o wide
kubectl -n ceph-csi-cephfs get deploy,ds,pods -o wide
kubectl get csinode -o json | jq -r '.items[] | "\(.metadata.name): \([.spec.drivers[]?.name] | join(","))"'
```

Every node that will run stateful pods must list both drivers in its CSINode object. A Running plugin pod is not enough: registration can fail separately.

## 5. StorageClasses and a first volume

```bash
FSID=REPLACE_WITH_FSID
for f in rbd/storageclass.yaml cephfs/storageclass.yaml; do
  sed "s/REPLACE_WITH_FSID/$FSID/" "examples/kubernetes/$f" | kubectl apply -f -
done
kubectl apply -f examples/kubernetes/workloads/namespace.yaml
kubectl apply -f examples/kubernetes/rbd/pvc.yaml -f examples/kubernetes/rbd/pod.yaml
kubectl -n storage-demo wait --for=condition=Ready pod/rbd-pod --timeout=180s
kubectl -n storage-demo exec rbd-pod -- df -h /data
```

A Bound claim proves the controller path. Only a Ready pod proves the node path, so test on each node type and kernel you run.

## Upgrading the release

```bash
helm upgrade ceph-csi-rbd ceph-csi/ceph-csi-rbd --version "$CHART_VERSION" \
  --namespace ceph-csi-rbd -f examples/kubernetes/rbd/values-ceph-csi-rbd.yaml
```

Always pass the values file. `--reuse-values` skips defaults that the new chart introduces. Read [upgrade order and FUSE warning](operations.md#upgrade) first.

If the upgrade fails because a CSIDriver field is immutable, delete only the CSIDriver object and run the upgrade again. Existing mounts are not affected, but no new pod can mount until it is back.

```bash
kubectl get csidriver rbd.csi.ceph.com -o yaml > /tmp/csidriver-rbd.yaml
kubectl delete csidriver rbd.csi.ceph.com
```

## Roll back

`helm rollback` restores the Kubernetes objects. It does not undo changes in Ceph, and ceph-csi does not promise that an older version reads volumes that used features of a newer one. Roll back only when no volume has been created with a new feature since the upgrade.

## Official references

- [RBD chart README](https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/README.md)
- [CephFS chart README](https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-cephfs/README.md)
