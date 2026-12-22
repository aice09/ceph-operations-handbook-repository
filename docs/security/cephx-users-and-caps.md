---
title: "CephX users and capability profiles"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# CephX users and capability profiles

> **CAUTION** — changing caps or deleting a user changes what clients can do at their next connection. Test the new caps
> on a non-production client first. Deleting a `client.admin`-equivalent key is not recoverable without another admin key.

CephX is the authentication and authorization system for every Ceph daemon and client. A user has a key and a set of
caps (capabilities) for each daemon type. This page covers how to choose caps; the procedure for rotating keys is in
[key rotation](key-rotation.md), and the cipher migration is in the [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md).

Upstream: [user management](https://docs.ceph.com/en/umbrella/rados/operations/user-management/) and
[CephX configuration](https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/).

## Entity names

Entities are `TYPE.ID`: `client.admin`, `client.webapp`, `osd.12`, `mon.`, `mgr.ceph-mon-01`. Command-line tools accept
`--id webapp` or `--name client.webapp`. Use the full `TYPE.ID` form in scripts.

## Cap syntax

Caps are given per daemon type as quoted strings: `mon 'allow r'`, `osd 'allow rw pool=rbd-prod'`,
`mds 'allow rw path=/bar'`, `mgr 'allow r'`. The auth subsystem has its own `auth` cap; the
[user-management page](https://docs.ceph.com/en/umbrella/rados/operations/user-management/#authorization-capabilities)
defines every form.

| Daemon | Common grants | Notes |
|---|---|---|
| `mon` | `allow r`, `allow rw`, `allow *`, `profile <name>` | `allow *` gives monitor-wide control, including `auth` commands. Avoid it for applications. |
| `osd` | `allow r`, `allow rw`, `allow *`, `allow class-read`, `pool=<name>`, `namespace=<name>`, `profile <name>` | Scope to pools. `allow *` reads and writes every pool. |
| `mds` | `allow rw`, `allow rw path=/<dir>` | Path restriction works only for MDS caps. |
| `mgr` | `allow r`, `allow rw`, `profile <name>`, `pool=`, `namespace=` | The RBD profile accepts `pool` and `namespace` as keyword arguments. |

## Capability profiles (21.2.2)

The profiles below are listed in the upstream user-management page and in the 21.2.2 source tree. Use a profile when
one exists. It is maintained with the daemons and it stays least-privilege across releases.

| Profile | Daemon types | Grants |
|---|---|---|
| `profile rbd` | mon, osd, mgr | RBD image read and write in the named pool. The monitor form includes permission to blocklist other RBD clients. |
| `profile rbd-read-only` | osd, mgr | Read-only RBD access. |
| `profile rbd-mirror` | mon | Mirroring daemon permissions and mirror secrets in config-key. |
| `profile rbd-mirror-peer` | **UNVERIFIED** daemon types | Remote peer user in the [mirroring guide](https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/) example: `mon 'profile rbd-mirror-peer' osd 'profile rbd'`. |
| `profile rgw` | mgr, mon, osd | Object gateway: creates and tunes its pools, reads maps, reads `rgw/` config-key entries. OSD access is limited to pools tagged `rgw`. |
| `profile fs-client` | mon | CephFS client (the `fs authorize` path uses it). |
| `profile simple-rados-client` | mon | Read-only monitor, OSD and PG data for direct librados applications. |
| `profile simple-rados-client-with-blocklist` | mon | As above, plus blocklist entries for HA applications. |
| `profile osd`, `profile mds` | mon | Daemon-to-monitor identity. Do not give these to applications. |
| `profile bootstrap-osd`, `bootstrap-mds`, `bootstrap-rbd`, `bootstrap-rbd-mirror` | mon | Deployment tools creating keys for new daemons. Treat as admin-equivalent while they exist. |

Check the current profile list against the upstream page for your release. The `rbd-mirror-peer` row is
**UNVERIFIED**: it appears only in the mirroring guide's example, not in the monitor command tables.

## Creating users

Use `get-or-create` so the command is safe to run twice. It returns the existing key when the entity exists, and it
does not change caps (command help).

```bash
ceph auth get-or-create client.webapp \
  mon 'profile rbd' \
  osd 'profile rbd pool=rbd-prod' \
  -o /etc/ceph/ceph.client.webapp.keyring
chmod 600 /etc/ceph/ceph.client.webapp.keyring
```

For CephFS, prefer `fs authorize`, which writes the right caps for the path:

```bash
ceph fs authorize cephfs client.webapp /app rw
ceph auth get client.webapp
```

The same caps again change nothing. With different caps, `get-or-create` fails and does not change the entity (lab run,
19.2.3; the command was `ceph auth get-or-create client.vmhost mon 'profile rbd' osd 'profile rbd pool=vms' -o …`
with a different `mon` cap on the existing entity):

Lab output (19.2.3)

```text
Error EINVAL: key for client.vmhost exists but cap mon does not match
```

To choose the cipher for one key, add `--key-type aes256k` to `ceph auth get-or-create` (19.2.6, 20.2.4 or later). Check
client support first, see [key rotation](key-rotation.md) and the [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md).

For a manually deployed object gateway (cephadm creates the gateway key itself):

```bash
ceph auth get-or-create client.rgw.photos \
  mon 'profile rgw' \
  osd 'profile rgw' \
  mgr 'profile rgw' \
  -o /var/lib/ceph/radosgw/ceph-rgw.photos/keyring
```

**UNVERIFIED** — the `profile rgw` grants come from the user-management page. The sources in this snapshot do not
contain an RGW installation procedure that shows these exact caps, so check the gateway deployment page for your
release before using them.

## Changing caps

`ceph auth caps` replaces the full cap set. Any cap you omit is removed.

```bash
ceph auth get client.webapp                       # record the current caps first
ceph auth caps client.webapp \
  mon 'profile rbd' \
  osd 'profile rbd pool=rbd-prod'
```

Keep the output of `ceph auth get` in the change record. Restoring means running `ceph auth caps` with the saved
values.

## Auditing who can do what

- `ceph auth ls` lists every entity with its caps. It prints keys; do not paste it into tickets.
- Search for dangerous caps: `ceph auth ls | grep -E "allow \*|mon 'allow r'"`. Each hit needs a written reason.
- Check the audit channel for `auth` commands; see [audit and CVE tracking](audit-and-cve-tracking.md).
- CVE-2026-50152: any entity with `mon allow r` could read the monitor config-key store on releases before
  19.2.6, 20.2.4 and 21.2.0. Treat `mon allow r` as sensitive until the cluster runs a fixed release.

## Worked examples

Each example was run on a 19.2.3 lab cluster, including the denied operation. The output blocks are captured from
that run. The lab cluster is gone; the commands are the ones that produced the output.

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

`ceph auth ls` and `ceph config-key ls` were denied too. Allowed: `status`, `osd df`, `config dump`. `config dump` can
contain passwords that somebody stored in an option, so this key is still confidential.

### Maintenance account for `noout` only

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

In the lab, mounting `/` with this key was denied, mounting `/web` and writing there worked. **UNVERIFIED** — this result
has no captured output in the handbook; repeat it on a test file system before you rely on it.

Two limits:

- The path limits metadata only. The OSD capability is `allow rw tag cephfs data=cephfs`, so a client that speaks RADOS
  directly can read all file data in the data pools. For tenants who do not trust each other, use subvolumes with an
  isolated namespace, or separate file systems. See [subvolumes and quotas](../storage/cephfs/subvolumes.md).
- **Do not add a read-only path to a read-write client with a second `fs authorize`.** In the lab the second call replaced
  the OSD capability with the one for the last path. Give all paths in one command:
  `ceph fs authorize cephfs client.webapp2 /static r /web rw`.

### Delete a user

Deleting an entity cannot be undone unless you saved it. Clients that are connected keep working until their ticket
expires, so a quiet hour after the deletion proves nothing. Check for users first: for RBD, `rbd status` on each image;
for CephFS, `ceph tell mds.cephfs:0 client ls`; for monitors, `ceph tell mon.ceph-mon-01 sessions`.

```bash
CLIENT=client.app
umask 077
ceph auth get "$CLIENT" -o "/root/$CLIENT.deleted"
```

> **STOP — CONFIRM**
> Name the application owner who agreed to the deletion. Confirm that the saved file is not empty.

```bash
ceph auth rm "$CLIENT"
ceph auth get client.app
```

Lab output (19.2.3)

```text
Error ENOENT: failed to find client.app in keyring
```

To undo, run `ceph auth import -i` with the saved file. It restores the same key and capabilities.

## Admin keys

`client.admin` has full access. Keep it on the admin hosts only. On cephadm, the `_admin` host label makes cephadm
keep `/etc/ceph/ceph.conf` and `client.admin` keyring copies on those hosts (see
[host management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)). Do not add the label to application or
Kubernetes nodes. Distribution rules are in [hardening](hardening.md).

## Related

- [Key rotation](key-rotation.md), [hardening](hardening.md), [RGW identity and policies](rgw-identity-and-policies.md).
- Kubernetes users for CSI: [ceph-csi security](../kubernetes/ceph-csi/security.md).
- [Config and auth cheatsheet](../cheatsheets/config-and-auth.md).
