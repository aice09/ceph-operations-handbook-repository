---
title: "Connect Kubernetes to an external Ceph cluster"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Connect Kubernetes to an external Ceph cluster

This page prepares the Ceph side and the three Kubernetes objects every ceph-csi installation needs: the cluster ConfigMap, the Secrets, and RBAC. Do it before you install the drivers.

The Ceph commands were run on a 19.2.3 lab, and a ceph-csi v3.18.2 controller used the resulting users.

## 1. Check the path

Every worker node needs to reach every monitor (3300, and 6789 for v1 clients), all OSDs, and for CephFS the MDSs (6800 to 7568 by default) on the **public** network. The controller pods need the same plus the active manager. The cluster network is never used by clients. See [firewall rules](../../networking/firewall-dns.md).

```bash
# From a worker node, for each monitor
for mon in 10.10.10.11 10.10.10.12 10.10.10.13; do
  timeout 3 bash -c "exec 3<>/dev/tcp/$mon/3300" && echo "$mon ok" || echo "$mon FAILED"
done
```

A pod network that masquerades through the node works. The node plugin uses `hostNetwork`, so test from the node, not only from a pod.

## 2. Collect cluster identity

```bash
ceph fsid
ceph mon dump
ceph versions
```

Use the fsid as `clusterID`. It is unique, stable and has 36 characters, the maximum allowed.

## 3. Prepare RBD

```bash
POOL=kubernetes
ceph osd pool create "$POOL"
rbd pool init "$POOL"
ceph osd pool ls detail | grep "'$POOL'"
```

Without `rbd pool init` the pool has no `rbd` application tag, and the `profile rbd` capability is refused. Set replica count and CRUSH rule as for any [production pool](../../storage/pools/README.md).

Create the user. These are the capabilities from the ceph-csi documentation, limited to one pool:

```bash
POOL=kubernetes
USER=csi-rbd
KEY_DIR=$(mktemp -d)   # mode 0700
ceph auth get-or-create "client.$USER" \
  mgr "profile rbd pool=$POOL" \
  osd "profile rbd pool=$POOL" \
  mon "profile rbd" -o "$KEY_DIR/$USER.keyring"
ceph auth get "client.$USER" | grep caps
```

The upstream page lacks a line continuation after the `osd` line, so a literal copy creates a user without the `mon` capability. Check the output for all three lines.

