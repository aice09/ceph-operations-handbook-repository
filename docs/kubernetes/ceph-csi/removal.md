---
title: "Remove the ceph-csi driver and its volumes"
doc_type: sop
classification: CRITICAL
applies_to: "ceph-csi v3.18.2 (charts/ceph-csi-rbd, charts/ceph-csi-cephfs and raw manifests); Kubernetes v1.34-1.36; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Remove the ceph-csi driver and its volumes

> **STOP — CONFIRM** — removing the driver or its volumes can delete data that applications still use. Deleting a PVC
> with reclaim policy `Delete` deletes the RBD image or CephFS subvolume. Deleting a `CSIDriver` or the node plugin
> breaks every mounted volume on the cluster. Do not run any destructive command until every box in section 7 is
> checked and the data owner has approved the work in writing.

## 1. Purpose

Remove the ceph-csi driver from a Kubernetes cluster in a controlled order, and remove the Ceph-side objects it created
only when they are proven to be unused and no longer needed.

## 2. Scope

- Helm releases `ceph-csi-rbd` and `ceph-csi-cephfs`, or the raw manifests of v3.18.2.
- StorageClasses, VolumeSnapshotClasses, the `CSIDriver` objects and the CSI Secrets.
- PVCs and PVs provisioned by the driver, and the Ceph images or subvolumes behind them.
- Ceph users `csi-rbd` and `csi-cephfs` created in [ceph-preparation.md](ceph-preparation.md).

Out of scope: the external-snapshotter CRDs and controller (shared with other drivers), and Rook-managed drivers (see
[rook-vs-upstream.md](rook-vs-upstream.md)).

## 3. Applicable versions

ceph-csi v3.18.2. The commands assume the Helm release names used in [install-rbd.md](install-rbd.md) and
[install-cephfs.md](install-cephfs.md).

## 4. Deployment method

Helm when the driver was installed from `charts/ceph-csi-rbd` or `charts/ceph-csi-cephfs`. Raw manifests otherwise.
Confirm the method with `helm list -A` before any step.

## 5. Prerequisites

- A list of applications that use ceph-csi volumes, with owners.
- `kubectl` access to the cluster and a Ceph admin host with a key for the `csi-rbd` and `csi-cephfs` users (read-only
  use is enough for the audit in section 8).
- A backup of each PVC's data, or written approval to delete it.

## 6. Required privileges

Cluster-admin for the Kubernetes objects. For the Ceph side, the audit needs read access. The delete step needs a
Ceph key with the rights to remove images or subvolumes. Use a separate, short-lived key for that step and do not use
`client.admin` for CSI.

## 7. Risk assessment

```mermaid
flowchart TD
  A[Inventory volumes] --> B{Reclaim policy}
  B -- Delete --> C[PVC delete removes Ceph data]
  B -- Retain --> D[PVC delete keeps Ceph data]
  C --> E[Irreversible unless backed up]
  D --> F[Orphan images remain]
```

| Action | Data loss | Reversible |
|---|---|---|
| Delete a PVC with `Delete` reclaim | Yes, the RBD image or subvolume | No |
| Delete a `CSIDriver` or node plugin with volumes mounted | No direct loss, but mounts fail and pods stop | Yes, by reinstalling |
| Delete a Retain PV | No, the Ceph data stays | Yes, by re-creating the PV |
| `rbd rm` or `ceph fs subvolume rm` on Ceph | Yes | No |

Before you start, record in your change ticket:

- [ ] The list of PVCs, their namespaces and their reclaim policies.
- [ ] A backup or snapshot of every PVC whose data must survive.
- [ ] The application owners' approval for each namespace.
- [ ] A maintenance window and a rollback plan (section 12).
- [ ] Confirmation that no other driver uses the same `csi-rbd` or `csi-cephfs` Ceph user.

## 8. Pre-operation health checks

Find every PVC and its reclaim policy. Run this on a workstation with `kubectl`:

```bash
kubectl get pv -o custom-columns=NAME:.metadata.name,DRIVER:.spec.csi.driver,RECLAIM:.spec.persistentVolumeReclaimPolicy,CLAIM:.spec.claimRef.name,NAMESPACE:.spec.claimRef.namespace
```

