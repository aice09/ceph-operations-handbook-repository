---
title: "ceph-csi troubleshooting"
doc_type: runbook
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Kubernetes v1.34-1.36; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi troubleshooting

## Impact and data-loss risk

Most CSI failures stop new volumes, or stop a pod from starting or from seeing its data. The data is not lost by these
failures, but two actions can lose data or corrupt a volume:

- Force-deleting a pod on a node that is still running (two writers on one RBD image, or a stale mount).
- Blocklisting a node's address in Ceph while the node is alive, or removing the omap metadata for a volume that still
  exists.

The steps below check the cheap things first. The two dangerous actions have STOP blocks. `HEALTH_OK` on Ceph does not
mean the CSI path is healthy; check the sidecars and the node logs too.

## Decision tree

```mermaid
flowchart TD
  A[Symptom] --> B{PVC status}
  B -- Pending --> C[Provisioner logs: csi-provisioner and csi-rbdplugin]
  B -- Bound --> D{Pod status}
  D -- ContainerCreating --> E{Events say attach or mount}
  E -- attach --> F[csi-attacher logs]
  E -- mount or map --> G[Node plugin logs on that node]
  D -- Terminating for long --> H[Node lost? check node Ready]
  H -- yes --> I[Node loss runbook section]
  H -- no --> G
  G --> J{rbd map or mount stuck}
  J -- yes --> K[Stale operations and dmesg]
  J -- no --> L[Monitors reachable and secret right?]
  C --> M{Error mentions CephX or pool or clusterID}
  M -- yes --> N[Check ceph-csi-config and Secret]
  M -- no --> O[Check Ceph health and slow ops]
```

## Diagnosis

### Collect the basics

```bash
kubectl get pvc -A | grep -v Bound
kubectl -n APP_NAMESPACE describe pvc PVC_NAME
kubectl -n APP_NAMESPACE get events --sort-by=.lastTimestamp | tail -30
kubectl -n ceph-csi-rbd get pods -o wide
```

### Provisioner logs (create, delete, expand, snapshot)

The provisioner deployment has one container per sidecar. Read the container you need:

```bash
kubectl -n ceph-csi-rbd logs deploy/ceph-csi-rbd-provisioner -c csi-provisioner
kubectl -n ceph-csi-rbd logs deploy/ceph-csi-rbd-provisioner -c csi-rbdplugin
kubectl -n ceph-csi-rbd logs deploy/ceph-csi-rbd-provisioner -c csi-resizer
kubectl -n ceph-csi-rbd logs deploy/ceph-csi-rbd-provisioner -c csi-snapshotter
kubectl -n ceph-csi-rbd logs deploy/ceph-csi-rbd-provisioner -c csi-attacher
```

The Helm names above assume the default `provisioner` and `nodeplugin` names in the chart, which the release name and chart name
form (`ceph-csi-rbd-provisioner`, `ceph-csi-rbd-nodeplugin`). The raw manifests (`deploy/rbd/kubernetes`) use
`csi-rbdplugin-provisioner` and `csi-rbdplugin`. Run `kubectl -n ceph-csi-rbd get deploy,ds` to confirm your names.
The sidecar roles and versions are in [architecture.md](architecture.md). The Rook troubleshooting page uses the same
container names for the Rook-managed driver. For CephFS, use `csi-cephfsplugin` in place of `csi-rbdplugin`.

### Node plugin logs (map, stage, publish)

```bash
kubectl -n ceph-csi-rbd get pods -o wide | grep ceph-csi-rbd-nodeplugin
kubectl -n ceph-csi-rbd logs POD_ON_THAT_NODE -c csi-rbdplugin
kubectl -n ceph-csi-rbd logs POD_ON_THAT_NODE -c driver-registrar
```

Find the node plugin pod on the node where the application pod is scheduled (`kubectl get pod -o wide` and match the
node name). The driver container is `csi-rbdplugin` (`csi-cephfsplugin` for CephFS).

### Ceph side

```bash
ceph -s
ceph health detail
ceph osd blocklist ls
```

Look for slow ops, a full pool, a down MDS, or blocklisted clients. `ceph osd blocklist ls` shows addresses that Ceph
refuses to serve; a node's address there blocks its CSI mounts.

### RBD on the node