On Ceph 19.2.6, 20.2.4, 21.2.0 and later, add `--key-type=aes` unless every node kernel supports `aes256k`; see [compatibility](compatibility.md#cephx-key-types-aes-and-aes256k).

## 4. Prepare CephFS

`ceph fs volume create` also creates pools and, with cephadm, deploys MDS daemons. Skip it if the file system exists.

```bash
FS=cephfs
GROUP=csi
ceph fs volume create "$FS"
ceph fs subvolumegroup create "$FS" "$GROUP"
ceph fs status "$FS"
ceph fs subvolumegroup ls "$FS"
```

ceph-csi does **not** create the group. If it is missing, every claim fails; the exact error is in [troubleshooting](troubleshooting.md#provisioning-errors).

```bash
FS=cephfs
GROUP=csi
USER=csi-cephfs
KEY_DIR=$(mktemp -d)   # mode 0700
ceph auth get-or-create "client.$USER" \
  mgr "allow rw" \
  osd "allow rwx tag cephfs metadata=$FS, allow rw tag cephfs data=$FS" \
  mds "allow r fsname=$FS path=/volumes, allow rws fsname=$FS path=/volumes/$GROUP" \
  mon "allow r fsname=$FS" -o "$KEY_DIR/$USER.keyring"
ceph auth get "client.$USER" | grep caps
```

The `s` in `rws` permits snapshots. `mgr "allow rw"` is broad, but provisioning uses manager commands and upstream documents no narrower form.

## 5. Create the Secrets

`userID` has **no** `client.` prefix. Create the Secret from files so that the key reaches neither the shell history nor the process list.

```bash
umask 077
WORK=$(mktemp -d)
printf %s csi-rbd > "$WORK/userID"
ceph auth get-key client.csi-rbd > "$WORK/userKey"
kubectl create namespace ceph-csi-rbd
kubectl -n ceph-csi-rbd create secret generic csi-rbd-secret \
  --from-file=userID="$WORK/userID" --from-file=userKey="$WORK/userKey"

printf %s csi-cephfs > "$WORK/userID"
ceph auth get-key client.csi-cephfs > "$WORK/userKey"
kubectl create namespace ceph-csi-cephfs
kubectl -n ceph-csi-cephfs create secret generic csi-cephfs-secret \
  --from-file=userID="$WORK/userID" --from-file=userKey="$WORK/userKey"
rm -r "$WORK"
```

`get-key` prints no trailing newline; a newline or a double base64 encoding in the Secret is a common cause of authentication failure. If Ceph and Kubernetes are administered from different hosts, move the key through your secret manager.

The Secrets sit in the driver namespaces, not in application namespaces, so application users cannot read them. Shapes for reference: [`rbd/secret.yaml`](../../../examples/kubernetes/rbd/secret.yaml), [`cephfs/secret.yaml`](../../../examples/kubernetes/cephfs/secret.yaml).

## 6. The cluster ConfigMap

The drivers read `config.json` from the ConfigMap `ceph-csi-config`. The Helm chart renders it from `csiConfig`; for a manifest install use [`rbd/csi-config-map.yaml`](../../../examples/kubernetes/rbd/csi-config-map.yaml).

```json
[
  {
    "clusterID": "REPLACE_WITH_FSID",
    "monitors": ["10.10.10.11:3300", "10.10.10.12:3300", "10.10.10.13:3300"],
    "rbd": {"radosNamespace": ""},
    "cephFS": {"subvolumeGroup": "csi", "kernelMountOptions": "ms_mode=prefer-crc"}
  }
]
```

| Key | Use |
|---|---|
| `clusterID` | Must equal the StorageClass parameter, letter for letter |
| `monitors` | List **all** monitors; clients try them in turn |
| `rbd.radosNamespace` | Put this cluster's images in one RBD namespace of the pool |
| `cephFS.subvolumeGroup` | Default `csi`; must exist |
| `cephFS.kernelMountOptions`, `fuseMountOptions` | Options added to each mount |
| `readAffinity` | Reads from near OSDs, see [advanced](advanced.md#read-affinity) |

The running drivers pick up changes without a restart; allow a minute or two for kubelet to refresh the mounted file. The sample file in the ceph-csi repository is not valid JSON, so do not copy it literally. Validate yours:

```bash
kubectl -n ceph-csi-rbd get cm ceph-csi-config -o jsonpath='{.data.config\.json}' | jq .
```

### Port 3300 or 6789

`rbd map` uses messenger v2 (`ms_mode=prefer-crc`) unless told otherwise. A list with only `:6789` addresses then has no usable monitor, and the map fails with:

```text
rbd: failed to get mon address (possible ms_mode mismatch)
```

| Node kernel | Monitor list | Extra setting |
|---|---|---|
| 5.11 or later | `:3300` | None for RBD; the explicit CephFS option above |
| Older | `:6789` | StorageClass `mapOptions: "krbd:ms_mode=legacy"`, CephFS `ms_mode=legacy` where the kernel knows the option |

This behavior was read from the `rbd` source of 20.2.2 and 21.2.2, not tested with a kernel here. Kernels before 5.11 reject `ms_mode` as an unknown option, so test the exact combination on one node before you roll it out.

### When monitors change

A static list goes stale when monitors move. Existing kernel clients follow the monmap, but new mounts use the list. Add new monitor addresses **before** you remove the old ones.

## 7. RBAC

The charts and manifests create what is needed:

| Service account | Main rights | Why |
|---|---|---|
| Provisioner | PV create/delete; PVC, StorageClass, VolumeAttachment, snapshot objects; **get/list/watch Secrets cluster-wide**; Leases in its namespace | Sidecars read the Secrets named in StorageClasses |
| RBD node plugin | get Node; get/list/watch Secrets, ServiceAccounts, PVs, VolumeAttachments | Volume healer for rbd-nbd, encryption with tenant tokens |
| CephFS node plugin | Reduced by the chart's `rbac.leastPrivileges: true` (default) | |

Because these accounts can read Secrets, whoever can create pods or `exec` in the driver namespaces effectively has cluster-wide Secret access. See [security](security.md#kubernetes-rbac).

## Validation

Before you install anything, prove the credentials with the same rights the driver will have:

```bash
POOL=kubernetes
KEYRING=$(mktemp)
ceph auth get client.csi-rbd -o "$KEYRING"
rbd --id csi-rbd --keyring "$KEYRING" create "$POOL/csi-access-test" --size 16M
rbd --id csi-rbd --keyring "$KEYRING" info "$POOL/csi-access-test"
rbd --id csi-rbd --keyring "$KEYRING" remove "$POOL/csi-access-test"
rm -f "$KEYRING"
```

`rbd remove` here deletes only the 16 MiB test image that the block itself created.

## Next

[Install with Helm](install-helm.md), [with manifests](install-manifests.md), or [with the operator](rook-vs-upstream.md#ceph-csi-operator-in-short).

## Official references

- [ceph-csi capabilities](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/capabilities.md)
- [Sample cluster ConfigMap](https://github.com/ceph/ceph-csi/blob/v3.18.2/deploy/csi-config-map-sample.yaml)
- [FS volumes and subvolumes](https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/)
- [User management](https://docs.ceph.com/en/umbrella/rados/operations/user-management/)
