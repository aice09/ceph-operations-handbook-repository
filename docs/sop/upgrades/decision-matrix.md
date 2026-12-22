---
title: "Upgrade decision matrix"
doc_type: reference
classification: SAFE
applies_to: "all Ceph releases"
deployment: "any"
verified: "2026-12-22"
---

# Upgrade decision matrix

Y = supported. C = conditional, see the note. N = not supported. Targets are the latest patch of the series.

| From ↓ / To → | Quincy 17 | Reef 18 | Squid 19 | Tentacle 20 | Umbrella 21 | Older major |
|---|---|---|---|---|---|---|
| Nautilus 14 | N | N | N | N | N | N |
| Octopus 15 | C1 | N | N | N | N | N |
| Pacific 16 | C1 | C2 | N | N | N | N |
| Quincy 17 | Y | C2 | C2 | N | N | N |
| Reef 18 | — | Y | Y | Y | N | N |
| Squid 19 | — | — | Y | C3 | C4 | N |
| Tentacle 20 | — | — | — | Y | C4 | N |
| Umbrella 21 | — | — | — | — | Y | N |

| Note | Condition |
|---|---|
| C1 | No LevelDB in any mon or OSD store |
| C2 | No FileStore OSDs. FileStore is unsupported from Reef |
| C3 | From 19.2.6 or later the target **must** be 20.2.4 or later |
| C4 | All hosts x86-64-v3; Python 3.9+; upstream has not published an "Upgrading from" section for Umbrella yet ([detail](../../releases/upgrade-paths.md)) |
| All | `min_mon_release` and `require_osd_release` no more than two behind the target |

Quincy, Reef and older are end of life: use them only as stepping stones.

| Situation | Decision |
|---|---|
| Patch upgrade in the same series | Supported. Go to the latest patch |
| Release candidate or development build → stable of the same series | Not a production path. Rebuild |
| Stable → release candidate of the same series | Refused by cephadm |
| Earlier patch of the same series | Unsupported, not blocked ([detail](downgrade-limitations.md)) |
| Earlier major series | Impossible in place. New cluster and data migration |
| Three or more series ahead | Refused. Use an [intermediate hop](../../releases/upgrade-paths.md) |
| Distribution's Ceph packages → upstream container | An [adoption](../installation/adopt-legacy-cluster.md), then an upgrade |

## Official references

- <https://docs.ceph.com/en/latest/releases/>
- <https://docs.ceph.com/en/umbrella/cephadm/upgrade/>
- <https://docs.ceph.com/en/umbrella/rados/operations/require-osd-release/>
