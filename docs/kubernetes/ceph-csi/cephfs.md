---
title: "CephFS volumes in Kubernetes"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# CephFS volumes in Kubernetes

A CephFS volume is a subvolume: a directory with a quota that many pods on many nodes mount at once. Use it for `ReadWriteMany`. This page is CRITICAL only because of its [deletion section](#delete).

## Requirements

- A file system with an active MDS **and a standby**: `ceph fs status cephfs`. Without a standby, an MDS failure stops all volumes until the daemon returns.
- An active manager: every create, delete and snapshot goes through its volumes module.
- The subvolume group and user from [external cluster configuration](external-cluster.md#4-prepare-cephfs).

## Identities

One user, `client.csi-cephfs`, does both jobs in the simple setup. Its MDS capability is confined to `/volumes/csi`. If you want nodes to hold a weaker key than the provisioner, split them as described in [security](security.md#two-users-instead-of-one).

## StorageClass

Full file: [`cephfs/storageclass.yaml`](../../../examples/kubernetes/cephfs/storageclass.yaml).

| Parameter | Meaning |
|---|---|
| `clusterID`, `fsName` | Which cluster, which file system |
| `pool` | Data pool for the subvolume; optional |
| `mounter` | `kernel` (recommended) or `fuse` |
| `kernelMountOptions`, `fuseMountOptions` | Options for this class only |
| `backingSnapshot` | `"true"` by default: `ReadOnlyMany` from a snapshot copies nothing |
| `encrypted`, `encryptionKMSID` | fscrypt, kernel 6.6 or later, Alpha |

Without `mounter` the driver picks the kernel client where it can enforce quotas and ceph-fuse otherwise. FUSE mounts live inside the node plugin pod, so **restarting that pod breaks them**. Set `mounter: kernel` and make sure the nodes qualify.

The subvolume group is not a StorageClass parameter; it comes from the ConfigMap key `cephFS.subvolumeGroup`.

## A shared volume

[`cephfs/shared-app.yaml`](../../../examples/kubernetes/cephfs/shared-app.yaml) holds one RWX claim, a web Deployment with three read-only replicas, and a CronJob that publishes new content.

```bash
kubectl apply -f examples/kubernetes/cephfs/shared-app.yaml
kubectl -n storage-demo create job --from=cronjob/shared-publish publish-now
kubectl -n storage-demo wait --for=condition=Complete job/publish-now --timeout=120s
kubectl -n storage-demo rollout status deploy/shared-web
for p in $(kubectl -n storage-demo get pod -l app=shared-web -o name); do
  kubectl -n storage-demo exec "$p" -- cat /usr/share/nginx/html/index.html
done
```

All three pods must print the same line. The job writes a temporary file and renames it: CephFS makes the rename atomic, so readers never see half a file.

RWX gives shared access, not coordination. Two programs writing one file still need locking. CephFS supports POSIX and BSD locks between nodes. Do not run a database whose documentation forbids network file systems on it; use [RBD](rbd.md).

## Look at a volume from Ceph

```bash
FS=cephfs
GROUP=csi
SUBVOL=csi-vol-REPLACE_WITH_UUID
ceph fs subvolume info "$FS" "$SUBVOL" "$GROUP"
ceph fs subvolume getpath "$FS" "$SUBVOL" "$GROUP"
ceph fs subvolume snapshot ls "$FS" "$SUBVOL" "$GROUP"
```

`bytes_quota` is the claim size and `bytes_used` what is stored. The PV holds the names:

```bash
PV=pvc-REPLACE_WITH_PV_UID
kubectl get pv "$PV" -o json | jq '.spec.csi.volumeAttributes | {fsName, subvolumeName, subvolumePath}'
```

Quotas are enforced by the client and are approximate: a fast writer can pass the limit for a few seconds before it gets `Disk quota exceeded`.

## Permissions

The CSIDriver object uses `fsGroupPolicy: File`, so `fsGroup` in the pod makes the volume group-writable. With millions of files the recursive change can delay pod start for many minutes. Always set `fsGroupChangePolicy: OnRootMismatch`. With SELinux enforcing, relabelling has the same cost; the drivers set `seLinuxMount: true`, which lets supported Kubernetes versions label through a mount option instead.

## Expansion

Only the quota changes, so it is immediate and needs no node work:

```bash
kubectl -n storage-demo patch pvc shared-content --type merge \
  -p '{"spec":{"resources":{"requests":{"storage":"20Gi"}}}}'
kubectl -n storage-demo get pvc shared-content
```

## Snapshots

Snapshots are cheap; **restores copy the data** unless the new claim is `ReadOnlyMany`. See [snapshots, clones and expansion](snapshots-clones-expansion.md#cephfs).

## Use an existing directory

[`cephfs/static-pv.yaml`](../../../examples/kubernetes/cephfs/static-pv.yaml) mounts an existing subvolume. `rootPath` is the output of `ceph fs subvolume getpath`. The CSI user needs MDS access to that path; `client.csi-cephfs` as created here only covers `/volumes/csi`.

```bash
ceph fs subvolume create cephfs shared-archive --group_name csi --size 107374182400
ceph fs subvolume getpath cephfs shared-archive csi
```

## Troubleshooting shortcuts

| Symptom | First check |
|---|---|
| PVC Pending, `subvolume group ... does not exist` | `ceph fs subvolumegroup ls cephfs` |
| PVC Pending, `volume not found` | `fsName` spelling, `ceph fs ls` |
| Mount hangs or times out | MDS state `ceph fs status`, then ports 6800-7568 from the node |
| `Permission denied` at mount | MDS capability path, key type, key freshness |
| `Transport endpoint is not connected` | FUSE client died with the plugin pod: restart the application pod |
| `Stale file handle`, I/O errors after a network outage | Client was evicted: [cephfs mount errors](troubleshooting.md#cephfs-mount-errors) |
| Slow `ls`, slow small files | MDS cache and client count: [MDS operations](../../storage/cephfs/README.md) |

## Delete

> **STOP — CONFIRM**
>
> Deleting an RWX claim with reclaim policy `Delete` destroys data that several applications may share.
>
> - [ ] `kubectl -n storage-demo describe pvc shared-content` shows nothing under "Used By".
> - [ ] No claim in another namespace and no static PV points at the same subvolume path.
> - [ ] The reclaim policy of the PV is what you expect; if in doubt, patch it to `Retain`.
> - [ ] A checked backup exists, or the data is worthless.

```bash
kubectl -n storage-demo delete -f examples/kubernetes/cephfs/shared-app.yaml
```

Ceph removes the files in the background, so space returns gradually. If a snapshot exists, the subvolume stays in the state `snapshot-retained` until the last snapshot is gone; this was confirmed in the lab.

## Official references

- [Example CephFS StorageClass](https://github.com/ceph/ceph-csi/blob/v3.18.2/examples/cephfs/storageclass.yaml)
- [FS volumes and subvolumes](https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/)
- [CephFS client capabilities](https://docs.ceph.com/en/umbrella/cephfs/client-auth/)
