---
title: "PG autoscaler and balancer"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (mon_target_pg_per_osd default changed in Umbrella)"
deployment: "any"
verified: "2026-12-23"
---

# PG autoscaler and balancer

> **CAUTION** — the autoscaler splits and merges PGs, which moves data. The balancer remaps PGs with `upmap` entries.
> Both are safe with a healthy cluster, but both add recovery traffic. Pin settings before an upgrade rather than
> letting the default change decide the PG count of your pools.

## What this page covers

Two mgr modules shape where data lands. The **PG autoscaler** chooses `pg_num` for each pool. The **balancer** adjusts
how PGs map to OSDs so that utilization is even. They interact: the autoscaler sets the number of PGs, and the balancer
spreads them.

## Applicable versions

- Autoscaler modes, `noautoscale`, `target_size_ratio`, `bulk`: all supported releases.
- **Umbrella 21.2.0 changed the default** `mon_target_pg_per_osd` from 100 to 200, and `mon_max_pg_per_osd` from 250 to
  500. The Umbrella release notes say existing pools may autoscale to more PGs after the upgrade. The 21.2.2 guide still
  states the old default of 100 in the PG section; the option definition in `src/common/options/mgr.yaml.in` says 200.
  Treat 200 as the current default.
- `pg_autoscale_during_upgrade` (Umbrella) paces PG splits during an upgrade. See [cephadm upgrade](../sop/upgrades/cephadm-upgrade.md).

## Autoscaler modes

Each pool has `pg_autoscale_mode` set to `on`, `warn` or `off`. The cluster default for new pools is
`osd_pool_default_pg_autoscale_mode`.

```bash
ceph osd pool autoscale-status
ceph osd pool get $POOL pg_autoscale_mode
ceph osd pool set $POOL pg_autoscale_mode warn
```

Illustrative output:

```text
POOL       SIZE   TARGET SIZE  RATE  RAW CAPACITY  RATIO  TARGET RATIO  EFFECTIVE RATIO  BIAS  PG_NUM  NEW PG_NUM  AUTOSCALE
rbd-fast   1.2T                  3.0      21.0T      0.1714          0.0000          1.0    128         256  on
cephfs_md  12.5G                 3.0      21.0T      0.0018          0.0000          4.0     32          32  warn
```

Use `warn` on a pool you are about to resize by hand, so the autoscaler reports a recommendation without acting.

To stop all autoscaling during a maintenance window, set the cluster-wide flag, and unset it afterwards:

```bash
ceph osd pool set noautoscale
ceph osd pool get noautoscale
ceph osd pool unset noautoscale
```

## Hints for the autoscaler

- `target_size_ratio` tells the autoscaler how much of the cluster a pool is expected to use. Ratios are relative to
  other pools with ratios set. Set them on the big pools and leave empty ones alone.
- `target_size_bytes` gives an absolute expected size. If both are set, the ratio wins.
- `bulk` marks a pool that will hold most data. The autoscaler starts it with more PGs.
- `pg_num_min` and `pg_num_max` bound the autoscaler.

```bash
ceph osd pool set $POOL target_size_ratio 0.4
ceph osd pool set $POOL bulk true
ceph osd pool set $POOL pg_num_min 64
```

## Target PGs per OSD

`mon_target_pg_per_osd` is the number of PG replicas the autoscaler aims for on each OSD. Default: 200 in Umbrella (see
above); 100 before. Upstream says a value of 200 to 250 suits most deployments, and more than 500 can cause heavy
peering traffic and RAM use.

```bash
ceph config get mon mon_target_pg_per_osd
ceph config set global mon_target_pg_per_osd 200
```

Pin the old value before upgrading to Umbrella if you do not want the PG count of existing pools to change:

```bash
ceph config set global mon_target_pg_per_osd 100
```

Remove the pin afterwards with `ceph config rm global mon_target_pg_per_osd` when you are ready for the new default.

> **UNVERIFIED** — the exact effect of `ceph config rm` on `mon_target_pg_per_osd` in a cluster that has both a global
> and a mon-section value. Check with `ceph config dump | grep target_pg` after the change.

## Balancer

The balancer runs in the mgr. The default mode is `upmap`, which writes explicit PG-to-OSD entries into the OSDMap.
These require Luminous or newer clients.

```bash
ceph balancer status
ceph balancer mode
ceph balancer eval
```

Modes from the 21.2.2 documentation:

| Mode | What it does | Client requirement |
|---|---|---|
| `upmap` | Adds per-PG remap entries. Default. | Luminous or newer |
| `crush-compat` | Changes compat weight-sets. Works with older clients, but weaker. | Any |
| `read` | Optimizes primary PGs for read load (uses `pg-upmap-primary`). | Reef or newer |
| `upmap-read` | `upmap` plus `read` together. | Reef or newer |

Balancing pauses while the cluster is degraded. Turn it off during a rolling restart so that it does not compete with
recovery:

```bash
ceph balancer off
ceph balancer on
```

The `upmap` mode also honours `mgr/balancer/upmap_max_deviation` and the schedule options
(`begin_time`, `end_time`, `begin_weekday`, `end_weekday`, `pool_ids`). Each is set with `ceph config set mgr`.

## Decision tree

```mermaid
flowchart TD
    A[PG count question] --> B{Maintenance or upgrade now}
    B -->|Yes| C[Set noautoscale or warn mode, then restore after]
    B -->|No| D{Pool size known}
    D -->|Yes| E[Set target_size_ratio or bulk]
    D -->|No| F[Leave on, review autoscale-status weekly]
    E --> G{Utilization uneven}
    F --> G
    G -->|Yes| H[Check balancer status, then eval]
    G -->|No| I[No action]
```

## Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/placement-groups/>
- <https://docs.ceph.com/en/umbrella/rados/operations/balancer/>
- <https://docs.ceph.com/en/umbrella/rados/operations/read-balancer/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/pool-pg-config-ref/>
- <https://docs.ceph.com/en/umbrella/releases/umbrella/>
