---
title: "Upgrades"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Upgrades

```mermaid
flowchart TD
  A[Pick the target] --> B{Path supported?}
  B -- no --> A
  B -- yes --> C[Pre-upgrade checks]
  C -- any gate fails --> F[Fix it first]
  F --> C
  C --> D{How is it deployed?}
  D -- cephadm --> E[cephadm upgrade]
  D -- packages --> G[Package-based upgrade]
  D -- Rook --> R[Follow the Rook upgrade guide]
  E --> H{Stuck or failed?}
  G --> H
  H -- yes --> I[Failure recovery]
  I --> H
  H -- no --> J[Migrate CephX keys]
  J --> K[Post-upgrade validation]
```

| Order | Page | Class |
|---|---|---|
| 1 | [Decision matrix](decision-matrix.md): is this path supported? | SAFE |
| 2 | [Pre-upgrade checks](pre-upgrade-checks.md): go / no-go | SAFE |
| 3a | [cephadm upgrade](cephadm-upgrade.md): patch, major, staggered | CAUTION |
| 3b | [Package-based upgrade](package-based-upgrade.md): per daemon type | CAUTION |
| 4 | [CephX key migration](cephx-key-migration.md): `aes` to `aes256k` | CRITICAL |
| 5 | [Post-upgrade validation](post-upgrade-validation.md) | CAUTION |
| — | [Failure recovery](upgrade-failure-recovery.md): stuck, interrupted, crashed | CRITICAL |
| — | [Downgrade limitations](downgrade-limitations.md): why there is no way back | SAFE |

Background: [compatibility](../../releases/upgrade-compatibility.md), [paths](../../releases/upgrade-paths.md),
[support matrix](../../releases/release-support-matrix.md). Kubernetes clients:
[ceph-csi compatibility](../../kubernetes/ceph-csi/compatibility.md).
