---
title: "Ceph-side preparation for ceph-csi"
doc_type: guide
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# Ceph-side preparation for ceph-csi

> **CAUTION** — this page creates pools, a subvolume group and CephX users. It does not change existing data. The keys
> it creates are credentials: keep them out of shell history, logs and tickets.

Before the first install, the Ceph side needs four things: a pool for RBD images, a filesystem and subvolume group for
CephFS, one CephX user per driver with the caps from the ceph-csi documentation, and the cluster identifiers
(`clusterID`, monitor list). This page does those in that order. None of the commands here is run against a cluster by
this handbook; they are checked against the Ceph 21.2.2 source and the ceph-csi v3.18.2 documentation.

## 1. Prerequisites

- A healthy cluster. Check `ceph -s` and `ceph health detail` first. `HEALTH_OK` alone does not authorise anything,
  but a cluster that is not healthy will make provisioning hang. See [cluster-status](../../cheatsheets/cluster-status.md).
- Admin access for this one-off setup. Use an operator account; do not give `client.admin` to the CSI drivers.
- Kubernetes nodes that meet [compatibility.md](compatibility.md).

## 2. Collect cluster identifiers

```bash
ceph fsid
ceph mon dump
```

`ceph fsid` returns the cluster UUID. The ceph-csi RBD documentation suggests using it as `clusterID`. A `clusterID`
must be unique across all Ceph clusters the Kubernetes cluster uses, must be 36 bytes or fewer, and should never change
after the first volume is created. The monitor addresses come from `ceph mon dump`.

UNVERIFIED: whether ceph-csi accepts msgr2 addresses in the `monitors` list (`[v2:…]` form) for v3.18.2. The sources
show `IP:port` strings only. Use the `v1` port `6789` form from the examples until you confirm.

## 3. RBD pool

```bash
POOL=csi
ceph osd pool create "$POOL"
rbd pool init "$POOL"
```

`rbd pool init` sets the `rbd` application on the pool. Keep the pool name in the CephX caps below in step. Use a
replicated pool unless you have an erasure-coded data pool. For erasure coding the ceph-csi docs want a replicated
metadata pool in `pool` and the erasure-coded pool in `dataPool` ([storageclasses.md](storageclasses.md)).

## 4. CephFS filesystem and subvolume group

```bash
FS_NAME=cephfs
SUB_VOL_GROUP=csi
ceph fs subvolumegroup create "$FS_NAME" "$SUB_VOL_GROUP"
```

The filesystem must already exist ([create-filesystem](../../storage/cephfs/create-filesystem.md)). The subvolume group
must exist before the first PVC. If it is missing, the PVC stays `Pending` (CephFS deploy doc). The group name must
match `cephFS.subvolumeGroup` in `ceph-csi-config`, which defaults to `csi`, and the `path=/volumes/csi` in the caps
below.

## 5. CephX users and caps

The caps are the ones in the ceph-csi `docs/capabilities.md` at v3.18.2. The commands below use single quotes so that the
shell does not expand the `profile` strings.

### RBD user

```bash
CSI_RBD_USER=csi-rbd
ceph auth get-or-create --key-type=aes "client.$CSI_RBD_USER" \
  mon 'profile rbd' \
  mgr "profile rbd pool=$POOL" \
  osd "profile rbd pool=$POOL"
```

The same user serves provisioner, expand, publish and node-stage in the StorageClass, as the upstream document
describes. The caps are `mon "profile rbd"`, `mgr "profile rbd pool=csi"` and `osd "profile rbd pool=csi"`.

> **Upstream documentation error.** `docs/capabilities.md` has a missing line continuation after the `osd` line in its RBD
> command. Without the `\`, the shell runs `mon "profile rbd"` as a separate command, so the user is created without
> the `mon` cap. The command above keeps all caps on one command.

### CephFS user

```bash
CSI_CEPHFS_USER=csi-cephfs
ceph auth get-or-create --key-type=aes "client.$CSI_CEPHFS_USER" \
  mgr 'allow rw' \
  osd "allow rwx tag cephfs metadata=$FS_NAME, allow rw tag cephfs data=$FS_NAME" \
  mds "allow r fsname=$FS_NAME path=/volumes, allow rws fsname=$FS_NAME path=/volumes/$SUB_VOL_GROUP" \
  mon "allow r fsname=$FS_NAME"
```

`--key-type=aes` is what the upstream docs use. For `aes256k`, see the next section before you choose it.

### Key type

- `--key-type=aes` works with every supported kernel.
- `aes256k` needs the host kernel and client-library floors in [compatibility.md](compatibility.md#kernel-clients-and-aes256k).
  On a cluster whose allowed ciphers already prefer `aes256k`, a new user created without `--key-type` gets the
  cluster's preferred type, so set the type explicitly.
- Migrating an existing user is covered in [security.md](security.md#7-cephx-key-migration-aes-to-aes256k).

UNVERIFIED: whether the ceph-csi v3.18.2 userspace libraries inside the driver image accept `aes256k` keys. The
sources do not say. Test on one node first.

### Check the caps without printing the key

Viewing a user prints its key. Run this only in a private terminal, and do not paste the output anywhere:

```bash
ceph auth get "client.$CSI_RBD_USER" | grep -v key
```

## 6. Write the key into the Kubernetes Secret

Create the key file with a restrictive umask and put it into the Secret. The key is used once, then removed.

```bash
umask 077
ceph auth get-key "client.$CSI_RBD_USER" > rbd-key.txt
```

Put the value in `userKey` of [`examples/kubernetes/ceph-csi/rbd/secret.yaml`](../../../examples/kubernetes/ceph-csi/rbd/secret.yaml)
in a copy you keep out of git, set `userID` to `csi-rbd` (no `client.` prefix), then:

```bash
kubectl create -f secret.yaml
rm -f rbd-key.txt
```

`ceph auth get-key` is in the 21.2.2 monitor command table (`auth get-key`). The secret must never be printed with
`kubectl get secret -o yaml` or `kubectl describe` in a shared log; see [security.md](security.md#1-secrets).

## 7. Values to carry into the install

| Value | Source | Used in |
|---|---|---|
| `clusterID` | `ceph fsid` | `csiConfig`, every StorageClass and VolumeSnapshotClass |
| monitor addresses | `ceph mon dump` | `csiConfig[].monitors` |
| RBD pool | step 3 | `storageClass.pool` |
| CephFS filesystem | step 4 | `storageClass.fsName` |
| subvolume group | step 4 | `csiConfig[].cephFS.subvolumeGroup` |
| CephX user IDs | step 5 | Secret `userID` (without `client.`) |

Next: [install-rbd.md](install-rbd.md) or [install-cephfs.md](install-cephfs.md).

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/capabilities.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://docs.ceph.com/en/umbrella/rbd/rados-rbd-cmds/>
- <https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/>
- <https://docs.ceph.com/en/umbrella/rados/operations/user-management/>
