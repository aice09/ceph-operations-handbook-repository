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

Related sections:

- [Cheatsheet: config and auth](../cheatsheets/config-and-auth.md) and [danger commands](../cheatsheets/danger-commands.md).
- [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md), which is CRITICAL.
- [Kubernetes security for ceph-csi](../kubernetes/ceph-csi/security.md).
- [Networking: msgr2 and encryption](../networking/msgr2-and-encryption.md).
