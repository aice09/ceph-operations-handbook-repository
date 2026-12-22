---
title: "Cheatsheets index"
doc_type: index
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Cheatsheets index

Dense tables of commands for day-to-day work. Every row has a class:

- **SAFE**: read only.
- **CAUTION**: changes state and can be reversed; check the impact first.
- **CRITICAL**: can delete data or cause an outage. The main sheets leave them out and point to
  [danger commands](danger-commands.md), which has the impact and a safer alternative. The [rados](rados.md) and
  [ceph-volume](ceph-volume.md) sheets list the few CRITICAL commands their task needs, each behind a STOP block.

Sources: the monitor and manager command tables (`src/mon/MonCommands.h`, `src/mgr/MgrCommands.h`), the orchestrator
and cephadm modules under `src/pybind/mgr/`, and the `doc/man/8/` pages for `rbd`, `rados` and `radosgw-admin`.
Commands that are only documented (not in those tables) say so in the page.

| Page | What it covers | Highest class |
|---|---|---|
| [Cluster status](cluster-status.md) | `ceph -s`, health, quorum, OSD and PG status, capacity reads. | CAUTION |
| [OSD and PG operations](osd-pg.md) | Cluster flags, OSD in/out/weight, safety checks, scrubs and recovery priority, upmap. | CAUTION |
| [Pools and CRUSH](pools-crush.md) | Pool create and set, quotas, applications, CRUSH rules, erasure-code profiles. | CAUTION |
| [RBD](rbd.md) | Images, snapshots, trash, mapping, mirroring, RBD client caps. | CAUTION |
| [CephFS](cephfs.md) | Filesystem settings, `fs authorize`, subvolumes, snapshots. | CAUTION |
| [RGW](rgw.md) | `radosgw-admin` users, keys, buckets, quotas, sync status, accounts. | CAUTION |
| [cephadm and orchestrator](cephadm-orch.md) | `ceph orch` status, hosts, services, daemons, upgrades, cephadm SSH key. | CAUTION |
| [Config and auth](config-and-auth.md) | Central config, runtime debug levels, cluster log, CephX entities, config-key. | CAUTION |
| [rados](rados.md) | Object commands, pool usage, inconsistent PGs and benchmarks. | CRITICAL |
| [ceph-volume](ceph-volume.md) | Disk inventory, OSD create and activate, DB and WAL moves, zap, BlueStore tools. | CRITICAL |
| [Danger commands](danger-commands.md) | Destructive commands, their impact, safer alternatives. | CRITICAL |

Related: [security](../security/README.md) for CephX, keys and hardening; [monitoring](../monitoring/README.md) for
metrics, alerts and tuning; [runbooks](../runbooks/README.md) for symptom-driven work; [SOPs](../sop/README.md) for
procedures with gates.
