---
title: "Security: accounts, keys and capabilities"
doc_type: index
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Security: accounts, keys and capabilities

Ceph has three separate identity systems. A user in one of them does not exist in the others. Start with [Identities](identities.md) if you are not sure which one a request is about.

| Page | Use it when |
|---|---|
| [Identities](identities.md) | You need to know whether "a Ceph user" means CephX, dashboard or RGW |
| [CephX users](cephx-users.md) | You create, restrict, change or delete a `client.*` entity |
| [Key rotation](key-rotation.md) | A key leaked, a person left, or you move to `aes256k` |
| [Dashboard accounts](dashboard-accounts.md) | You manage dashboard logins, roles, password policy, lockout or SSO |
| [RGW credentials](rgw-credentials.md) | You manage S3 users, access keys, quotas or admin caps |
| [Authentication troubleshooting](auth-troubleshooting.md) | A client reports `permission denied`, `EACCES`, `403` or hangs |

## Rules for this cluster

1. Never give an application `client.admin`. Create one entity for each application and environment.
2. Restrict the OSD capability to a pool, and to a RADOS namespace where the client supports it.
3. Treat every command that prints a key as a secret leak: `ceph auth get`, `auth ls`, `auth caps`, `auth export`, `radosgw-admin user info`. Do not paste their output into tickets.
4. Keep `/etc/ceph/ceph.client.admin.keyring` only on hosts with the `_admin` label.
5. Rotate on a schedule and when a person with access leaves. See [Key rotation](key-rotation.md).

## Fixed vulnerabilities that change what a capability means

| CVE | Effect before the fix | Fixed in |
|---|---|---|
| CVE-2025-30156 | Weakness in the `aes` CephX key type. The `aes256k` key type replaces it | 19.2.6, 20.2.4, 21.2.0 |
| CVE-2026-50152 | Any entity with `mon 'allow r'` could read the `config-key` store, which holds secrets | 19.2.6, 20.2.4 |
| CVE-2026-39944 | RGW STS session tokens | 19.2.6, 20.2.4 |
| CVE-2026-54330 | RGW presigned PUT with extra `x-amz-` headers | 19.2.6, 20.2.4 |

On an older release, a "read-only monitoring" key is not harmless. Upgrade first, then rotate what the store contained.

## Related pages

- [CephX key migration to aes256k](../sop/upgrades/cephx-key-migration.md)
- [Auth cheatsheet](../cheatsheets/auth.md)
- [Authentication failure runbook](../runbooks/auth-failure.md)
- [Ceph CSI security](../kubernetes/ceph-csi/security.md)
- [Firewall and DNS](../networking/firewall-dns.md)

## Sources

- <https://docs.ceph.com/en/umbrella/rados/operations/user-management/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/>
