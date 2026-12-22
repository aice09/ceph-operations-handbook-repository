---
title: "Operate Ceph CSI"
doc_type: guide
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Operate Ceph CSI

Day-two work on a running ceph-csi installation: the daily check, monitoring, node and Ceph maintenance, pointers to
the upgrade and removal procedures, reclaiming space, and the Kubernetes-side backup. Removal is covered in
[removal](removal.md), and the upgrade procedure is in [upgrades](upgrades.md); this page links to them rather than
repeating them. The commands that change state are marked where they appear.

Set the site values once:

```bash
RBD_POOL=REPLACE_WITH_RBD_POOL
FS_NAME=REPLACE_WITH_FS_NAME
```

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
ceph fs status "$FS_NAME"
rbd trash ls -l "$RBD_POOL"
```

A `Released` PV of a `Retain` class is expected, but it keeps its image and space until someone decides what to do
with it. Keep a list of such PVs.

## Monitoring

ceph-csi exposes a liveness metric on its metrics endpoint. The sources give these details:

| Source | What | Alert when |
|---|---|---|
| ceph-csi liveness sidecar | `csi_liveness` gauge (`csi_liveness 1`) | It is 0, or absent for 5 minutes |
| RBD metrics service | Port 8080 by default (chart `containerPort`) | The service does not answer |
| CephFS metrics service | Port 8081 by default (chart `containerPort`) | The service does not answer |
| Ceph | Pool fullness, slow operations, MDS state | See [monitoring](../../monitoring/README.md) |

`csi_liveness 1` shows that the plugin process answers. It does not show that Ceph answers. For critical storage,
add a synthetic check, for example a CronJob that creates a small claim, writes to it, reads it back and deletes it.

To read the metric by hand, forward the provisioner metrics service:

```bash
kubectl -n ceph-csi-rbd port-forward svc/ceph-csi-rbd-provisioner-http-metrics 8080:8080 &
PF_PID=$!
sleep 2
curl -s http://127.0.0.1:8080/metrics | grep '^csi_liveness'
kill "$PF_PID"
```

> **UNVERIFIED** — The sources do not name the sidecar metrics (`csi_sidecar_operations_seconds`) or the kubelet and
> kube-state-metrics series that the draft used. Check the metric names on a live scrape before you write alerts on
> them. For block volumes, use `rbd du` on the image; for filesystem volumes, the kubelet volume stats are the usual
> source.

## Node maintenance

Drain the node so that its volumes are unmounted and detached through the driver:

```bash
NODE=REPLACE_WITH_NODE_NAME
kubectl drain "$NODE" --ignore-daemonsets --timeout=15m
kubectl get volumeattachment | grep "$NODE" || echo "no attachments left"
```

The node plugin pods are DaemonSet pods, so `--ignore-daemonsets` leaves them running. If the drain refuses because of pods with `emptyDir` volumes, decide for each pod whether its data can be
lost. Do not add `--delete-emptydir-data` until you have decided that. Reboot the node only after the attachments are
gone.

After maintenance:

```bash
NODE=REPLACE_WITH_NODE_NAME
kubectl uncordon "$NODE"
kubectl get csinode "$NODE" -o json | jq '[.spec.drivers[]?.name]'
```

The second command must list the ceph-csi drivers again. For a node that died with volumes still attached, see
[stale mounts and node loss](troubleshooting.md#node-loss-and-blocklisting).

## Ceph maintenance

Restart Ceph daemons in small steps, as in the [lifecycle procedures](../../sop/lifecycle/rolling-reboot.md). After
each step, check that no pod reports I/O errors. A cluster that reports `HEALTH_OK` alone does not show that. Check
`ok-to-stop`, redundancy, capacity and connected clients too.

Before a Ceph upgrade, list the features of the connected clients and compare them with what the new release requires:

```bash
ceph features
```

If monitors move to new addresses, update the `ceph-csi-config` ConfigMap before you remove the old monitor addresses.
The file layout is in [architecture](architecture.md).

## Upgrade

Follow [upgrades](upgrades.md). It covers the snapshot CRDs, the controller, the node plugin and the validation steps.
The upstream guide does not recommend direct upgrades to 3.18 from any release other than 3.17.

Two points that are specific to this driver:

- ceph-fuse mounts run inside the node plugin pod. The chart README says that with ceph-fuse you set
  `nodeplugin.updateStrategy` to `OnDelete`. Then update the nodes one by one: drain, delete the node plugin pod,
  uncordon.
- After the controller and the node plugins roll out, confirm the images:

```bash
kubectl -n ceph-csi-rbd rollout status deploy/ceph-csi-rbd-provisioner --timeout=5m
kubectl -n ceph-csi-rbd rollout status ds/ceph-csi-rbd-nodeplugin --timeout=30m
kubectl -n ceph-csi-rbd get pods -o json | jq -r '.items[].spec.containers[].image' | sort | uniq -c
```

> **UNVERIFIED** — The sources do not confirm a PV attribute that records the mounter, so the earlier jq filter on
> `volumeAttributes.mounter` was dropped. A ceph-csi design note shows a `fuse.ceph-fuse` mount type. To find FUSE
> mounts, run `findmnt -t fuse.ceph-fuse` on each node and compare the result with the volumes you expect.

## Reclaiming space

A thin RBD image does not shrink when files are deleted inside it. ceph-csi's reclaim space feature is in the
csi-addons controller and has two operations (`docs/csi-addons/reclaimspace.md`):

| Operation | What it does | Use it when |
|---|---|---|
| NodeReclaimSpace (`ReclaimSpaceJob`, `ReclaimSpaceCronJob`) | Runs `fstrim` on a mounted filesystem volume | Filesystem volumes. The upstream doc calls it the most effective method. |
| ControllerReclaimSpace | Sparsifies the RBD image in Ceph | Rarely. The upstream doc says it frees little, because volumes are usually in use. |

NodeReclaimSpace works on single-node (RWO) filesystem volumes. It does not work on RWX or on block-mode volumes.
The scheduled form is a `ReclaimSpaceCronJob` in the `csiaddons.openshift.io/v1alpha1` group:

```yaml
apiVersion: csiaddons.openshift.io/v1alpha1
kind: ReclaimSpaceCronJob
metadata:
  name: rbd-pvc-weekly
  namespace: APP_NAMESPACE
