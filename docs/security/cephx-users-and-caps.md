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

## Admin keys

`client.admin` has full access. Keep it on the admin hosts only. On cephadm, the `_admin` host label makes cephadm
keep `/etc/ceph/ceph.conf` and `client.admin` keyring copies on those hosts (see
[host management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)). Do not add the label to application or
Kubernetes nodes. Distribution rules are in [hardening](hardening.md).

## Related

- [Key rotation](key-rotation.md), [hardening](hardening.md), [RGW identity and policies](rgw-identity-and-policies.md).
- Kubernetes users for CSI: [ceph-csi security](../kubernetes/ceph-csi/security.md).
- [Config and auth cheatsheet](../cheatsheets/config-and-auth.md).
