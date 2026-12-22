---
title: "Capacity planning: full ratios, raw versus usable space, and growth"
doc_type: guide
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (ratio defaults from the 21.2.2 option definitions)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Capacity planning: full ratios, raw versus usable space, and growth

> **SAFE** — planning reference and read-only checks. Changing a full ratio is covered in the STOP block below.

## The fullness thresholds

Ceph raises health warnings and blocks writes at fixed fill levels. The defaults in the 21.2.2 option definitions:

| Option | Default | What happens at this level |
|---|---|---|
| `mon_osd_nearfull_ratio` | 0.85 | `OSD_NEARFULL` warning. Alert `CephOSDNearFull`. |
| `mon_osd_backfillfull_ratio` | 0.90 | The OSD refuses backfill. `OSD_BACKFILLFULL`. |
| `mon_osd_full_ratio` | 0.95 | The OSD is full. Writes are blocked. `OSD_FULL`. |
| `osd_failsafe_full_ratio` | 0.97 | Last-resort limit inside the OSD. |

```mermaid
flowchart LR
    A[Below 85 percent] -->|normal| OK[No warning]
    B[85 percent] --> N[NEARFULL warning]
    C[90 percent] --> BF[BACKFILLFULL: no backfill to this OSD]
    D[95 percent] --> F[FULL: writes blocked]
    E[97 percent] --> FS[Failsafe: OSD stops accepting writes]
    A --> B --> C --> D --> E
```

Read the current ratios on your cluster before you plan with them. The `osd dump` output shows them:

```bash
ceph osd dump | grep -E "full_ratio|nearfull_ratio|backfillfull_ratio"
ceph config get mon mon_osd_full_ratio
```

**STOP — CONFIRM** — do not raise `mon_osd_full_ratio` or `mon_osd_backfillfull_ratio` to clear a warning. A higher
ratio leaves the OSD less room to recover, and a full OSD can stop the cluster. Add capacity, free space or rebalance
first. Any ratio change needs the owner's approval and a written rollback value. The cluster flags and ratio commands
are in [OSD and PG cheatsheet](../cheatsheets/osd-pg.md).

## Raw versus usable space

Raw capacity is the sum of all device capacity. Usable capacity is what a pool can store, after redundancy.

- **Replicated pool** with size `N`: each object is stored `N` times, so usable is about raw divided by `N`.
- **Erasure-coded pool** with `k` data chunks and `m` coding chunks: usable is about raw multiplied by `k / (k + m)`.

Examples, before fullness thresholds are applied:

| Layout | Raw | Usable (approximate) |
|---|---|---|
| Replicated, size 3 | 300 TiB | 100 TiB |
| EC `k=4`, `m=2` | 300 TiB | 200 TiB |
| EC `k=8`, `m=3` | 300 TiB | about 218 TiB |

Plan usable capacity at the nearfull ratio, not at 100 percent. For a size 3 pool on 300 TiB raw with the 0.85
nearfull threshold, the planning ceiling is about 85 TiB of usable data, not 100 TiB. Use the figure with the most
headroom you can afford.

Also reserve room for a host failure. After one host is lost, its data must be rebuilt on the remaining OSDs, so the
remaining devices need room for the rebuild. The `capacity-report.sh` script in this repository answers that question
(see below).

## Growth and time to full

Track raw used and per-pool percent used over time. The alert `CephPoolGrowthWarning` predicts a pool will reach 95
percent in five days from a two-day trend (see [alerts](alerts.md)). Use the metric names in
[metrics guide](metrics-guide.md): `ceph_cluster_total_used_bytes`, `ceph_cluster_total_bytes`, `ceph_pool_percent_used`.

A simple time-to-full estimate:

```text
days_to_nearfull = (nearfull_capacity_bytes - used_bytes) / (growth_bytes_per_day)
```

Use a 30-day average growth rate, not a single day, and add the expected growth of new projects.

## Read-only checks in this repository

Two scripts in `scripts/` report the state. Both are read-only and only call read commands.

| Script | Purpose | Exit codes (from the script header) |
|---|---|---|
| `scripts/capacity-report.sh` | Raw and per-pool capacity, the fullest OSDs, imbalance, and whether the largest host could fail. | 0 fine; 1 nearfull or no room for a host failure; 2 backfillfull or full; 3 could not check. |
| `scripts/cluster-health.sh` | Overall health summary for the cluster. | See the script header. |

```bash
scripts/capacity-report.sh
scripts/cluster-health.sh
```

Run them from a host with the admin keyring, as described in [cluster status](../cheatsheets/cluster-status.md).

## Planning checklist

- Keep usable data below the nearfull ratio on every pool, after one host failure.
- Know the time to full with a 30-day growth rate.
- Keep the PG count per OSD under the limit in [alerts](alerts.md) (`CephPGsHighPerOSD`).
- Keep memory for each OSD at or above `osd_memory_target` (default 4 GiB; see [performance tuning](performance-tuning.md)).
- Record the decision and the review date in the change log.

## Related

- [Alerts](alerts.md) for the capacity and pool rules.
- [Benchmarking](benchmarking.md) for test-pool sizing.
- [Pools and CRUSH cheatsheet](../cheatsheets/pools-crush.md) for erasure-code profiles.
