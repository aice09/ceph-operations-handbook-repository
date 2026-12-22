---
title: "CephX users and capabilities"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephX users and capabilities

All examples need an entity with `mon 'allow *'`, normally `client.admin`. Each example was run on a 19.2.3 lab cluster, including the denied operation.

## Capability syntax

```text
mon  'allow r'                                     read cluster state
mon  'profile rbd'                                 named set of permissions
mon  'allow command "osd set" with key=noout'      one command, one argument
osd  'allow rw pool=vms'                           one pool
osd  'allow rw pool=vms namespace=tenant-a'        one RADOS namespace
osd  'allow rw tag cephfs data=cephfs'             all pools with that application tag
osd  'profile rbd pool=vms'                        profile limited to a pool
mds  'allow rw fsname=cephfs path=/web'            one directory tree
```

Join several grants with a comma inside the quotes. An entity can only do what one of its grants allows. There is no "deny".

| Access letter | Meaning for OSD | Meaning for MON |
|---|---|---|
| `r` | Read objects | Read cluster state |
| `w` | Write objects | Change cluster state |
| `x` | Call object class methods (RBD, RGW and locks need it) | Use `auth` commands |
| `*` | Everything, including admin commands | Everything |

CephFS adds flags to the MDS access: `p` allows changes to layouts and quotas, `s` allows snapshot creation and deletion. `root_squash` blocks changes made as user ID 0.

### Profiles

| Profile | Where | For |
|---|---|---|
| `rbd` | mon, mgr, osd | RBD clients. The mon profile also lets the client blocklist a dead lock owner |
| `rbd-read-only` | osd, mgr | Backup readers |
| `rbd-mirror` | mon | The mirror daemon |
| `simple-rados-client` | mon | librados applications with no RBD |
| `fs-client` | mon | CephFS clients |
| `rgw` | mon, mgr, osd | RGW daemon. cephadm uses it when the cluster requires Umbrella OSDs |
| `role-definer` | mon | An entity that manages `auth` only |
| `crash` (also mgr), `bootstrap-osd` and other `bootstrap-*` | mon | Deployment tools. Do not give them to people |

Use a profile where one exists. The profile is updated with the release, your hand-written list is not.

## Create a user

```bash
umask 077
CLIENT=client.vmhost
KEYRING=/etc/ceph/ceph.client.vmhost.keyring
ceph auth get-or-create "$CLIENT" \
  mon 'profile rbd' osd 'profile rbd pool=vms' mgr 'profile rbd pool=vms' -o "$KEYRING"
```

`get-or-create` is safe to repeat with the same capabilities. With different ones it changes nothing and fails:

Lab output (19.2.3)

```text
Error EINVAL: key for client.vmhost exists but cap mon does not match
```