Find the pods that mount those volumes:

```bash
kubectl get pods -A -o wide
```

Check that the Ceph side is healthy before you remove anything:

```bash
ceph -s
ceph health detail
```

## 9. Procedure

Work in this order. Stop at the first failed check.

1. Scale down or delete the application pods that use the volumes. Each owner confirms.
2. Delete the workloads that own PVCs (StatefulSets, Deployments) after their owners approve.
3. Delete the snapshots (`VolumeSnapshot`) that the driver created, after their owners approve.
4. Delete the PVCs. For `Delete` reclaim, Ceph removes the image or subvolume when the PV is deleted.
5. Delete the StorageClasses and VolumeSnapshotClasses that point at the driver.
6. Uninstall the Helm release:

```bash
helm uninstall ceph-csi-rbd -n ceph-csi-rbd
```

7. Delete the `CSIDriver` object only after no PV from the driver remains:

```bash
kubectl delete csidriver rbd.csi.ceph.com
```

8. Remove the CSI Secrets (`csi-rbd-secret`, and the CephFS secret) and the namespace once empty.
9. Remove the Ceph users only when no other system uses them. Ask the Ceph administrator to confirm that no other
   client uses `client.csi-rbd` or `client.csi-cephfs`. Do not print the keys while checking.

> **STOP — CONFIRM** before any Ceph-side deletion in step 10: every image or subvolume listed must be checked against
> the PV inventory from section 8, and the data owner must confirm it is safe to delete. `rbd rm` and
> `ceph fs subvolume rm` cannot be undone.
>
> - [ ] The image or subvolume name matches no PV in the cluster.
> - [ ] `rbd status` shows no watchers, and the owner has approved the deletion.
> - [ ] A backup of the image or subvolume exists, or the owner accepts the loss in writing.

10. Remove orphaned Ceph objects, only for images confirmed in the checklist above:

```bash
rbd status csi/csi-vol-REPLACE_WITH_IMAGE_NAME -m REPLACE_WITH_MON_HOST --id csi-rbd --keyfile REPLACE_WITH_KEYFILE_PATH
rbd rm csi/csi-vol-REPLACE_WITH_IMAGE_NAME -m REPLACE_WITH_MON_HOST --id csi-rbd --keyfile REPLACE_WITH_KEYFILE_PATH
```

## 10. Expected output

Illustrative output of the PV inventory after removal:

```text
No resources found
```

## 11. Validation

- `kubectl get pv` shows no PV with driver `rbd.csi.ceph.com` or `cephfs.csi.ceph.com`, or only the Retain PVs the owners accepted.
- `kubectl get csidriver` no longer lists the removed driver.
- `ceph -s` shows the cluster healthy, with no new warnings after the deletions.
- The applications that remain run without mount errors.

## 12. Rollback

- Helm: reinstall the same chart version and values file (see [install-rbd.md](install-rbd.md)). Existing Ceph images
  are not touched by reinstalling the driver.
- Deleted PVCs with `Delete` reclaim cannot be restored from the driver. Restore from the backup taken in section 7.
- Deleted `CSIDriver`: re-apply it from the chart or the raw manifest of the same version.

## 13. Escalation

Escalate to the storage owner and the application owners before step 4 if any PV uses `Delete` reclaim and holds data
without a backup. Escalate to the Ceph administrator if `ceph -s` shows a degraded cluster or the `csi-rbd` user
behaves unexpectedly.

## 14. Post-operation checks

- Remove the Ceph user keys and Secrets from the change record and from any local key files (`rm -f` the key files
  created in [ceph-preparation.md](ceph-preparation.md)).
- Record the list of removed images or subvolumes in the change ticket.

## 15. Official references

- <https://github.com/ceph/ceph-csi/tree/v3.18.2/charts>
- <https://kubernetes.io/docs/concepts/storage/persistent-volumes/#reclaiming>
- <https://docs.ceph.com/en/umbrella/rbd/rbd/>
