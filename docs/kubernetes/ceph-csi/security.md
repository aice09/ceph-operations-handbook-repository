---
title: "Ceph CSI security"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Ceph CSI security

## Rules

1. Never give a driver `client.admin`. A leaked StorageClass Secret would then own the whole cluster.
2. One CephX user per Kubernetes cluster **and** per service, so that one can be revoked alone.
3. One pool, RADOS namespace or subvolume group per Kubernetes cluster.
4. Secrets live only in the driver namespace.
5. Volumes that need protection from storage administrators or stolen disks are encrypted.

## Least-privilege capabilities

As given in ceph-csi's [capabilities.md](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/capabilities.md) for v3.18.2:

| | RBD, pool `kubernetes` | CephFS, file system `cephfs`, group `csi` |
|---|---|---|
| mon | `profile rbd` | `allow r fsname=cephfs` |
| mgr | `profile rbd pool=kubernetes` | `allow rw` |
| osd | `profile rbd pool=kubernetes` | `allow rwx tag cephfs metadata=cephfs, allow rw tag cephfs data=cephfs` |
| mds | none | `allow r fsname=cephfs path=/volumes, allow rws fsname=cephfs path=/volumes/csi` |

Commands: [external cluster](external-cluster.md#3-prepare-rbd). In the lab these users completed create, expand, snapshot, restore, clone and delete, and were refused in another pool with `Operation not permitted`.

What they do **not** separate: the RBD user reads and writes every image in its pool, and the CephFS user has OSD access to the data of the whole file system. A root user on one worker node can therefore read volumes of all tenants of that pool. Tenants that must not trust each other need separate pools or namespaces, separate users **and** separate nodes.

Fencing (network fence, out-of-service handling) also needs the right to run `osd blocklist`. `profile rbd` on the monitors includes blocklisting of clients; for CephFS, Rook adds `allow command 'osd blocklist'` explicitly.

### RADOS namespaces

```bash
POOL=kubernetes
NSNAME=team-a
KEY_DIR=$(mktemp -d)
rbd namespace create "$POOL/$NSNAME"
ceph auth get-or-create client.csi-rbd-team-a \
  mon "profile rbd" \
  mgr "profile rbd pool=$POOL namespace=$NSNAME" \
  osd "profile rbd pool=$POOL namespace=$NSNAME" -o "$KEY_DIR/team-a.keyring"
```

Set `rbd.radosNamespace: team-a` in a separate `clusterID` entry of the ConfigMap. Images with journal-based mirroring and clones across namespaces have limits; decide before you create volumes.

## Two users instead of one

A StorageClass has separate Secret parameters for each step, so the node can hold a weaker key.

| Parameter prefix | Used by | Needs |
|---|---|---|
| `provisioner`, `controller-expand`, `controller-publish`, `controller-modify` | Controller pods | Create, delete, manager commands |
| `node-stage`, `node-publish` | Every node | Read and write data |

Ceph-CSI documents one user. Rook creates two and is the reference for the split: its node users have no `mgr` capability for RBD, and its provisioner users have the wide ones. If you split, test every operation, including encryption and rbd-nbd, because the node plugin then runs with less than ceph-csi documents.

## Secret management

- Create Secrets from files or an external secret operator; never commit them. The examples contain only `REPLACE_WITH_…`.
- Kubernetes Secrets are base64, not encryption. Enable [encryption at rest](https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/) for etcd.
- `helm get values` shows everything in values files; so keep `secret.create: false`.
- Audit `get`, `list` and `watch` on Secrets in the driver namespaces.

## Rotate the CephX key

What happens to users of the key when it changes:

| Client | Effect |
|---|---|
| Running kernel mounts and maps | Continue while their session lives. After a longer interruption they must authenticate again, with the key they were given at map time: a retired key then fails |
| New mounts, provisioning | Use the Secret as it is now |

This is why replacing the key in place is risky on a busy cluster. **Use a second user**; both keys stay valid during the move. PVs refer to the Secret by name, so changing the *content* of the Secret reaches old volumes too.

```bash
POOL=kubernetes
NEW=csi-rbd-2027
WORK=$(mktemp -d)
ceph auth get-or-create "client.$NEW" \
  mgr "profile rbd pool=$POOL" osd "profile rbd pool=$POOL" mon "profile rbd" -o "$WORK/keyring"
printf %s "$NEW" > "$WORK/userID"
ceph auth get-key "client.$NEW" > "$WORK/userKey"
kubectl -n ceph-csi-rbd create secret generic csi-rbd-secret \
  --from-file=userID="$WORK/userID" --from-file=userKey="$WORK/userKey" \
  --dry-run=client -o yaml | kubectl apply -f -
rm -r "$WORK"
```

Then:

1. Create a test claim and pod. If that fails, put the old values back into the Secret; nothing else has changed.
2. Move existing volumes to the new user: drain nodes one at a time, as for a kernel update. Unmounting and mounting picks up the new Secret.
3. Check that nobody uses the old user. Ask every monitor, because each only knows its own sessions:

```bash
OLD=client.csi-rbd
for m in $(ceph mon dump -f json | jq -r '.mons[].name'); do
  ceph tell "mon.$m" sessions | jq -r --arg u "$OLD" '.[] | select(.entity_name==$u) | .socket_addr.addr'
done | sort | uniq -c
```

4. When the list stays empty for a day, retire the old user. Keep it until then; removing it early makes old mounts fail at their next reconnect.

> **STOP — CONFIRM** before retiring the old user
>
> - [ ] The session list is empty on all monitors, checked more than once.
> - [ ] No Secret in any cluster or Git repository names the old user.
> - [ ] The keyring is saved in your secret store for a quick return: `ceph auth get client.csi-rbd`.

```bash
ceph auth rm client.csi-rbd
```

Alternatives on the same user:

| Command | Behavior |
|---|---|
| `ceph auth rotate client.csi-rbd` | Replaces the key at once; the old one is invalid. Only in a maintenance window or after a leak |
| `ceph auth get-or-create-pending`, then `commit-pending` or `clear-pending` | Both keys are valid at first, but the old one is retired as soon as a client uses the new one. Not suited to many nodes |

Rook automates generations with `spec.security.cephx.csi` (`keyRotationPolicy: KeyGeneration`, `keyGeneration`, `keepPriorKeyCountMax`); see [its rotation guide](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Advanced/cephx-key-rotation.md). General background: [key rotation](../../security/key-rotation.md).

After a **leak**, speed matters more than uptime: create the new user, update the Secret, remove the old user, and expect to restart affected pods.

## Kubernetes RBAC

- The provisioner's ClusterRole reads Secrets in the whole cluster. Treat `pods/exec`, pod creation and service account tokens in the driver namespaces as cluster-admin.
- Developers need rights on PVCs and VolumeSnapshots in their namespaces, nothing on StorageClasses, PVs or driver namespaces.
- Whoever can create **PersistentVolumes** can point one at any image or path that the CSI user can read. Do not delegate it.
- Limit consumption with ResourceQuota:

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: storage
  namespace: storage-demo
spec:
  hard:
    persistentvolumeclaims: "20"
    requests.storage: 500Gi
    csi-rbd-sc.storageclass.storage.k8s.io/requests.storage: 200Gi
```

### Bind a volume to one service account

ceph-csi 3.18 can refuse to mount a volume for pods with a different service account. The restriction is metadata on the volume:

```bash
rbd image-meta set kubernetes/csi-vol-REPLACE_WITH_UUID .rbd.csi.ceph.com/serviceaccount my-app-sa
ceph fs subvolume metadata set cephfs csi-vol-REPLACE_WITH_UUID \
  .cephfs.csi.ceph.com/serviceaccount my-app-sa --group_name csi
```

Setting and listing the metadata was tested in the lab; the refusal at mount time was not.

## Encryption

| Layer | Protects against | How |
|---|---|---|
| In transit | Reading the network | `ms_mode=secure`, see [RBD map options](https://docs.ceph.com/en/umbrella/man/8/rbd/) and [transport encryption](../../security/README.md) |
| OSD disks | Stolen or returned disks | dmcrypt on the OSDs |
| Volume | Also Ceph administrators and other CephX users | ceph-csi: LUKS for RBD, fscrypt for CephFS |

With volume encryption, data is encrypted on the node before it reaches Ceph. Enable it when the volume is created; existing volumes cannot be converted, so copy the data to a new claim.

[`rbd/storageclass-encrypted.yaml`](../../../examples/kubernetes/rbd/storageclass-encrypted.yaml) uses the `metadata` KMS type: a random passphrase per volume, stored encrypted in the image metadata, unlocked by one passphrase in a Kubernetes Secret.

| KMS type | Key kept in | Comment |
|---|---|---|
| `metadata` | Kubernetes Secret | Simple; as strong as your Secret protection |
| `vault`, `vaulttokens`, `vaulttenantsa` | HashiCorp Vault | Per-tenant options; keep certificate verification on, although upstream's samples switch it off |
| `aws-metadata`, `aws-sts-metadata`, `azure-kv`, `ibmkeyprotect`, `kmip` | External service | Nodes need access to the service at every mount |

> **STOP — CONFIRM** before you store real data in an encrypted class
>
> - [ ] The KMS key or the `csi-rbd-kek` Secret is backed up **outside** this Kubernetes cluster. Without it the volumes are lost; Ceph cannot help.
> - [ ] A restore was tested: rebuild the Secret from the backup and mount a volume.
> - [ ] Nodes have `dm-crypt` (RBD) or kernel 6.6 with fscrypt (CephFS).

An RBD snapshot, restore or mirror of an encrypted volume needs the same key. Do not change `csi-rbd-kek` in place: volumes wrapped with the old value become unreadable.

## Audit checklist

- `ceph auth ls` shows no CSI user with `allow *`, except where your operator requires it.
- No Secret contains `userID: admin`: `kubectl get secrets -A -o json | jq -r '.items[] | select((.data.userID // "" | @base64d) == "admin") | "\(.metadata.namespace)/\(.metadata.name)"'`
- Driver namespaces have restricted RBAC, and images are pinned.
- Node plugin pods are the only privileged pods in those namespaces.

## Official references

- [ceph-csi capabilities](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/capabilities.md)
- [KMS examples](https://github.com/ceph/ceph-csi/tree/v3.18.2/examples/kms/vault)
- [Ceph user management](https://docs.ceph.com/en/umbrella/rados/operations/user-management/)
