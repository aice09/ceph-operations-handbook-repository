---
title: "Install Ceph CSI from manifests"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi raw manifests"
verified: "2026-12-22"
---

# Install Ceph CSI from manifests

Use this when neither the operator nor Helm is an option, or when you want to read exactly what runs. Upstream is phasing this method out. Finish [external cluster configuration](external-cluster.md) first.

## Three traps

1. **The namespace is hard-coded.** Service accounts, role bindings, Services, Deployments and DaemonSets say `namespace: default`. `kubectl -n other apply` fails on the mismatch, so rewrite the files.
2. **Two ConfigMaps are missing from `deploy/rbd/kubernetes`.** The pods mount `ceph-config` (in `deploy/ceph-conf.yaml`) and `ceph-csi-encryption-kms-config` (not shipped there). Without them the pods stay in `ContainerCreating` with a `FailedMount` event.
3. **The supplied `csi-config-map.yaml` is an empty list.** Use your own.

## 1. Fetch the tag and set the namespace

```bash
NS=ceph-csi-rbd
git clone --depth 1 --branch v3.18.2 https://github.com/ceph/ceph-csi.git
mkdir -p csi-rbd
cp ceph-csi/deploy/rbd/kubernetes/{csidriver,csi-provisioner-rbac,csi-nodeplugin-rbac,csi-rbdplugin-provisioner,csi-rbdplugin}.yaml csi-rbd/
cp ceph-csi/deploy/ceph-conf.yaml csi-rbd/
sed -i "s/namespace: default/namespace: $NS/" csi-rbd/*.yaml
grep -rn 'namespace:' csi-rbd | sort | uniq -c | head -40
grep -rhn 'image:' csi-rbd | sort -u
```

For CephFS use `NS=ceph-csi-cephfs`, the directory `deploy/cephfs/kubernetes` and the files `csi-cephfsplugin-provisioner.yaml` and `csi-cephfsplugin.yaml`.

## 2. Apply configuration, then RBAC, then workloads

```bash
NS=ceph-csi-rbd
FSID=REPLACE_WITH_FSID
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
kubectl label namespace "$NS" pod-security.kubernetes.io/enforce=privileged --overwrite
sed "s/REPLACE_WITH_FSID/$FSID/" examples/kubernetes/rbd/csi-config-map.yaml | kubectl apply -f -
kubectl -n "$NS" apply -f csi-rbd/ceph-conf.yaml
kubectl apply -f csi-rbd/csidriver.yaml
kubectl apply -f csi-rbd/csi-provisioner-rbac.yaml -f csi-rbd/csi-nodeplugin-rbac.yaml
kubectl apply -f csi-rbd/csi-rbdplugin-provisioner.yaml -f csi-rbd/csi-rbdplugin.yaml
```

Our file [`rbd/csi-config-map.yaml`](../../../examples/kubernetes/rbd/csi-config-map.yaml) contains both the cluster list and an empty KMS configuration. The CephFS counterpart is [`cephfs/csi-config-map.yaml`](../../../examples/kubernetes/cephfs/csi-config-map.yaml). Keep the empty `keyring` key in `ceph-conf.yaml`; the container's Ceph tools look for the file.

## 3. Check

```bash
NS=ceph-csi-rbd
kubectl -n "$NS" rollout status deploy/csi-rbdplugin-provisioner --timeout=5m
kubectl -n "$NS" rollout status ds/csi-rbdplugin --timeout=5m
kubectl -n "$NS" logs deploy/csi-rbdplugin-provisioner -c csi-provisioner --tail=20
kubectl get csinode -o json | jq -r '.items[] | "\(.metadata.name): \([.spec.drivers[]?.name] | join(","))"'
```

Expected: three provisioner pods with seven containers each, and one node plugin pod per schedulable node with three containers.

## Differences from the chart

| Item | Manifests | Chart |
|---|---|---|
| Workload names | `csi-rbdplugin-provisioner`, `csi-rbdplugin` | `ceph-csi-rbd-provisioner`, `ceph-csi-rbd-nodeplugin` |
| Pod labels | `app=csi-rbdplugin-provisioner`, `app=csi-rbdplugin` | `app=ceph-csi-rbd,component=provisioner` or `nodeplugin` |
| Group snapshots in the sidecar | on | off |
| Tolerations | none: add them | values file |

Other pages use the chart names. Translate with this table.

## Continue

Create StorageClasses and a test pod as in [Helm, step 5](install-helm.md#5-storageclasses-and-a-first-volume). Keep the edited files in Git, without Secrets: you need the same edits at each upgrade.

## Official references

- [RBD deployment guide](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md)
- [CephFS deployment guide](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md)
- [Manifest directory](https://github.com/ceph/ceph-csi/tree/v3.18.2/deploy)