Inside the node plugin container, list the stuck operations, then check the kernel log on the host:

```bash
kubectl -n ceph-csi-rbd exec -it POD_ON_THAT_NODE -c csi-rbdplugin -- sh
ps -ef | grep -E "rbd map|rbd unmap|mkfs|mount|umount"
dmesg | tail -50
```

Run `dmesg` on the host (the container does not have the same kernel log in every case). The upstream troubleshooting
page notes that stuck commands are usually visible there.

To reproduce a failing map with the driver's exact credentials, use the key file (never the key on the command line):

```bash
rbd ls -m MON_ADDRESS --id csi-rbd --keyfile /path/to/csi-rbd.key -p csi
```

`--keyfile` is documented in the rbd man page (`--keyfile filename`). Do not paste keys into tickets.

### Network to the monitors

From a worker node, confirm the monitor ports are reachable (`nc -vz MON_ADDRESS 6789`). The node plugin uses `hostNetwork`,
so test from the host, not from an application pod.

## Remediation

### PVC stays Pending

1. Read the provisioner container logs for the PVC's name.
2. If the error names a pool, check `ceph osd pool ls` and the StorageClass `pool`.
3. If it names a filesystem or subvolume group, check `ceph fs ls` and `ceph fs subvolumegroup ls FS`.
4. If it names CephX or a secret, check the Secret name and namespace in the StorageClass, and the key in the Secret.
   The Secret must not contain `client.` in `userID`.
5. If it names `clusterID` or a config map, compare the `clusterID` in `ceph-csi-config` with the StorageClass.

### Pod stuck in ContainerCreating after a successful bind

The events usually name the phase.

- **Attach:** the `csi-attacher` container in the provisioner pod. Check that the CSIDriver has `attachRequired: true`
  and that the attacher's RBAC is current (upgrades.md).
- **Mount or map:** the node plugin on the pod's node. The `rbd map` error text is in its log. Typical causes: the
  `rbd` module is not loaded, the image is locked by another client, the key lacks the `osd` cap, or the monitor list
  does not contain a reachable monitor.

### rbd map errors