spec:
  schedule: "@weekly"
  jobSpec:
    target:
      persistentVolumeClaim: rbd-pvc
    backOffLimit: 10
    retryDeadlineSeconds: 900
    timeout: 600
```

```bash
kubectl apply -f rbd-pvc-weekly.yaml
```

Install the csi-addons controller first; see [advanced](advanced.md#csi-addons). The chart does not install it.

> **UNVERIFIED** — The plural resource name and the status fields of `ReclaimSpaceCronJob` are not in the sources read
> for this page. List the resources the controller registers with
> `kubectl api-resources --api-group=csiaddons.openshift.io` before you query them.

`rbd sparsify` can be run by hand on an unmounted, detached image. It changes the image, so treat it as a maintenance
action with its own change record. It is not a substitute for `fstrim`.

## Back up the Kubernetes side

The data lives in Ceph, but the mapping from claims to images lives in Kubernetes. Save that mapping regularly, outside
the cluster:

```bash
BACKUP_DIR=REPLACE_WITH_BACKUP_DIR
DAY=$(date +%F)
kubectl get pv -o json > "$BACKUP_DIR/pv-$DAY.json"
kubectl get pvc -A -o json > "$BACKUP_DIR/pvc-$DAY.json"
kubectl get storageclass,volumesnapshotclass,csidriver -o yaml > "$BACKUP_DIR/classes-$DAY.yaml"
kubectl get volumesnapshot,volumesnapshotcontent -A -o json > "$BACKUP_DIR/snapshots-$DAY.json"
kubectl -n ceph-csi-rbd get cm ceph-csi-config -o yaml > "$BACKUP_DIR/csi-config-$DAY.yaml"
```

Do not put the CSI Secrets into these files. They hold CephX keys. Back them up separately in an encrypted store, as
[security](security.md) describes.

To reconnect a rebuilt Kubernetes cluster to existing images, use the saved objects. The upstream
[disaster-recovery](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/disaster-recovery.md) document
describes the restore: create the StorageClasses with the same names, remove the `claimRef` from the saved PVs, create
the PVs, and then the PVCs. Rehearse this once with a test volume first. Do not run the old and the new cluster against
the same image at the same time.

## Removal

Removing the driver, its StorageClasses, or its volumes is a CRITICAL change with its own gates. Follow
[removal](removal.md) in full, including the confirmation checklist and the order of steps. Do not run any part of
the removal from this page.

## Official references

- [ceph-csi v3.18.2 upgrade guide](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/ceph-csi-upgrade.md)
- [ceph-csi v3.18.2 metrics](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/metrics.md)
- [ceph-csi v3.18.2 reclaim space](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/reclaimspace.md)
- [ceph-csi v3.18.2 disaster recovery](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/csi-addons/disaster-recovery.md)
- [rbd(8)](https://docs.ceph.com/en/umbrella/man/8/rbd/)
