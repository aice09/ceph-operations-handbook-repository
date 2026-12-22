---
title: "Upgrade paths"
doc_type: reference
classification: SAFE
applies_to: "all Ceph releases"
deployment: "any"
verified: "2026-12-22"
---

# Upgrade paths

Always go to the **latest patch** of each stop. Finish each hop completely
([validation](../sop/upgrades/post-upgrade-validation.md)) before the next, including `require_osd_release`.

```mermaid
flowchart LR
  J[Jewel 10.2.11] --> L[Luminous 12.2.13]
  L --> N[Nautilus 14.2.22]
  N --> P[Pacific 16.2.15]
  P --> R[Reef 18.2.8]
  R --> T[Tentacle 20.2.6]
  O[Octopus 15.2.17] --> Q[Quincy 17.2.9]
  Q --> S[Squid 19.2.8]
  S --> U[Umbrella 21.2.2]
  T --> U
  P --> Q
  R --> S
  S --> T
```

## Shortest documented route from each release

| From | Hops to a maintained release | Do before the first hop |
|---|---|---|
| Tentacle | Tentacle latest patch, or → Umbrella | CPU level check |
| Squid | → Tentacle, or → Umbrella | CPU level check for Umbrella |
| Reef | → Squid or → Tentacle | — |
| Quincy | → Squid | Convert FileStore OSDs |
| Pacific | → Quincy → Squid, or → Reef → Tentacle | Convert FileStore OSDs; no LevelDB |
| Octopus | → Quincy → Squid, or → Pacific → Reef → Tentacle | LevelDB must be gone before Quincy |
| Nautilus | → Pacific → Reef → Tentacle | Enable msgr2; FileStore gone before Reef |
| Mimic | → Nautilus → Pacific → Reef → Tentacle | — |
| Luminous | → Nautilus → Pacific → Reef → Tentacle | — |
| Jewel, Kraken | → Luminous → Nautilus → Pacific → Reef → Tentacle | Deploy ceph-mgr at Luminous |
| Hammer, Infernalis | → Jewel → Luminous → … | Hammer must be 0.94.4 or later |
| Older | → Firefly → Hammer → Jewel → … | Consider a new cluster and data migration |

The per-series "Upgrading from" sections name these source releases: Tentacle from Reef or Squid; Squid from Quincy or
Reef; Reef from Pacific or Quincy; Quincy from Octopus or Pacific; Pacific from Nautilus or Octopus; Octopus from Mimic
or Nautilus; Nautilus from Luminous or Mimic; Mimic from Luminous; Luminous from Jewel or Kraken.

> **UNVERIFIED** — the Umbrella release notes have no "Upgrading from" section as of 2026-12-22. Squid → Umbrella and
> Tentacle → Umbrella follow from the general policy (upgrades tested from the last two stable releases) and from
> cephadm's two-release check. Read the current Umbrella notes before you start.

## Old packages and images

End-of-life hops need their packages or images. cephadm can only take a cluster to 15.2.0 or later, so earlier hops use
the [package-based procedure](../sop/upgrades/package-based-upgrade.md). Confirm that every intermediate image or
repository is still available, and mirror it locally, **before** the first hop.

For four or more hops, compare the total risk with building a new cluster and
[migrating the data](../sop/upgrades/downgrade-limitations.md#moving-data-to-another-cluster).

See also the [decision matrix](../sop/upgrades/decision-matrix.md).

## Official references

- <https://docs.ceph.com/en/latest/releases/>
- <https://docs.ceph.com/en/latest/releases/tentacle/>
- <https://github.com/ceph/ceph/blob/v21.2.2/src/pybind/mgr/cephadm/upgrade.py>
