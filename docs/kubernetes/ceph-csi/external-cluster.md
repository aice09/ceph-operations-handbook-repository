---
title: "Connect Kubernetes to an external Ceph cluster"
doc_type: guide
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Connect Kubernetes to an external Ceph cluster

> **CAUTION** — this page creates CephX users, and optionally a pool and a subvolume group, and it writes a 16 MiB test
> image in the validation step. It does not change existing data. The keys are credentials: keep them in files with mode
> `0600` or stricter, out of shell history, logs and tickets.

## 1. Purpose

Prepare what the ceph-csi drivers need from a Ceph cluster that Kubernetes does not run: network reachability, the
cluster identity, one CephX user per driver, the cluster ConfigMap, and the Secrets that name those users. Do this before
you install a driver with [Helm](install-rbd.md) or with [manifests](install-manifests.md).

## 2. Scope

In scope: the network path from workers to the monitors, OSDs and MDS daemons; the `ceph-csi-config` ConfigMap; the
CephX users and their caps; the Secrets; the RBAC that the upstream manifests create. Out of scope: pool and
subvolume-group preparation in detail ([ceph-preparation.md](ceph-preparation.md)), Rook-managed clusters
([rook-vs-upstream.md](rook-vs-upstream.md)), and the operator.

## 3. Applicable versions

- ceph-csi v3.18.2. The chart and manifests are at the same tag.
- Ceph Squid 19.2.x, Tentacle 20.2.x or Umbrella 21.2.x. The commands were checked against the Umbrella 21.2.2 source.
- Kubernetes and kernel floors: [compatibility.md](compatibility.md).

## 4. Site values

Set these once. Nothing on this page reads a key into a variable.

```bash
# Site values: replace every REPLACE_WITH_ value.
MON1=REPLACE_WITH_MON1_IP
MON2=REPLACE_WITH_MON2_IP
MON3=REPLACE_WITH_MON3_IP
POOL=csi
FS_NAME=cephfs
SUB_VOL_GROUP=csi
RBD_NS=ceph-csi-rbd
CEPHFS_NS=ceph-csi-cephfs
CSI_RBD_USER=csi-rbd
CSI_CEPHFS_USER=csi-cephfs
umask 077
WORK_DIR=$(mktemp -d)     # private directory, mode 0700
```

