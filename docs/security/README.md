---
title: "Security index"
doc_type: index
classification: CAUTION
applies_to: "Squid 19.2.x (19.2.6+), Tentacle 20.2.x (20.2.4+), Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Security index

Security topics for a Ceph cluster: who can authenticate, how keys rotate, what is encrypted and how, how to harden the
deployment, and how to track CVEs. Start with the patch floor in [audit and CVE tracking](audit-and-cve-tracking.md) and
the [release support matrix](../releases/release-support-matrix.md). A cluster below the CephX fix needs the key
migration before any other security work counts.

| Page | What it covers |
|---|---|
| [CephX users and caps](cephx-users-and-caps.md) | Entity names, cap syntax, capability profiles for RBD, RGW, CephFS and daemons, creating and changing users. |
| [Key rotation](key-rotation.md) | `auth rotate`, pending keys, cephadm upgrade rotation, why `orch daemon rotate-key` is not available in 21.2.2. |
| [Encryption at rest](encryption-at-rest.md) | dm-crypt OSDs, RGW SSE-S3 and SSE-KMS, RBD client-side encryption, key storage and backups. |
| [Encryption in transit](encryption-in-transit.md) | msgr2 connection modes and their defaults, RGW TLS, dashboard TLS, certificate lifetime. |
| [Hardening](hardening.md) | Network segmentation, admin key distribution, pool deletion guard, dashboard roles and password policy, cephadm SSH key. |
| [RGW identity and policies](rgw-identity-and-policies.md) | Users and keys, accounts (Squid+), IAM API, STS and its CVE, bucket policies. |
| [Audit and CVE tracking](audit-and-cve-tracking.md) | Audit channel, the 2026 CVEs with their fixed releases, unverified items, a tracking table. |
| [Dashboard accounts](dashboard-accounts.md) | Dashboard users and roles, custom roles, password policy, lockout, audit, SSO. |
| [Authentication troubleshooting](auth-troubleshooting.md) | Error messages from CephX, RBD, RGW and the dashboard, with their causes and checks. |

## Which identity do I need?

Three systems keep their own identities. A CephX key does not log in to the dashboard, and a dashboard account has no
CephX key.

| Request | System | Page |
|---|---|---|
| Mount an RBD image or a CephFS file system | CephX | [CephX users and caps](cephx-users-and-caps.md) |
| Kubernetes needs storage | CephX, separate entities for the provisioner and the node plugin | [Ceph CSI security](../kubernetes/ceph-csi/security.md) |
| Look at the cluster in a browser | Dashboard account with a role such as `read-only` | [Dashboard accounts](dashboard-accounts.md) |
| An application writes objects with S3 | RGW user, with an access key and secret key | [RGW identity and policies](rgw-identity-and-policies.md) |
| A login fails, or a permission is denied | Any of the above | [Authentication troubleshooting](auth-troubleshooting.md) |

The OSDs never see an S3 user or a dashboard user. They see the CephX entity of the RGW daemon or the manager. If that
daemon entity loses its capabilities, every S3 user fails at once.

List each kind with `ceph auth ls` (prints keys), `ceph dashboard ac-user-show`, and `radosgw-admin user list`.

Related sections:

- [Cheatsheet: config and auth](../cheatsheets/config-and-auth.md) and [danger commands](../cheatsheets/danger-commands.md).
- [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md), which is CRITICAL.
- [Kubernetes security for ceph-csi](../kubernetes/ceph-csi/security.md).
- [Networking: msgr2 and encryption](../networking/msgr2-and-encryption.md).