Check the host kernel and modules first (`lsmod | grep rbd`; load with the distribution's tool if absent). If the
error names a feature the kernel does not support, the StorageClass `imageFeatures` may enable one the kernel cannot
map. `tryOtherMounters: "true"` lets the driver try `rbd-nbd` as the fallback (the StorageClass table describes it).
With `aes256k` keys, the host needs the kernel and client-library floors in [compatibility.md](compatibility.md#kernel-clients-and-aes256k).

### CephFS mount problems

- A kernel mount that fails on a kernel below 4.17 is expected: the driver falls back to FUSE (upstream pre-upgrade note).
- Check the kernel mount options in the StorageClass (`kernelMountOptions`) and the `ceph-csi-config` entry.
- Check that the subvolume group exists; the PVC stays `Pending` without it (CephFS deploy doc).

### Stale mounts after plugin restart

Stale CephFS or RBD operations after a plugin pod restart are reported in the upstream troubleshooting page.

1. Confirm the node is healthy (`kubectl get node`) and Ceph is healthy (`ceph -s`).
2. Look for stuck `mount`, `rbd map` or `umount` processes in the plugin pod (commands above) and in `dmesg`.
3. Restart the node plugin pod on that node (`kubectl -n ceph-csi-rbd delete pod POD_ON_THAT_NODE`). The DaemonSet recreates it.
   This is not a force delete; it lets the plugin shut down cleanly.
4. If the application pod still hangs, drain the node's application pods one at a time, then re-test.
5. Do not reboot the node to clear a stale mount unless the node has no other workloads and the owner agrees.

### Stale metadata after Retain

If a PVC with `reclaimPolicy: Retain` is deleted, the image or subvolume and the omap entry remain. The upstream cleanup
page documents the omap lookup (`rados listomapkeys csi.volumes.default -p POOL`), the image or subvolume removal, and
the omap cleanup. Those steps delete data.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The PV is deleted or released, and no pod uses the image or subvolume (`rbd status POOL/IMAGE` shows no watchers)
> - [ ] A snapshot or copy of the data exists if it is still needed
> - [ ] The name matches the PV name you are cleaning up, not a similar one
> - [ ] `rados listomapkeys` output has been checked by hand

Use [removal.md](removal.md) for the full order of operations. The upstream commands are `rados getomapval`,
`rbd remove` and `ceph fs subvolume rm`; each one deletes data.

Before you remove anything, check whether the image still has a watcher and how much it holds:

```bash
POOL=kubernetes
IMAGE=csi-vol-REPLACE_WITH_UUID
rbd status "$POOL/$IMAGE"
rbd du "$POOL/$IMAGE"
```

Lab output (19.2.3), an unmapped image:

```text
$ rbd status kubernetes/csi-vol-29226545-1991-4b86-b6cd-1a21b53fef10
Watchers: none
$ rbd du kubernetes/csi-vol-29226545-1991-4b86-b6cd-1a21b53fef10
NAME                                          PROVISIONED  USED
csi-vol-29226545-1991-4b86-b6cd-1a21b53fef10      100 MiB   0 B
```

A watcher is the node that has the image mapped; its address is the node's IP address. Move a confirmed orphan to the trash
with an expiry date instead of removing it at once. This is reversible until the date passes:

```bash
POOL=kubernetes
IMAGE=csi-vol-REPLACE_WITH_UUID
rbd trash mv "$POOL/$IMAGE" --expires-at "$(date -d '+14 days' +%F)"
rbd trash ls -l "$POOL"
```

Lab output (19.2.3):

```text
ID            NAME                                          SOURCE  DELETED_AT                STATUS                                    PARENT
1112a7d342a5  csi-vol-29226545-1991-4b86-b6cd-1a21b53fef10  USER    Tue Dec 22 18:07:45 2026  protected until Mon Jan  4 23:59:59 2027
```

Trashed images still use space. If someone misses the volume, `rbd trash restore "$POOL/ID"` brings it back under the same
name, so the old PV definition works again. After the date, `rbd trash rm "$POOL/ID"` removes it for good.

### Node loss and blocklisting

When a node is down, pods on it stay `Terminating`, and the replacement pod cannot attach an RWO volume until the old
client is fenced. Options, in order:

1. Wait for the node to be marked `NotReady` and for the Kubernetes timeout. Start with this.
2. Force-delete the stuck pod only after the node is confirmed off:

   ```bash
   kubectl -n APP_NAMESPACE delete pod POD_NAME --grace-period 0 --force
   ```

3. Blocklist the node's address in Ceph. This makes Ceph refuse I/O from that address, including from the node if it
   is still alive. The address form is in the monitor command table: `ceph osd blocklist add ADDRESS[:port] [TIME]`.
4. Remove the blocklist entry only when the node is confirmed dead or rebuilt and must rejoin the cluster:
   `ceph osd blocklist rm ADDRESS`.

csi-addons provides a NetworkFence resource for the same purpose (the ceph-csi csi-addons docs). Use it if you have
csi-addons installed; the sources here do not cover its setup in full.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The node is powered off, unreachable, or confirmed to be out of the cluster (not only `NotReady` in the dashboard)
> - [ ] No other pod that can still write to the volume is running on the node
> - [ ] The storage owner has agreed to fence the client, and the time limit is recorded
> - [ ] The reason for fencing and the expected rejoin path are in the incident record

## Validation

- The PVC is `Bound`, and the pod is `Running` with the volume mounted.
- `ceph osd blocklist ls` no longer lists the node (after removal), or the entry has expired.
- `ceph health detail` shows no new warnings for the CSI clients.
- Provisioner and node logs show no new errors for five minutes.
- Data written before the incident reads back correctly.

## Escalation

Escalate to the storage owner for:

- Any force delete, blocklist, or omap cleanup. They approve these before you run them.
- Repeated map or mount failures across nodes.
- Possible data corruption (unexpected fsck output, I/O errors in the application).

Give them the PVC and PV names, the node name, the driver container logs, `ceph -s` and `ceph health detail` output,
and what you have already run. Never send a key or a Secret.

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/resource-cleanup.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/expand-pvc.md>
- <https://github.com/rook/rook/blob/v1.21.5/Documentation/Troubleshooting/ceph-csi-common-issues.md>
- <https://docs.ceph.com/en/umbrella/rados/operations/control/#blocklist>
- <https://docs.ceph.com/en/umbrella/rbd/rbd/>
