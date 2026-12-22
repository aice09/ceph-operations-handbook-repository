---
title: "Hardening a Ceph cluster: network, keys, pools, dashboard and orchestration"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x (19.2.6+), Tentacle 20.2.x (20.2.4+), Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Hardening a Ceph cluster: network, keys, pools, dashboard and orchestration

> **CAUTION** — several hardening settings change who can reach a service. Apply them in a maintenance window, with the
> old value written down, and check each client afterwards. Do not apply them to a cluster that still runs a release
> without the CephX fixes; see [audit and CVE tracking](audit-and-cve-tracking.md) first.

Hardening starts with the patch floor. CVE-2025-30156, CVE-2026-39944, CVE-2026-50152 and CVE-2026-54330 were fixed in
19.2.6 and 20.2.4; the Swift TempURL fix is in 19.2.8, 20.2.6 and 21.2.2. Upgrading does not finish the CephX fix: keys
must be migrated too ([key rotation](key-rotation.md), [CephX key migration](../sop/upgrades/cephx-key-migration.md)).

## 1. Network segmentation

- Separate the **public** network (clients and monitors) from the **cluster** network (OSD replication and heartbeats).
  Both are global options: `public_network` and `cluster_network`.
- Keep the monitors reachable only from the public network and the admin hosts. Put the cluster network on a VLAN with no
  route to user networks.
- Put the dashboard, Prometheus endpoints and RGW admin endpoints on a management network, not on the client network.
- Ports and firewall rules: [ports and firewall](../networking/ports-and-firewall.md). Network design:
  [network design](../networking/network-design.md).

## 2. Keys and admin access

- `client.admin` is full control. Keep its keyring on admin hosts only.
- On cephadm, the `_admin` host label makes cephadm keep `/etc/ceph/ceph.conf` and the `client.admin` keyring on those
  hosts. Label only the hosts you administer from. Do not label application, hypervisor or Kubernetes nodes.
- Give each application its own key with the narrowest profile that works ([CephX users and caps](cephx-users-and-caps.md)).
- Never give a client `mon allow r` without a reason on releases before the CVE-2026-50152 fix.
- Remove keys for decommissioned clients: `ceph auth ls` to find them, `ceph auth rm` after the owner confirms.

## 3. Pool deletion guard

`mon_allow_pool_delete` defaults to `false` in 21.2.2. The option controls whether monitors allow pools to be removed.
Leave it false. Set it to true only for the duration of a planned deletion, and set it back afterwards.

```bash
ceph config get mon mon_allow_pool_delete        # expect false
```

Pool-level protection: `ceph osd pool set <pool> nodelete 1` (the upstream page only describes the flag; see the
[pools cheatsheet](../cheatsheets/pools-crush.md)).

## 4. Authentication timing and global_id

- `auth_service_ticket_ttl` defaults to one hour in 21.2.2. Change it only under a written policy.
- `mon_warn_on_insecure_global_id_reclaim_allowed` defaults to `true`, so the cluster raises a health warning when
  insecure global_id reclaim is allowed. Read that warning before silencing it. The CVE index lists CVE-2021-20288 (unauthorized global_id reuse in CephX) as the related advisory.

## 5. Dashboard users, roles and password policy

Built-in dashboard roles (21.2.2): `administrator`, `read-only`, `block-manager`, `rgw-manager`, `cluster-manager`,
`pool-manager`, `cephfs-manager`. Give operators the narrowest role.

```bash
ceph dashboard ac-user-show
ceph dashboard ac-user-create alice -i /root/alice.pass read-only
ceph dashboard ac-user-set-password alice -i /root/alice-new.pass
ceph dashboard ac-user-delete bob
```

Create the password file with mode 600 and delete it after use. Do not pass passwords on the command line.

The password policy is on by default. It checks the minimum length and that the new password differs from the old one. The
other checks can be switched on or off:

```bash
ceph dashboard set-pwd-policy-enabled true
ceph dashboard set-pwd-policy-min-length 12
ceph dashboard set-pwd-policy-min-complexity 3
ceph dashboard set-pwd-policy-check-username-enabled true
ceph dashboard set-pwd-policy-check-sequential-chars-enabled true
ceph dashboard set-pwd-policy-check-repetitive-chars-enabled true
```

Use `set-pwd-policy-exclusion-list <word>[,...]` for words that must not appear in a password. The values above are
examples, not defaults.

Single sign-on is available with `ceph dashboard sso setup saml2 ...` or `oauth2`, and `ceph dashboard sso enable|disable|status`.
Read the [dashboard SSO section](https://docs.ceph.com/en/umbrella/mgr/dashboard/) before enabling it; the setup
arguments are long and specific to the identity provider.

## 6. cephadm SSH key

cephadm reaches every host with one SSH key pair. The private key is in the config-key store, which is why
CVE-2026-50152 mattered: it was readable with `mon allow r` on unpatched releases.

- `ceph cephadm get-pub-key` prints the public key to install on hosts.
- `ceph cephadm generate-key` creates a new pair; `ceph cephadm set-priv-key` and `set-pub-key` accept existing
  material. Do not paste keys into shells; use files with mode 600.
- `ceph cephadm clear-key` removes the private key. cephadm then loses access to every host. Treat it as an outage.
- Limit who can run `ceph cephadm` and `ceph orch`: these commands can start, stop and remove any daemon.

## 7. Modules and services

- Disable manager modules you do not use: `ceph mgr module disable <module>`. Each module is code that runs with
  manager privileges.
- Keep the dashboard on TLS ([encryption in transit](encryption-in-transit.md)).
- Keep RGW admin endpoints off the public network. The admin API needs admin caps on a user ([RGW identity and policies](rgw-identity-and-policies.md)).
- Limit `radosgw-admin` and the admin ops API to a named admin user.

## 8. Logging and secrets

- Cluster and audit logs record administrative commands. Ship them off the host ([logging](../monitoring/logging.md)).
- Do not enable debug levels that log request bodies or keys on production daemons.
- Command output from `ceph auth get`, `ceph auth dump-keys`, `ceph config-key get` and `radosgw-admin user info`
  contains secrets. Redact before sharing.

## 9. Verification checklist

| Check | Command or source | Expected |
|---|---|---|
| Release at or above the CVE floor | `ceph versions` | 19.2.8, 20.2.6 or 21.2.2 (not earlier patches) |
| Keys migrated | [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md) | Both `aes` and `aes256k` state checked |
| No broad caps | `ceph auth ls` | No `allow *` except `client.admin` |
| Pool deletion guard | `ceph config get mon mon_allow_pool_delete` | `false` |
| Admin label limited | `ceph orch host ls` | `_admin` only on admin hosts |
| Dashboard TLS | `ceph config get mgr mgr/dashboard/ssl` | Not `false` |
| Health warnings clean | `ceph health detail` | No `AUTH_` warnings |

## Related

- [CephX users and caps](cephx-users-and-caps.md), [key rotation](key-rotation.md), [encryption in transit](encryption-in-transit.md).
- [Audit and CVE tracking](audit-and-cve-tracking.md), [RGW identity and policies](rgw-identity-and-policies.md).
- [Config and auth cheatsheet](../cheatsheets/config-and-auth.md), [danger commands](../cheatsheets/danger-commands.md).
