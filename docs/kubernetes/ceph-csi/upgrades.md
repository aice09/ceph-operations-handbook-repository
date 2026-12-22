---
title: "Upgrade ceph-csi (v3.17.x to v3.18.2)"
doc_type: sop
classification: CAUTION
applies_to: "ceph-csi v3.17.1 to v3.18.2; external-snapshotter v8.6.0 (sidecar) with matching CRDs and controller; Kubernetes v1.34-1.36"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Upgrade ceph-csi (v3.17.x to v3.18.2)

> **CAUTION** — the node plugin restarts on every node during an upgrade. If the nodes mount CephFS through FUSE, or the
> driver restart disconnects application mounts, the application sees I/O errors for the restart window. Plan the
> restart per node, and treat a failed rollout as a stop condition.

## 1. Purpose

Move a cluster from ceph-csi v3.17.x to v3.18.2 (RBD, CephFS, and the snapshot CRDs and controller they need) without
losing volumes. The upstream guide says v3.18 is reached directly from v3.17 only; `build.env` names v3.17.1 as the
upgrade starting point.

## 2. Scope

In scope: the chart or manifest objects for RBD and CephFS (provisioner, node plugin, RBAC, CSIDriver), the sidecars,
the snapshot CRDs and controller. Out of scope: Ceph cluster upgrades ([cephadm upgrade](../../sop/upgrades/cephadm-upgrade.md)),
Rook upgrades ([rook-vs-upstream.md](rook-vs-upstream.md)), and the CephX key migration ([security.md](security.md#7-cephx-key-migration-aes-to-aes256k)).

## 3. Applicable versions

| From | To | Path |
|---|---|---|
| v3.17.0 or v3.17.1 | v3.18.2 | Supported (this page) |
| v3.16.x | v3.18.2 | Not recommended; upgrade to v3.17.1 first |
| older than v3.16 | v3.18.2 | Follow the per-release upgrade links in the upstream guide, one minor at a time |

Ceph side: any maintained series named in [compatibility.md](compatibility.md).

## 4. Deployment method

Two valid methods. Use the one that deployed the driver.

- **Helm** (chart from the tag): `helm upgrade` with the same values file, after checking out the new tag.
- **Raw manifests** (`deploy/*/kubernetes`): `kubectl apply` in the order in section 9.

Do not mix them. A Helm-managed object applied by hand is overwritten at the next `helm upgrade`.

## 5. Prerequisites

- Current release recorded: `helm list --all-namespaces` or the image tags in the pods (`kubectl get pods -A -o wide`).
- A checkout of `https://github.com/ceph/ceph-csi` at tag `v3.18.2`.
- The snapshot CRDs and controller are at the version chosen in [snapshots-and-clones.md](snapshots-and-clones.md#snapshot-controller-and-crds).
  The upstream guide asks for sidecar, controller and CRDs at the same version.
- A list of applications on RBD volumes and CephFS mounts, and of the nodes they run on.
- Values files for the release, kept out of git, with the current `clusterID` and monitors.

## 6. Required privileges

Cluster-admin for the upgrade. No Ceph privileges are needed for the driver upgrade itself. A Ceph admin is needed only
if you also change CephX caps (not part of this page).

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| CSI node pods restart and application mounts disconnect (FUSE, or the restart issue in the upstream pre-upgrade note) | Medium | I/O errors in applications | Set `OnDelete` for the node plugin and drain each node's applications first |
| Chart values not carried over | Medium | Wrong `clusterID`, monitors or StorageClass parameters | Diff the old and new values; never use `--reuse-values` |
| `CSIDriver` object cannot be updated in place | Low to medium | `helm upgrade` fails | Known issue in the chart README; see step 9.6 |
| Snapshot controller older than the sidecar | Medium | Snapshots fail | Upgrade the CRDs and controller first |
| Sidecar arguments removed in the new version | Low | Sidecar crash loop | Compare args with the new manifest; the upstream guide warns about this |

## 8. Pre-operation health checks

```bash
ceph -s
ceph health detail
kubectl get pods -A -l app=csi-rbdplugin -o wide
kubectl get pods -A -o wide | grep -E "csi-(rbd|cephfs)plugin"
kubectl get pvc -A | grep -E "rbd|cephfs" | head -50
```

Stop if any CSI pod is not `Running` before you start, if `ceph health detail` shows an active `PG` or `MDS` problem,
or if the snapshot CRDs are missing.

## 9. Procedure

### Step 1 — Snapshot CRDs and controller

```bash
kubectl get crds | grep snapshot
kubectl -n kube-system get deploy | grep snapshot-controller
```

If the controller is older than the chosen tag, upgrade it first (commands in snapshots-and-clones.md). Keep the CRDs,
controller and sidecar on one tag.

### Step 2 — Check out the new tag

```bash
git clone https://github.com/ceph/ceph-csi.git
cd ceph-csi
git checkout v3.18.2
```

### Step 3 — Set the restart strategy (only if affected)

Use `OnDelete` for the node plugin if your nodes mount CephFS through FUSE (kernel below 4.17 falls back to FUSE), or if
the restart disconnects application mounts. Set it in the values file (`nodeplugin.updateStrategy: OnDelete`, chart
key) or in the raw DaemonSet (`updateStrategy.type: OnDelete`). The upstream guide shows the raw form.

### Step 4 — Upgrade the provisioner

Helm:

```bash
helm upgrade --namespace ceph-csi-rbd ceph-csi-rbd ./charts/ceph-csi-rbd -f rbd-values.yaml
kubectl -n ceph-csi-rbd get deploy
```

Raw manifests: apply `deploy/rbd/kubernetes/csi-provisioner-rbac.yaml`, then `csi-rbdplugin-provisioner.yaml`.
Wait until `READY` equals `UP-TO-DATE` (the upstream guide's check).

### Step 5 — Upgrade the node plugin

Helm: the same `helm upgrade` in step 4 also updates the node plugin DaemonSet.

Raw manifests: apply `deploy/rbd/kubernetes/csi-nodeplugin-rbac.yaml`, then `csi-rbdplugin.yaml`.

With `OnDelete`, the new pods appear only after each node's plugin pod is deleted. For each node:

1. Drain or stop the applications on the node that use CSI volumes.
2. Delete the node's `csi-rbdplugin-…` pod (not the provisioner pod).
3. Wait until the new pod is `Running`, then move on.

### Step 6 — The CSIDriver object

The chart README records a known issue: after v3.7.0 the `CSIDriver` object cannot be updated, and `helm upgrade`
fails with that error. The documented workaround deletes the object and reruns the upgrade. Deleting `CSIDriver`
affects every volume the driver serves, so do this only in a window with no live volumes, and check the README for
your release first.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `helm upgrade` has failed with the `CSIDriver` error, and no other error
> - [ ] No application pod is using a CSI volume from this driver, or the outage is accepted
> - [ ] The values file and the CSIDriver manifest are backed up

```bash
kubectl delete csidriver rbd.csi.ceph.com
helm upgrade --namespace ceph-csi-rbd ceph-csi-rbd ./charts/ceph-csi-rbd -f rbd-values.yaml
```

### Step 7 — CephFS

Repeat steps 4 and 5 for CephFS (`deploy/cephfs/kubernetes/...`, or `helm upgrade` on `charts/ceph-csi-cephfs`).

### Step 8 — Check sidecar arguments

Compare the args in your running pods with the new manifests or the rendered chart. Remove or rename arguments the
new sidecar does not accept. The upstream guide says arguments can change with the sidecar version.

## 10. Expected output

Illustrative output after the provisioner rollout:

```text
NAME                       READY   UP-TO-DATE   AVAILABLE   AGE
csi-rbdplugin-provisioner  3/3     3            3           139m
```

Illustrative output for the node plugin with `OnDelete` after one node is done:

```text
csi-rbdplugin-fptqr   3/3   Running   0   42s    (new)
csi-rbdplugin-xk9d2   3/3   Running   0   3d     (not yet upgraded)
```

## 11. Validation

- Every `csi-rbdplugin` and `csi-cephfsplugin` pod runs the v3.18.2 image (the label `app: csi-rbdplugin` is from the raw manifests; a chart install uses the chart labels): `kubectl get pods -A -o jsonpath=...` or
  `kubectl get pods -A -l app=csi-rbdplugin -o wide` plus the image field.
- A new PVC binds and mounts with the new driver.
- An existing PVC still mounts in an application pod on an upgraded node.
- `kubectl get csidriver` shows the expected settings.

## 12. Rollback

For Helm, `helm rollback` to the previous revision re-applies the older chart's objects. Only do that if the old chart
is still in your repository. For raw manifests, apply the old tag's files in the reverse order. Ceph is not changed by
this procedure, so volumes are not lost. Do not roll back past a CSIDriver change without reading the chart README for
the release you are returning to.

## 13. Escalation

Escalate to the storage owner if:

- A node plugin does not reach `Running` after the restart.
- Application I/O errors continue after the node is drained and the pod restarted.
- Snapshot creation fails after the controller and CRDs are upgraded.

## 14. Post-operation checks

- Record the old and new chart tags and image tags.
- Remove the checkout's values files that hold credentials, or move them to the secret store.
- Run one snapshot and one clone in a test namespace.
- Watch `kubectl get events -A` for `FailedMount` or `ProvisioningFailed` for one hour.

## 15. Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/ceph-csi-upgrade.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/README.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/build.env>
- <https://github.com/kubernetes-csi/external-snapshotter/tree/v8.7.1>
- <https://kubernetes-csi.github.io/docs/sidecar-containers.html>