The monitor variables are IP addresses. Add a port only where a step says so; the port choice is explained in
[section 7](#7-monitor-ports-3300-and-6789).

## 5. Network path

Clients use the **public** network. The cluster network carries OSD replication and heartbeats only, so a worker never needs
it ([network-config-ref](https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/)). A worker must reach:

| Daemon | Port | Why |
|---|---|---|
| Monitors | 3300 (msgr v2) and 6789 (msgr v1) | Monitor addresses; see section 7 |
| OSDs and MDS daemons | 6800 to 7568 by default | Data and metadata traffic |

Check the monitor ports from a worker, because the node plugin runs with `hostNetwork: true` in the upstream manifests:

```bash
for mon in "$MON1" "$MON2" "$MON3"; do
  for port in 3300 6789; do
    timeout 3 bash -c "exec 3<>/dev/tcp/$mon/$port" && echo "$mon:$port open" || echo "$mon:$port closed"
  done
done
```

A closed port is only a problem if your kernels need that protocol (section 7). Run the check on every worker class, not
from an admin host.

## 6. Collect cluster identity

```bash
ceph fsid
ceph mon dump
ceph versions
```

`ceph fsid` returns the cluster UUID. The ceph-csi sample uses the cluster identifier as `clusterID`, and that value must
match the `clusterID` in every StorageClass and VolumeSnapshotClass ([ceph-preparation.md](ceph-preparation.md)).

> **UNVERIFIED** — the ceph-csi documentation in these sources does not state a maximum length for `clusterID`. A UUID
> is 36 characters. Check the driver source for the length rule before you use a different identifier.

## 7. Monitor ports, 3300 and 6789

Ceph monitors listen on 3300 for msgr v2 and on 6789 for msgr v1 ([msgr2](https://docs.ceph.com/en/umbrella/rados/configuration/msgr2/)).
The `rbd` man page gives the kernel client's transport options. `ms_mode` appeared in kernel 5.11, and its default is
`prefer-crc`, which is msgr v2 ([rbd man page](https://docs.ceph.com/en/umbrella/man/8/rbd/)).

| Node kernel | Monitor addresses in `monitors` | Notes |
|---|---|---|
| 5.11 or later | `IP:3300` (v2) | Port 3300 must be reachable from every worker. |
| Before 5.11 | `IP:6789` (v1) | `ms_mode` does not exist on these kernels. Do not set it. Port 6789 must be reachable. |

Use one port class per cluster unless your nodes differ. Mixed kernels need both ports open. The monitor list format
(`IP:port`) is the one in the ceph-csi sample.

> **UNVERIFIED** — whether ceph-csi v3.18.2 accepts the bracketed `[v2:IP:3300/0,v1:IP:6789/0]` form in `monitors`, and
> the exact error a worker reports when its kernel cannot use the listed protocol. The sources here show only `IP:port`
> strings. Test one node with the list you plan to use before you roll it out.

On kernels 5.11 or later, a StorageClass can pass map options with the `mapOptions` parameter in the form
`krbd:<option>` ([RBD deployment guide](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md)). Do not add
`ms_mode` unless a node needs a non-default protocol.

When monitors move, add the new addresses to `monitors` **before** you remove the old ones, so that the list always
contains a reachable monitor.

## 8. Prepare the RBD pool and the CephFS subvolume group

Create the pool and the subvolume group only if they do not exist yet. The steps are in
[ceph-preparation.md](ceph-preparation.md#3-rbd-pool) and [ceph-preparation.md](ceph-preparation.md#4-cephfs-filesystem-and-subvolume-group).
The two commands that matter for this page are:

```bash
rbd pool init "$POOL"
ceph fs subvolumegroup create "$FS_NAME" "$SUB_VOL_GROUP"
```

`rbd pool init` sets the `rbd` application on the pool; the RBD user caps below need that. ceph-csi does not create the
subvolume group. The sample ConfigMap says the group "must already exist in the filesystem", so create it first
([fs-volumes](https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/)).

## 9. CephX users and caps

The caps are the ones in the ceph-csi capability document at v3.18.2
([capabilities.md](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/capabilities.md)). The RBD command below keeps every
cap on one command. The upstream text breaks after the `osd` line without a backslash, which creates the user without the
`mon` cap.

```bash
ceph auth get-or-create "client.$CSI_RBD_USER" --key-type=aes \
  mon 'profile rbd' \
  mgr "profile rbd pool=$POOL" \
  osd "profile rbd pool=$POOL" \
  -o "$WORK_DIR/$CSI_RBD_USER.keyring"

ceph auth get-or-create "client.$CSI_CEPHFS_USER" --key-type=aes \
  mgr 'allow rw' \
  osd "allow rwx tag cephfs metadata=$FS_NAME, allow rw tag cephfs data=$FS_NAME" \
  mds "allow r fsname=$FS_NAME path=/volumes, allow rws fsname=$FS_NAME path=/volumes/$SUB_VOL_GROUP" \
  mon "allow r fsname=$FS_NAME" \
  -o "$WORK_DIR/$CSI_CEPHFS_USER.keyring"
```

`-o` writes the keyring to a file so that the key is not printed. `--key-type=aes` is the type the upstream commands use;
the key-type choice and the `aes256k` requirements are in [compatibility.md](compatibility.md#kernel-clients-and-aes256k).

Check the caps without printing the key. Only the `caps` lines are shown:

```bash
ceph auth get "client.$CSI_RBD_USER" | grep caps
ceph auth get "client.$CSI_CEPHFS_USER" | grep caps
```

The RBD caps must be exactly `mon "profile rbd"`, `mgr "profile rbd pool=$POOL"` and `osd "profile rbd pool=$POOL"`.
Never use `client.admin` for a driver ([security.md](security.md#1-secrets)).

## 10. Kubernetes Secrets

Create one Secret per driver in the driver's namespace. The `userID` has no `client.` prefix. The key goes from the
monitor to the Secret through a file, so it does not reach the shell history or the process list.

```bash
ceph auth get-key "client.$CSI_RBD_USER" | tr -d '\n' > "$WORK_DIR/rbd.key"
printf '%s' "$CSI_RBD_USER" > "$WORK_DIR/rbd.id"
kubectl create namespace "$RBD_NS"
kubectl -n "$RBD_NS" create secret generic csi-rbd-secret \
  --from-file=userID="$WORK_DIR/rbd.id" --from-file=userKey="$WORK_DIR/rbd.key"

ceph auth get-key "client.$CSI_CEPHFS_USER" | tr -d '\n' > "$WORK_DIR/cephfs.key"
printf '%s' "$CSI_CEPHFS_USER" > "$WORK_DIR/cephfs.id"
kubectl create namespace "$CEPHFS_NS"
kubectl -n "$CEPHFS_NS" create secret generic csi-cephfs-secret \
  --from-file=userID="$WORK_DIR/cephfs.id" --from-file=userKey="$WORK_DIR/cephfs.key"
```

The Secret names and keys match the shapes in
[`examples/kubernetes/ceph-csi/rbd/secret.yaml`](../../../examples/kubernetes/ceph-csi/rbd/secret.yaml) and
[`examples/kubernetes/ceph-csi/cephfs/secret.yaml`](../../../examples/kubernetes/ceph-csi/cephfs/secret.yaml). Those files
hold placeholders only. Do not apply them with real values in a file that goes into Git.

The `tr -d '\n'` removes a newline that `ceph auth get-key` may print. Whether that newline is present is UNVERIFIED for
this release; removing it is harmless either way.

Do not read the Secret back with `kubectl get secret -o yaml` in a shared log. The Secret holds the key.

## 11. The cluster ConfigMap

The drivers read `config.json` from a ConfigMap named `ceph-csi-config`. The source of that content depends on the install
method:

- **Helm:** the chart renders the ConfigMap from `csiConfig` in the values file
  ([`csiplugin-configmap.yaml`](https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/templates/csiplugin-configmap.yaml)).
  Put the entries below into `csiConfig` and do not create the ConfigMap yourself ([install-rbd.md](install-rbd.md), step 3).
  The chart values default is `csiConfig: []`.
- **Manifests:** the upstream `csi-config-map.yaml` is an empty list. Create the ConfigMap yourself in each driver
  namespace, as in [install-manifests.md](install-manifests.md).

The entries, in the shape of the upstream sample
([`deploy/csi-config-map-sample.yaml`](https://github.com/ceph/ceph-csi/blob/v3.18.2/deploy/csi-config-map-sample.yaml)):

```bash
FSID=REPLACE_WITH_FSID    # from ceph fsid, section 6
cat > "$WORK_DIR/config.json" <<JSON
[
  {
    "clusterID": "$FSID",
    "monitors": ["$MON1:3300", "$MON2:3300", "$MON3:3300"],
    "cephFS": {"subvolumeGroup": "$SUB_VOL_GROUP"}
  }
]
JSON
python3 -m json.tool "$WORK_DIR/config.json" > /dev/null && echo "config.json parses"
```

The monitor list above uses port 3300. For kernels before 5.11, use `:6789` ([section 7](#7-monitor-ports-3300-and-6789)).

| Key | Meaning |
|---|---|
| `clusterID` | Must equal the `clusterID` in every StorageClass, letter for letter. |
| `monitors` | List all monitors. A kernel client tries them in turn. |
| `cephFS.subvolumeGroup` | Optional; defaults to `csi`. The group must already exist. |
| `rbd.radosNamespace` | Optional. Puts this cluster's RBD metadata in a RADOS namespace; the namespace must already exist. Do not add it to a cluster already in use. |
| `cephFS.kernelMountOptions`, `cephFS.fuseMountOptions` | Optional mount options for CephFS mounts. |
| `readAffinity` | Optional read-from-near-OSD settings with `crushLocationLabels`. |

The sample file in the ceph-csi tree is not valid JSON: it lacks commas after the `subvolumeGroup` value and after the
`cephFS` object. The `python3 -m json.tool` line above catches that kind of error before the ConfigMap goes into the
cluster. Create the ConfigMap from the file, in each driver namespace:

```bash
kubectl -n "$RBD_NS" create configmap ceph-csi-config --from-file=config.json="$WORK_DIR/config.json"
kubectl -n "$CEPHFS_NS" create configmap ceph-csi-config --from-file=config.json="$WORK_DIR/config.json"
```

Edits take effect in running pods without a restart, as the sample notes.

## 12. Validate the RBD credentials

Prove the RBD user can create, inspect and remove an image in the pool. The test image is the only object this step creates.

```bash
rbd --id "$CSI_RBD_USER" --keyring "$WORK_DIR/$CSI_RBD_USER.keyring" create "$POOL/csi-access-test" --size 16M
rbd --id "$CSI_RBD_USER" --keyring "$WORK_DIR/$CSI_RBD_USER.keyring" info "$POOL/csi-access-test"
rbd --id "$CSI_RBD_USER" --keyring "$WORK_DIR/$CSI_RBD_USER.keyring" rm "$POOL/csi-access-test"
```

`rbd rm` deletes only the 16 MiB test image. If `create` fails with a permission error, check the caps in section 9
before you change anything else.

Clean up the working directory when the Secrets exist and the validation passed:

```bash
rm -r "$WORK_DIR"
```

## 13. RBAC created by the install

The upstream manifests create these objects. The charts create their own RBAC objects; in the CephFS chart,
`rbac.leastPrivileges` (default `true`) scopes the node plugin's Role to Secrets.

| Service account | Rights in the upstream manifests | Why |
|---|---|---|
| RBD provisioner (`rbd-csi-provisioner`) | ClusterRole: get, list, watch on `secrets` and `nodes`; PersistentVolume and claim objects; storage classes; snapshot objects. Role in its namespace: `configmaps` and `leases`. | Sidecars read the Secrets that the StorageClass names. |
| RBD node plugin (`rbd-csi-nodeplugin`) | ClusterRole: get on `nodes`, `configmaps`, `serviceaccounts` and `persistentvolumes`; get, list, watch on `secrets`; list, get on `volumeattachments`; create on `serviceaccounts/token`. | The node plugin reads Secrets for each mount. The manifest comment says the Secret access covers Vault tokens and connection options in tenant namespaces. |

Because these accounts can read Secrets, anyone who can create pods or run `exec` in a driver namespace can read the
driver's CephX key. See [security.md](security.md#2-rbac).

## 14. Next steps

- Install with the chart: [install-rbd.md](install-rbd.md). Put the ConfigMap values into `csiConfig`.
- Install with manifests: [install-manifests.md](install-manifests.md).
- StorageClasses: [storageclasses.md](storageclasses.md). The `clusterID` and the Secret names must match this page.

## Official references

- [ceph-csi RBD deployment guide (v3.18.2)](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md)
- [ceph-csi capabilities (v3.18.2)](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/capabilities.md)
- [ceph-csi sample cluster ConfigMap (v3.18.2)](https://github.com/ceph/ceph-csi/blob/v3.18.2/deploy/csi-config-map-sample.yaml)
- [ceph-csi RBD chart values (v3.18.2)](https://github.com/ceph/ceph-csi/blob/v3.18.2/charts/ceph-csi-rbd/values.yaml)
- [ceph-csi RBD manifests (v3.18.2)](https://github.com/ceph/ceph-csi/tree/v3.18.2/deploy/rbd/kubernetes)
- [Ceph messenger v2 (Umbrella)](https://docs.ceph.com/en/umbrella/rados/configuration/msgr2/)
- [Ceph network reference (Umbrella)](https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/)
- [Ceph user management (Umbrella)](https://docs.ceph.com/en/umbrella/rados/operations/user-management/)
- [CephFS volumes and subvolumes (Umbrella)](https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/)
- [RBD man page (Umbrella)](https://docs.ceph.com/en/umbrella/man/8/rbd/)
