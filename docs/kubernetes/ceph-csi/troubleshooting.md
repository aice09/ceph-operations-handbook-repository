---
title: "Troubleshoot Ceph CSI"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Troubleshoot Ceph CSI

Find the failing step first; the fix follows from it. Most of this page is read-only. The parts that change or remove something carry a STOP — CONFIRM block.

Names are those of the Helm charts. For Rook, the operator and raw manifests see [the name table](rook-vs-upstream.md#choose).

## Decision tree

```mermaid
flowchart TD
  A{PVC phase?} -- Pending --> P[Provisioning:<br/>controller pod, csi-provisioner]
  A -- Terminating --> T[Finalizer: still in use]
  A -- Bound --> B{Pod state?}
  B -- Pending --> S[Scheduling: topology, RWOP, CSINode]
  B -- ContainerCreating --> C{VolumeAttachment<br/>attached = true?}
  C -- no --> AT[Attach: csi-attacher,<br/>or still attached elsewhere]
  C -- yes --> N{Which error in pod events?}
  N -- MountVolume.MountDevice --> M[Node plugin on that node:<br/>kernel module, map, mount, key]
  N -- MountVolume.SetUp --> U[Bind mount, fsGroup]
  B -- Running with I/O errors --> IO[Node dmesg, network, blocklist]
```

## Collect the facts

Run this before you change anything. It does not modify the cluster.

```bash
NS=storage-demo
PVC=rbd-pvc
kubectl -n "$NS" describe pvc "$PVC"
kubectl -n "$NS" get events --field-selector "involvedObject.name=$PVC" --sort-by=.lastTimestamp
PV=$(kubectl -n "$NS" get pvc "$PVC" -o jsonpath='{.spec.volumeName}')
kubectl get pv "$PV" -o yaml
kubectl get volumeattachment -o json | jq --arg pv "$PV" \
  '.items[] | select(.spec.source.persistentVolumeName==$pv) | {name:.metadata.name, node:.spec.nodeName, status}'
```

Then the driver logs. Sidecars elect a leader, so read every replica:

```bash
DNS=ceph-csi-rbd
SEL=app=ceph-csi-rbd
kubectl -n "$DNS" get pods -o wide
kubectl -n "$DNS" logs -l "$SEL,component=provisioner" -c csi-provisioner --prefix --tail=100
kubectl -n "$DNS" logs -l "$SEL,component=provisioner" -c csi-rbdplugin --prefix --tail=200
```

For a mount problem, use the plugin pod **on the node of the application pod**:

```bash
DNS=ceph-csi-rbd
NODE=REPLACE_WITH_NODE_NAME
PLUGIN=$(kubectl -n "$DNS" get pod -l app=ceph-csi-rbd,component=nodeplugin \
  --field-selector "spec.nodeName=$NODE" -o name)
kubectl -n "$DNS" logs "$PLUGIN" -c csi-rbdplugin --tail=300
kubectl -n "$DNS" exec "$PLUGIN" -c csi-rbdplugin -- sh -c 'rbd showmapped; dmesg | tail -50'
```

And Ceph:

```bash
ceph health detail
ceph df
rbd status kubernetes/csi-vol-REPLACE_WITH_UUID
rbd info kubernetes/csi-vol-REPLACE_WITH_UUID
```

A cluster in HEALTH_WARN can block writes, for example with a full pool or inactive PGs, while every Kubernetes object looks fine.

## PVC Pending

| Event or condition | Cause | Fix |
|---|---|---|
| `storageclass ... not found` | Typo, class missing | Create the class |
| `waiting for first consumer` | `WaitForFirstConsumer` | Normal; start a pod |
| `waiting for a volume to be created, either by external provisioner ...` and nothing more | No provisioner with that driver name runs | Compare the class's `provisioner` with `kubectl get csidriver`; check the controller pods |
| `failed to provision volume ... error getting secret` | Secret name or namespace in the class is wrong | Fix the Secret; class parameters are immutable, so recreate the class if they are wrong |
| `failed to provision volume ... rpc error` | The driver answered | See below |

### Provisioning errors

These messages were produced by the v3.18.2 controller against a 19.2.3 lab, by causing each fault.

| Driver message | Cause |
|---|---|
| `InvalidArgument ... failed to fetch monitor list using clusterID (nope): missing configuration for cluster ID: "nope"` | `clusterID` in the class is not in the ConfigMap |
| `InvalidArgument ... missing key field 'userKey' in secrets` | Secret lacks a key, or has other key names |
| `Internal ... pool not found: pool (nosuch) not found in Ceph cluster` | Pool name in the class |
| `Internal ... rados: ret=-1, Operation not permitted` | The user's capabilities do not cover this pool |
| `DeadlineExceeded ... context deadline exceeded` | **Wrong key**, unreachable monitors, or a cluster that cannot serve I/O |
| `Aborted ... an operation with the given Volume ID ... already exists` | A previous call still hangs. Follow-up symptom: look for the first `DeadlineExceeded` |
| `InvalidArgument ... feature fast-diff requires object-map to be set` | `imageFeatures` dependencies |
| `InvalidArgument ... multi node access modes are only supported on rbd block type volumes` | RWX with `volumeMode: Filesystem` on RBD |
| `AlreadyExists ... image with the same name ... but with different size already exists` | Same PV name requested with another size; seen after manual edits |
| `InvalidArgument ... volume not found` (CephFS) | `fsName` does not exist |
| `Internal ... "subvolume group 'nogroup' does not exist"` (CephFS) | Create the [subvolume group](external-cluster.md#4-prepare-cephfs) |
| `Aborted ... clone from snapshot is pending` (CephFS) | Normal while Ceph copies |

A wrong key causes a **timeout**, not a clear refusal: the client library keeps trying other monitors. Test the key directly, as in [external cluster validation](external-cluster.md#validation). With the `rbd` CLI the refusal shows at once:

```text
monclient(hunting): handle_auth_bad_method server allowed_methods [2] but i only support [2,1]
rbd: couldn't connect to the cluster!
```

## PVC or PV Terminating

A claim with finalizer `kubernetes.io/pvc-protection` waits for its pods. Find them:

```bash
kubectl -n storage-demo get pods -o json | jq -r --arg pvc rbd-pvc \
  '.items[] | select(any(.spec.volumes[]?; .persistentVolumeClaim.claimName==$pvc)) | .metadata.name'
```

A PV that stays in `Released` with reclaim policy `Delete` failed to delete. `kubectl describe pv` shows why. The common one is `rbd csi-vol-... is still being used`: the image has a watcher.

```bash
rbd status kubernetes/csi-vol-REPLACE_WITH_UUID
```

The watcher's address is the node that still has it mapped. Continue at [stale VolumeAttachments](#stale-volumeattachments). Do **not** remove finalizers to make the object vanish: Kubernetes then forgets the image, and you have an orphan.

## Pod stuck: attach

| Pod event | Meaning | Action |
|---|---|---|
| `Multi-Attach error for volume` | RWO volume still attached to another node | Is the old pod still running or terminating? Is its node dead? Next section |
| `timed out waiting for external-attacher` | csi-attacher not running or not leader | Controller pods and their logs |
| `CSINode NODE does not contain driver rbd.csi.ceph.com` | Node plugin not registered | [Node plugin](#node-plugin-crash-or-missing-registration) |

### Stale VolumeAttachments

A VolumeAttachment is stale when no pod on its node uses the volume any more. Kubernetes normally removes it. It does not when the node is NotReady, because it cannot know whether the node still writes.

```bash
kubectl get volumeattachment -o json | jq -r \
  '.items[] | [.metadata.name, .spec.nodeName, .spec.source.persistentVolumeName, .status.attached, (.metadata.deletionTimestamp // "-")] | @tsv'
kubectl get nodes
```

For a **live** node: find out why unmount failed (kubelet log, `rbd showmapped`, a process that holds the mount). Restarting the pod or draining the node is safer than editing objects.

For a **dead** node use the supported path, the out-of-service taint. It force-detaches volumes and, with controller-publish secrets configured, lets ceph-csi block the old client in Ceph.

> **STOP — CONFIRM**
>
> Attaching a volume elsewhere while the old node still writes corrupts the file system.
>
> - [ ] The node is powered off. Seen at the power controller or hypervisor, not inferred from NotReady.
> - [ ] Nobody will power it on again before the steps below are complete.
> - [ ] `rbd status` of the image has been recorded: which client address is the watcher?
> - [ ] The application owner knows that unsynced data on that node is lost.

```bash
NODE=REPLACE_WITH_NODE_NAME
kubectl taint nodes "$NODE" node.kubernetes.io/out-of-service=nodeshutdown:NoExecute
kubectl get volumeattachment | grep "$NODE"
ceph osd blocklist ls
```

Keep the taint until the node has gone through a **full power cycle**; its old mounts and maps must be gone. Then:

```bash
NODE=REPLACE_WITH_NODE_NAME
kubectl taint nodes "$NODE" node.kubernetes.io/out-of-service=nodeshutdown:NoExecute-
```

If the watcher of a powered-off node does not expire (normally after about 30 seconds) and you must fence it by hand, blocklist the exact client address that `rbd status` printed. A blocklisted kernel client gets I/O errors until it is remounted; entries expire after the given number of seconds.

```bash
CLIENT="10.10.10.31:0/1234567890"   # example: use the address that rbd status printed
ceph osd blocklist add "$CLIENT" 86400
ceph osd blocklist ls
```

Deleting a VolumeAttachment by hand is the last resort, after the same confirmation. Without fencing it removes only the record, not the mount.

## Pod stuck: mount

### RBD map errors

| Message in the pod event or plugin log | Cause | Fix |
|---|---|---|
| `modprobe: FATAL: Module rbd not found` | [Kernel module](#missing-kernel-modules) | Install the module package |
| `rbd: sysfs write failed`, `RBD image feature set mismatch`, `(6) No such device or address` | Image has features the kernel lacks | `rbd info`, then below |
| `unsupported krbd Feature` | Same, detected by the driver | Same |
| `rbd: failed to get mon address (possible ms_mode mismatch)` | Monitor list has only v1 addresses | [Port 3300 or 6789](external-cluster.md#port-3300-or-6789) |
| `rbd: map failed: (110) Connection timed out` | Node cannot reach monitors or OSDs | [Network](#network) |
| `adding ceph secret key to kernel failed`, `key type not supported`, `Unknown error 524` | `aes256k` key on an older kernel | [Key types](compatibility.md#cephx-key-types-aes-and-aes256k) |
| `rbd: map failed: (1) Operation not permitted` | Key or capabilities of the node-stage user | Check the Secret and `ceph auth get` |
| `rbd image ... is still being used` | Watcher from another node | [Stale attachments](#stale-volumeattachments) |
| `rbd: failed to add secret 'csi-rbd' to kernel` | Old `rbd` tool or key type | Same as key types |

Compare features:

```bash
rbd info kubernetes/csi-vol-REPLACE_WITH_UUID | grep features
cat /sys/bus/rbd/supported_features   # on the node
```

`object-map`, `fast-diff`, `exclusive-lock` and `journaling` can be disabled on an existing image; `deep-flatten` can be disabled but not enabled again. Stop the workload first. New volumes need a class with fewer features.

```bash
IMAGE=kubernetes/csi-vol-REPLACE_WITH_UUID
rbd feature disable "$IMAGE" fast-diff object-map
```

The driver never formats a device that already carries a file system signature. An error such as `wrong fs type, bad option, bad superblock` therefore means damage or a wrong `fsType`: take a snapshot or `rbd export` **before** you run any repair tool, and see [RBD troubleshooting](../../storage/rbd/README.md).

### CephFS mount errors

| Message | Cause | Fix |
|---|---|---|
| `mount error: no mds server is up or the cluster is laggy` | No active MDS, or MDS ports blocked | `ceph fs status`, firewall 6800-7568 |
| `mount error 110 = Connection timed out` | Network, wrong `ms_mode` for the port | [Network](#network) |
| `mount error 13 = Permission denied` | MDS capability path, wrong key, key type | `ceph auth get client.csi-cephfs` |
| `mount error 22 = Invalid argument` | Option unknown to this kernel, often `ms_mode` before 5.11 | Remove the option |
| `mount error 2 = No such file or directory` | Subvolume is gone, or wrong `rootPath` | `ceph fs subvolume getpath` |
| `Transport endpoint is not connected` | ceph-fuse died | Restart the application pod |
| `Stale file handle`, `Input/output error`, `Host is down` on a running pod | Client evicted or blocklisted after a network loss | Below |

Was the client evicted?

```bash
ceph fs status cephfs
ceph osd blocklist ls
ceph tell mds.REPLACE_WITH_MDS_NAME session ls | jq '.[] | {id, state, host: .client_metadata.hostname}'
```

To recover a corrupt kernel mount: scale down **every** pod that uses the volume on that node, so that the staging path is unmounted, then start them again. ceph-csi detects a broken mount when it stages the volume and mounts afresh. If unmounting hangs, reboot the node. Data that the client had not yet written is lost after an eviction.

### Missing kernel modules

```bash
sudo modprobe rbd && lsmod | grep -w rbd
sudo modprobe ceph && lsmod | grep -w ceph
```

If they do not load, cloud and minimal images often keep them in a separate package: `linux-modules-extra-$(uname -r)` on Ubuntu, `kernel-modules-extra` or `kernel-modules` on RHEL-family systems. Kernel and module package versions must match, so reboot into the newest installed kernel first. Load them at boot:

```bash
printf 'rbd\nceph\n' | sudo tee /etc/modules-load.d/ceph-csi.conf
```

The plugin mounts the host's `/lib/modules`, so a missing module cannot be fixed inside the container. LUKS volumes also need `dm-crypt`.

## Expansion fails

| Observation | Cause |
|---|---|
| Patch rejected: `only dynamically provisioned pvc can be resized and the storageclass ... must support resize` | `allowVolumeExpansion` missing |
| Condition `FileSystemResizePending` | No pod uses it yet: start one |
| Event `VolumeResizeFailed` with a Secret error | PV has no `controllerExpandSecretRef` |
| Image is larger, `df` is not | Node step failed: node plugin log on that node; then restart the pod |

```bash
kubectl get pv pvc-REPLACE_WITH_PV_UID -o json | jq '.spec.csi.controllerExpandSecretRef, .spec.capacity'
rbd info kubernetes/csi-vol-REPLACE_WITH_UUID | grep size
```

## Snapshot not ready

```bash
NS=storage-demo
SNAP=rbd-pvc-snap
kubectl -n "$NS" describe volumesnapshot "$SNAP"
VSC=$(kubectl -n "$NS" get volumesnapshot "$SNAP" -o jsonpath='{.status.boundVolumeSnapshotContentName}')
kubectl describe volumesnapshotcontent "$VSC"
kubectl -n ceph-csi-rbd logs -l app=ceph-csi-rbd,component=provisioner -c csi-snapshotter --prefix --tail=100
```

| Observation | Cause |
|---|---|
| No `status` at all, no events | snapshot-controller is not installed |
| Content exists, no `snapshotHandle` | csi-snapshotter missing or cannot read the Secret in the class |
| `no matches for kind "VolumeSnapshot"` | CRDs missing |
| With the operator, no `csi-snapshotter` container | `snapshotPolicy` is `none` |
| Delete hangs (CephFS) | A read-only claim still uses it, or a clone is running |

## Controller plugin crash

```bash
DNS=ceph-csi-rbd
kubectl -n "$DNS" get pods -l component=provisioner
kubectl -n "$DNS" describe pod -l component=provisioner | grep -A8 'Last State'
kubectl -n "$DNS" logs -l component=provisioner -c csi-rbdplugin --previous --prefix --tail=80
```

| Cause | Sign |
|---|---|
| ConfigMap or Secret volume missing | `ContainerCreating`, event `FailedMount` with the name |
| CPU too old for the image | Exits at once: `CPU does not support x86-64-v3` |
| Broken `config.json` | Provisioning errors that mention unmarshal |
| Restarted by its own watchdog | Log shows a gRPC call slower than ten minutes. Ceph did not answer; the crash is a symptom |
| Replica Pending | Fewer nodes than replicas (anti-affinity) |

Running volumes do not depend on the controller. You have time to diagnose.

## Node plugin crash or missing registration

```bash
kubectl get csinode REPLACE_WITH_NODE_NAME -o json | jq '.spec.drivers'
kubectl -n ceph-csi-rbd logs REPLACE_WITH_PLUGIN_POD -c driver-registrar
```

Causes: missing toleration, Pod Security refuses `privileged`, a kubelet root directory other than `/var/lib/kubelet` (chart value `kubeletDir`), or a second driver with the same name. Kernel mounts survive a plugin restart; [FUSE mounts do not](operations.md#upgrade).

## Authentication errors

1. `userID` must not start with `client.`.
2. Compare the key in the Secret with Ceph, without printing either:

```bash
A=$(kubectl -n ceph-csi-rbd get secret csi-rbd-secret -o jsonpath='{.data.userKey}' | base64 -d | sha256sum)
B=$(ceph auth get-key client.csi-rbd | sha256sum)
[ "$A" = "$B" ] && echo same || echo different
```

3. `ceph auth get client.csi-rbd` lists `mon`, `mgr` and `osd` capabilities.
4. PVs keep the *name* of the Secret from their creation. A deleted or renamed Secret breaks old volumes while new ones work.
5. After a key change see [rotation](security.md#rotate-the-cephx-key). General diagnosis: [authentication failure runbook](../../runbooks/auth-failure.md).

## Network

Test from the **node**, or from the plugin pod, which shares the node's network:

```bash
DNS=ceph-csi-rbd
PLUGIN=REPLACE_WITH_PLUGIN_POD
for hp in 10.10.10.11:3300 10.10.10.11:6789 10.10.10.21:6800; do
  kubectl -n "$DNS" exec "$PLUGIN" -c csi-rbdplugin -- \
    timeout 3 bash -c "exec 3<>/dev/tcp/${hp%:*}/${hp#*:}" && echo "$hp open" || echo "$hp closed"
done
```

If monitors answer but maps hang, OSD ports are blocked for some hosts, or large packets are dropped: an MTU mismatch lets small handshakes pass and stops data. Test with `ping -M do -s 8972` on a 9000-byte network. See [network troubleshooting](../../networking/troubleshooting.md).

Use `ceph osd dump | grep '^osd'` for the real addresses and ports. They must be public-network addresses.

## Orphaned RBD images

An orphan is an image without a PV or snapshot object. Causes: `Retain` PVs whose object was deleted, removed finalizers, a rebuilt Kubernetes cluster. Finding them is safe. Deleting on the basis of a wrong list is not.

### From PV to image

```bash
kubectl get pv -o json | jq -r '.items[] | select(.spec.csi.driver // "" | endswith("rbd.csi.ceph.com"))
  | [.metadata.name, .status.phase, .spec.csi.volumeAttributes.pool, "csi-vol-" + .spec.csi.volumeHandle[-36:],
     (.spec.claimRef | "\(.namespace)/\(.name)")] | @tsv'
```

### Find candidates

Step 1, with `kubectl` access to **every** Kubernetes cluster that uses the pool. Append the output of all of them to one file.

```bash
OUT=known-ids.txt
set -o pipefail
{
  kubectl get pv -o json | jq -r \
    '.items[].spec.csi | select(. != null and (.driver | endswith("rbd.csi.ceph.com"))) | .volumeHandle[-36:]' &&
  kubectl get volumesnapshotcontent -o json | jq -r \
    '.items[] | select(.spec.driver | endswith("rbd.csi.ceph.com"))
     | .status.snapshotHandle // .spec.source.snapshotHandle // empty | .[-36:]'
} >> "$OUT" && echo "exported $(wc -l < "$OUT") ids" || echo "EXPORT FAILED - do not use $OUT"
```

Step 2, on the Ceph host with that file:

```bash
POOL=kubernetes
KNOWN=known-ids.txt
if [ ! -s "$KNOWN" ]; then
  echo "empty list: every image would look orphaned, stopping"
else
  rbd ls --pool "$POOL" | grep -E '^csi-(vol|snap)-' | grep -vFf "$KNOWN" | while read -r img; do
    printf '%s watchers=%s children=%s pv=%s\n' "$img" \
      "$(rbd status "$POOL/$img" --format json | jq '.watchers | length')" \
      "$(rbd children --all "$POOL/$img" | wc -l)" \
      "$(rados -p "$POOL" getomapval "csi.volume.${img#csi-vol-}" csi.volname /dev/stdout 2>/dev/null | tr -cd 'a-z0-9-')"
  done
fi
```

Lab output (19.2.3), with two live volumes, one snapshot, and one volume whose PV had been left out on purpose. `kubectl` was replaced by a stub that returned these objects:

```text
csi-vol-29226545-1991-4b86-b6cd-1a21b53fef10 watchers=0 children=0 pv=pvc-orphan
```

`-temp` images match through the UUID of their clone and are not listed. The result is a list of **candidates**, not of garbage.

### Remove a confirmed orphan

> **STOP — CONFIRM**
>
> - [ ] Every Kubernetes cluster that uses this pool is in the list, including test and disaster recovery clusters, and Rook.
> - [ ] The candidate shows `watchers=0` and `children=0`, now and again a day later.
> - [ ] It is not a deliberately retained volume. Ask the owner of the old PV name or namespace.
> - [ ] The pool is not a mirroring secondary: there, images without PVs are your disaster recovery copy.
> - [ ] A backup exists if the content could matter: `rbd export` to other storage.

Move to the trash with a delay instead of deleting. This is reversible until the date passes:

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

Trashed images still use space. If someone misses the volume, `rbd trash restore "$POOL/1112a7d342a5"` brings it back under the same name, so the old PV definition works again. After the date:

```bash
POOL=kubernetes
ID=REPLACE_WITH_TRASH_ID
rbd trash rm "$POOL/$ID"
```

Then remove the bookkeeping of that one volume. `PV` is the `pv=` column from the candidate list.

```bash
POOL=kubernetes
UUID=REPLACE_WITH_UUID
PV=REPLACE_WITH_PV_NAME
rados -p "$POOL" getomapval csi.volumes.default "csi.volume.$PV"   # must print the same UUID
rados -p "$POOL" rm "csi.volume.$UUID"
rados -p "$POOL" rmomapkey csi.volumes.default "csi.volume.$PV"
```

Orphaned CephFS subvolumes follow the same logic: compare `ceph fs subvolume ls cephfs csi` with the last 36 characters of CephFS volume handles. There is no trash for subvolumes, so copy the data before `ceph fs subvolume rm`.

## Turn on more logging

Raise the chart value `logLevel` (5 is already verbose) or add librbd logging to the `ceph-config` ConfigMap, then restart the controller pods:

```ini
[global]
  log_to_stderr = true
  debug_rbd = 20
  debug_ms = 1
```

Remove it afterwards; the volume is large.

## What to attach when you escalate

PVC, PV, VolumeAttachment and pod YAML; events; logs of all containers of the controller pods and of the plugin on the affected node; `dmesg` and `uname -r` of that node; `ceph -s`, `ceph health detail`, `rbd info` and `rbd status` of the image; versions of Kubernetes, ceph-csi and Ceph. Remove Secrets first.

## Official references

- [Stale resource cleanup](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/resource-cleanup.md)
- [Rook: common CSI issues](https://github.com/rook/rook/blob/v1.21.5/Documentation/Troubleshooting/ceph-csi-common-issues.md)
- [CephFS troubleshooting](https://docs.ceph.com/en/umbrella/cephfs/troubleshooting/)
- [CephFS client eviction](https://docs.ceph.com/en/umbrella/cephfs/eviction/)
