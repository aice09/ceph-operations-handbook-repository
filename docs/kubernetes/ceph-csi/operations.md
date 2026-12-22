---
title: "Operate Ceph CSI"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Operate Ceph CSI

Day-two work: health checks, monitoring, upgrades, node maintenance, reclaiming space, and removal. The [removal section](#remove-a-driver) makes the page CRITICAL.

## Daily check

```bash
kubectl get csidriver
kubectl -n ceph-csi-rbd get deploy,ds
kubectl -n ceph-csi-cephfs get deploy,ds
kubectl get pvc -A --no-headers | awk '$3!="Bound"'
kubectl get pv --no-headers | awk '$5!="Bound"'
kubectl get volumeattachment | awk 'NR==1 || $5!="true"'
```

```bash
ceph health detail
ceph df
ceph fs status
rbd trash ls -l kubernetes
```

A `Released` PV of a `Retain` class is expected but uses space until someone decides. Keep a list.

## Monitoring

| Source | Metric or state | Alert when |
|---|---|---|
| ceph-csi `liveness-prometheus` | `csi_liveness` | 0, or absent for 5 minutes |
| Sidecars (metrics ports) | `csi_sidecar_operations_seconds` | Error codes rise, long latency |
| kubelet | `kubelet_volume_stats_available_bytes`, `kubelet_volume_stats_inodes_free` | Below 15 percent |
| kubelet | `storage_operation_duration_seconds_count{status!="success"}` | Rising |
| kube-state-metrics | `kube_persistentvolumeclaim_status_phase{phase="Pending"}` | Pending for 10 minutes |
| Ceph | Pool fullness, slow operations, MDS state | See [monitoring](../../monitoring/README.md) |

The CSI services listen on 8080; behind it are container ports 8680 for RBD and 8681 for CephFS. `csi_liveness 1` says that the plugin process answers. It does not say that Ceph does. Add a synthetic check if storage is critical: a CronJob that creates a small claim, writes, reads and deletes it.

```bash
kubectl -n ceph-csi-rbd port-forward svc/ceph-csi-rbd-provisioner-http-metrics 8080:8080 &
sleep 2; curl -s http://127.0.0.1:8080/metrics | grep '^csi_liveness'; kill %1
```

PVC usage from kubelet covers mounted volumes only. Raw block volumes report no usage at all; use `rbd du` for them.

## Node maintenance

Drain, so that volumes are unmounted and detached cleanly.

```bash
NODE=REPLACE_WITH_NODE_NAME
kubectl drain "$NODE" --ignore-daemonsets --delete-emptydir-data --timeout=15m
kubectl get volumeattachment | grep "$NODE" || echo "no attachments left"
```

`--delete-emptydir-data` deletes the contents of `emptyDir` volumes on that node; make sure no pod keeps anything of value there. The CSI plugin pods stay, because they belong to a DaemonSet, and that is wanted: they do the unmounting. Reboot only after the attachments are gone; a node that goes down with mapped images may hang at shutdown when the network stops before the unmount.

Afterwards:

```bash
NODE=REPLACE_WITH_NODE_NAME
kubectl uncordon "$NODE"
kubectl get csinode "$NODE" -o json | jq '[.spec.drivers[]?.name]'
```

For a node that died, see [stale VolumeAttachments](troubleshooting.md#stale-volumeattachments).

## Ceph maintenance

Kernel clients survive restarts of monitors, OSDs and MDSs; I/O pauses. Restart in small steps as in the [maintenance procedures](../../sop/maintenance/README.md). Check between steps that no pod reports I/O errors, not only that the cluster says HEALTH_OK.

If monitors move to new addresses, update the CSI ConfigMap [before you remove the old ones](external-cluster.md#when-monitors-change).

## Upgrade

Order for a change in both systems: change one, observe, then the other. Before a Ceph upgrade check that the node kernels accept the new release's required client features (`ceph features` lists connected clients).

### ceph-csi

1. Go up one minor release at a time: 3.17 to 3.18. Read the [upgrade guide](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/ceph-csi-upgrade.md) of the target.
2. Check [compatibility](compatibility.md), above all the Kubernetes version and CPU level.
3. Find FUSE mounts. ceph-fuse and rbd-nbd run inside the node plugin pod.

```bash
kubectl get pv -o json | jq -r '.items[] | select(.spec.csi.volumeAttributes.mounter // "" | test("fuse|nbd")) | .metadata.name'
```

An empty result is not proof: without `mounter: kernel` the driver may have chosen FUSE. On a node, `findmnt -t fuse.ceph-fuse,fuse.ceph` shows it.

4. If there are any, set `nodeplugin.updateStrategy: OnDelete`, drain a node, delete its plugin pod, uncordon, next node.
5. Upgrade RBAC and the controller first, then the node plugin. Helm does this in one step; that is fine with kernel mounts only.
6. Test after the first node: new claim, pod start, pod move, snapshot, delete.

```bash
kubectl -n ceph-csi-rbd rollout status deploy/ceph-csi-rbd-provisioner --timeout=5m
kubectl -n ceph-csi-rbd rollout status ds/ceph-csi-rbd-nodeplugin --timeout=30m
kubectl -n ceph-csi-rbd get pods -o json | jq -r '.items[].spec.containers[].image' | sort | uniq -c
```

While the controller restarts, creating and attaching wait and are retried. Running pods with kernel mounts notice nothing.

### Snapshot CRDs and controller

Upgrade them separately and before the sidecar needs a newer API: CRDs first with `kubectl replace -f`, then the controller. Never delete the CRDs.

## Reclaiming space

A thin image does not shrink by itself when files are deleted.

| Method | Use |
|---|---|
| `mountOptions: [discard]` | Continuous; small write cost |
| `fstrim` on a schedule | Through csi-addons `ReclaimSpaceCronJob`, or a privileged job on the node |
| `rbd sparsify` | Only zeroed blocks, only useful for detached images |

With the [csi-addons controller](advanced.md#csi-addons) installed:

```yaml
apiVersion: csiaddons.openshift.io/v1alpha1
kind: ReclaimSpaceCronJob
metadata:
  name: rbd-pvc-weekly
  namespace: storage-demo
spec:
  schedule: "@weekly"
  jobSpec:
    target:
      persistentVolumeClaim: rbd-pvc
    backOffLimit: 10
    retryDeadlineSeconds: 900
    timeout: 600
```

This resource is not schema-validated here, because the CRD is not among the checked sources; it follows ceph-csi's own example.

## Back up the Kubernetes side

The data is in Ceph, but the map from claims to images is in Kubernetes. Save it regularly, outside the cluster:

```bash
DAY=$(date +%F)
kubectl get pv -o json > "pv-$DAY.json"
kubectl get pvc -A -o json > "pvc-$DAY.json"
kubectl get storageclass,volumesnapshotclass,csidriver -o yaml > "classes-$DAY.yaml"
kubectl get volumesnapshot,volumesnapshotcontent -A -o json > "snapshots-$DAY.json"
kubectl -n ceph-csi-rbd get cm ceph-csi-config -o yaml > "csi-config-$DAY.yaml"
```

With the saved PVs you can reconnect a rebuilt Kubernetes cluster to its images: install the driver with the same name and `clusterID`, create the Secrets with the same names and namespaces, set every PV to `Retain`, remove `claimRef.uid` and `claimRef.resourceVersion`, create the PVs, then the PVCs with `volumeName`. Rehearse this once with a test volume. Make sure that the old cluster is really gone: two clusters mounting one image destroy it.

## Remove a driver

> **STOP — CONFIRM**
>
> Without the driver no pod with such a volume can start, and volumes cannot even be unmounted cleanly.
>
> - [ ] `kubectl get pv -o json | jq '[.items[] | select(.spec.csi.driver=="rbd.csi.ceph.com")] | length'` prints 0, or every remaining volume is meant to be abandoned and is set to `Retain`.
> - [ ] `kubectl get volumeattachment | grep rbd.csi.ceph.com` prints nothing.
> - [ ] No VolumeSnapshotContent uses the driver.
> - [ ] The Kubernetes-side backup above exists.
> - [ ] Rook or another operator does not manage this driver.

```bash
helm uninstall ceph-csi-rbd --namespace ceph-csi-rbd
kubectl get csidriver,clusterrole,clusterrolebinding | grep -i csi
kubectl delete storageclass csi-rbd-sc csi-rbd-retain
```

Keep the namespace and its Secret while any PV still refers to them. Remove the CephX user last, and only after [no session uses it](security.md#rotate-the-cephx-key). Pool and images are not touched by any of this. Deleting them is a separate decision, covered in [pool management](../../storage/pools/README.md).

## Official references

- [Upgrade guide](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/ceph-csi-upgrade.md)
- [Metrics](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/metrics.md)
- [Reclaim space](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/reclaimspace.md)