To choose the cipher for one key, add `--key-type aes256k` to `ceph auth get-or-create` (19.2.6, 20.2.4 or later). Check client support first: see [Key rotation](key-rotation.md#move-to-aes256k).

## Practical examples

### Read-only monitoring

```bash
ceph auth get-or-create client.monitoring mon 'allow r' mgr 'allow r' \
  -o /etc/ceph/ceph.client.monitoring.keyring
ceph health --id monitoring
ceph osd set noout --id monitoring
```

Lab output (19.2.3)

```text
HEALTH_OK
Error EACCES: access denied
```

`ceph auth ls` and `ceph config-key ls` were denied too. Allowed: `status`, `osd df`, `config dump`. `config dump` can contain passwords that somebody stored in an option, so this key is still confidential.

### Operator and service account

A full administrator is `mon 'allow *' osd 'allow *' mds 'allow *' mgr 'allow *'`. Create a named one for each person or tool, so that you can revoke one without the others:

```bash
ceph auth get-or-create client.admin-alice \
  mon 'allow *' osd 'allow *' mds 'allow *' mgr 'allow *' \
  -o /root/ceph.client.admin-alice.keyring
```

For automation, allow only the commands it runs. This account can set and clear `noout` for host maintenance, and nothing else:

```bash
ceph auth get-or-create client.maintenance \
  mon 'allow r, allow command "osd set" with key=noout, allow command "osd unset" with key=noout' \
  -o /etc/ceph/ceph.client.maintenance.keyring
ceph osd set noout --id maintenance
ceph osd unset noout --id maintenance
ceph osd set pause --id maintenance
```

Lab output (19.2.3)

```text
noout is set
noout is unset
Error EACCES: access denied
```

### RBD client for one pool

With `profile rbd pool=vms`:

```bash
rbd ls vms --id vmhost
rbd ls other --id vmhost
```

Lab output (19.2.3)

```text
clone1
disk1
rbd: listing images failed: (1) Operation not permitted
```

The pool capability covers **every** namespace in the pool. `client.vmhost` could also list `vms/tenant-a`.

### RBD client for one namespace

```bash
rbd namespace create vms/tenant-a
ceph auth get-or-create client.tenant-a \
  mon 'profile rbd' \
  osd 'profile rbd pool=vms namespace=tenant-a' \
  mgr 'profile rbd pool=vms namespace=tenant-a' \
  -o /etc/ceph/ceph.client.tenant-a.keyring
rbd create --size 64M vms/tenant-a/vol3 --id tenant-a
rbd create --size 64M vms/vol3 --id tenant-a
```

Lab output (19.2.3)

```text
rbd: create error: (1) Operation not permitted
-1 librbd: Could not tell if vol3 already exists
```

The first create succeeds and prints nothing. The second, outside the namespace, is denied.

### Backup reader

```bash
ceph auth get-or-create client.backup \
  mon 'profile rbd' osd 'profile rbd-read-only pool=vms' \
  -o /etc/ceph/ceph.client.backup.keyring
```

`rbd info` and `rbd export` of an existing snapshot work. `rbd snap create` fails with `(1) Operation not permitted`. Something with write access must create the snapshot.

### librados application in one namespace

```bash
ceph auth get-or-create client.app \
  mon 'allow r' osd 'allow rw pool=raw namespace=app1' \
  -o /etc/ceph/ceph.client.app.keyring
```

`rados -p raw -N app1 put …` works. A put to the default namespace fails:

Lab output (19.2.3)

```text
error putting raw/o1: (1) Operation not permitted
```

### CephFS client for one directory

Use `ceph fs authorize`. It writes the `mon`, `mds` and `osd` capabilities together:

```bash
umask 077
ceph fs authorize cephfs client.webapp /web rw > /etc/ceph/ceph.client.webapp.keyring
```

In the lab, mounting `/` with this key was denied, mounting `/web` and writing there worked.

Two limits:

- The path limits metadata only. The OSD capability is `allow rw tag cephfs data=cephfs`, so a client that speaks RADOS directly can read all file data in the data pools. For tenants who do not trust each other, use subvolumes with an isolated namespace, or separate file systems. See [Subvolumes and quotas](../storage/cephfs/subvolumes-quotas.md).
- **Do not add a read-only path to a read-write client with a second `fs authorize`.** The command replaces the OSD capability with the one for the last path.

In the lab, `ceph fs authorize cephfs client.webapp /web rw` followed by `ceph fs authorize cephfs client.webapp /static r` changed the OSD capability from `allow rw` to `allow r tag cephfs data=cephfs`. The MDS capability still said `/web rw`, but every write failed with `Operation not permitted`. The function that merges the capabilities is identical in 19.2.8, 20.2.6 and 21.2.2. Give all paths in one command:

```bash
ceph fs authorize cephfs client.webapp2 /static r /web rw
```

Repair a client that already has the problem by restating all its capabilities:

```bash
ceph auth caps client.webapp \
  mds 'allow rw fsname=cephfs path=/web, allow r fsname=cephfs path=/static' \
  mon 'allow r fsname=cephfs' \
  osd 'allow rw tag cephfs data=cephfs'
```

### RGW daemon

cephadm creates and maintains the entity `client.rgw.*` for each daemon. Do not edit it. For comparison:

| Cluster state | Capabilities that cephadm sets |
|---|---|
| `require_osd_release` below `umbrella` | mon `allow *`, mgr `allow rw`, osd `allow rwx tag rgw *=*` |
| `require_osd_release` is `umbrella` | `profile rgw` for mon, mgr and osd |

The older set makes an RGW host as sensitive as a monitor host: the key has `mon 'allow *'`. Limit logins there.

### Ceph CSI

CSI needs separate provisioner and node entities. The exact capabilities change with the driver, so they are kept in one place: [Ceph CSI security](../kubernetes/ceph-csi/security.md).

## Change capabilities

> **STOP — CONFIRM**
> `ceph auth caps` **replaces** the full set. A daemon type that you leave out loses its access. If you leave out `mon`, the client cannot connect at all. Save the current entry first, and write all capabilities in the new command.

```bash
CLIENT=client.app
umask 077
ceph auth get "$CLIENT" -o "/root/$CLIENT.before"
ceph auth caps "$CLIENT" mon 'allow r' osd 'allow rw pool=raw namespace=app1, allow r pool=shared'
```

The command prints the key. Redirect its output if the terminal is recorded.

Connected clients get the new capabilities when they renew their tickets, not at once. Test with a new connection.

Undo:

```bash
CLIENT=client.app
ceph auth import -i "/root/$CLIENT.before"
```

## Distribute a keyring with cephadm

cephadm writes the keyring to all hosts that match a placement and updates the file when the key changes:

```bash
ceph orch host label add ceph-client-01 rbd-client
ceph orch client-keyring set client.vmhost label:rbd-client --mode 640 --owner 107:107
ceph orch client-keyring ls
```

The file is `/etc/ceph/ceph.client.vmhost.keyring`, with a `ceph.conf` beside it unless you add `--no-ceph-conf`. The default is mode `0600`, owner `0:0`. The documentation text gives `/etc/ceph/client.…` as the default path, but `mgr/cephadm/inventory.py` builds `/etc/ceph/ceph.ENTITY.keyring`. The documented `--path` option does not exist in 19.2.8, 20.2.6 or 21.2.2.

`ceph orch client-keyring rm client.vmhost` stops the management **and deletes the files on the hosts**.

For hosts outside cephadm, copy the file over SSH and set the owner and mode. Do not send keys by chat or e-mail.

## Delete a user

Deleting an entity cannot be undone unless you saved it. Clients that are connected keep working until their ticket expires, so a quiet hour after the deletion proves nothing.

1. Look for users of the entity. For RBD, check watchers of each image. For CephFS, list the sessions:

   ```bash
   rbd status vms/disk1
   ceph tell mds.cephfs:0 client ls
   ceph tell mon.ceph-mon-01 sessions
   ```

2. Save the entry.

   ```bash
   CLIENT=client.app
   umask 077
   ceph auth get "$CLIENT" -o "/root/$CLIENT.deleted"
   ```

3. > **STOP — CONFIRM**
   > Name the application owner who agreed. Confirm that the saved file is not empty.

   ```bash
   CLIENT=client.app
   ceph auth rm "$CLIENT"
   ```

4. Verify that the entity is gone, and that the keyring file is removed from all hosts.

   ```bash
   ceph auth get client.app
   ```

   Lab output (19.2.3)

   ```text
   Error ENOENT: failed to find client.app in keyring
   ```

To undo, run `ceph auth import -i` with the saved file. It restores the same key and capabilities.

## Audit for excess privilege

```bash
ceph auth ls --format json | python3 -c '
import json, sys
for e in json.load(sys.stdin)["auth_dump"]:
    caps = e["caps"]
    wide = [k for k, v in caps.items() if "allow *" in v]
    osd = caps.get("osd", "")
    unscoped = osd and not any(s in osd for s in ("pool=", "tag ", "allow *", "profile osd"))
    if e["entity"].startswith("client.") and (wide or unscoped):
        print(e["entity"], caps)'
```

Expected: `client.admin`, named administrators and, before Umbrella, `client.rgw.*`. Investigate everything else.

## Sources

- <https://docs.ceph.com/en/umbrella/rados/operations/user-management/>
- <https://docs.ceph.com/en/umbrella/cephfs/client-auth/>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
