---
title: "Cheatsheet: cluster status and health"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Cheatsheet: cluster status and health

> **CAUTION** — every read command here is safe. `ceph health mute` changes state, so it is listed as CAUTION.
> Destructive commands are not in this sheet; see [danger commands](danger-commands.md).

Read this with the [health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/) reference and the
[runbook index](../runbooks/README.md). `HEALTH_OK` alone does not authorise maintenance; check the
[pre-maintenance script](../../scripts/pre-maintenance-check.sh) output as well.

## Status and health

| Command | What it does | Class |
|---|---|---|
| `ceph -s` / `ceph status` | Cluster summary: mon quorum, mgr, OSD up/in, PG states, I/O rates. | SAFE |
| `ceph -w` | Follow the cluster log live (Ctrl-C to stop). | SAFE |
| `ceph health` | One-line health status. | SAFE |
| `ceph health detail` | Every active health check with its message and affected daemons. | SAFE |
| `ceph health mute <code> [ttl] [--sticky]` | Silence one health check for a time or until it clears. Hides a problem from alerting; record why. | CAUTION |
| `ceph health unmute [code]` | Remove a mute. | CAUTION |
| `ceph versions` | Running version of every daemon type. Use it to confirm an upgrade finished. | SAFE |
| `ceph log last [num] [level] [channel]` | Last cluster log lines. `level` is one of `debug, info, sec, warn, error`. | SAFE |

## Monitors and quorum

| Command | What it does | Class |
|---|---|---|
| `ceph mon stat` | Monitor summary and quorum members. | SAFE |
| `ceph quorum_status` | Full JSON quorum report: leader, quorum names, monmap. | SAFE |
| `ceph time-sync-status` | Clock skew as seen by each monitor (see `CephMonClockSkew`). | SAFE |
| `ceph mon ok-to-stop <id> [<id>...]` | Would stopping these monitors break quorum? Check only. | SAFE |
| `ceph mon ok-to-rm <id>` | Would removing this monitor break quorum? Check only. | SAFE |

## OSDs

| Command | What it does | Class |
|---|---|---|
| `ceph osd stat` | Count of OSDs up and in. | SAFE |
| `ceph osd tree [up\|down\|in\|out\|destroyed]` | CRUSH hierarchy with status, weight and reweight. | SAFE |
| `ceph osd df [tree]` | Per-OSD usage, PG count and variance. | SAFE |
| `ceph osd perf` | Per-OSD commit and apply latency. | SAFE |
| `ceph osd utilization` | Basic PG distribution statistics. | SAFE |
| `ceph osd blocked-by` | OSDs that block peering of other OSDs. | SAFE |
| `ceph osd ok-to-stop <id> [<id>...]` | Would stopping these OSDs make PGs unavailable? Check only. | SAFE |
| `ceph osd safe-to-destroy <id> [<id>...]` | Are these OSDs free of data, so they can be destroyed? Check only. | SAFE |
| `ceph osd find <id>` | Host and CRUSH location of one OSD. | SAFE |
| `ceph osd metadata [id]` | Device, host and version metadata. | SAFE |
| `ceph osd map <pool> <object> [nspace]` | PG and acting set an object maps to. Does not touch data. | SAFE |

## Placement groups

| Command | What it does | Class |
|---|---|---|
| `ceph pg stat` | PG state summary. | SAFE |
| `ceph pg dump_stuck [inactive\|unclean\|stale\|undersized\|degraded]` | PGs stuck in a state. Start here for inactive PGs. | SAFE |
| `ceph pg ls [pool] [state]` | Lists PGs, optionally filtered by state. | SAFE |
| `ceph pg ls-by-pool <pool> [state]` | PGs of one pool. | SAFE |
| `ceph pg ls-by-osd <id> [pool] [state]` | PGs that have one OSD in their set. | SAFE |
| `ceph pg <pgid> query` | Full peering and recovery state of one PG. | SAFE |
| `ceph pg <pgid> mark_unfound_lost revert\|delete` | Gives up on unfound objects. Data-loss command; see [danger commands](danger-commands.md). | CRITICAL |

`ceph pg <pgid> query` and `mark_unfound_lost` are not in the monitor or manager command tables. They are documented in
[monitoring OSDs and PGs](https://docs.ceph.com/en/umbrella/rados/operations/monitoring-osd-pg/) and
[troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/).
The `mark_unfound_lost` row is listed only so you recognise it; do not run it from this sheet.

## Capacity

| Command | What it does | Class |
|---|---|---|
| `ceph df` | Raw and per-pool usage. | SAFE |
| `ceph df detail` | Adds quota and compression columns. | SAFE |
| `ceph osd pool stats [pool]` | Client and recovery I/O per pool. | SAFE |
| `ceph osd pool autoscale-status` | PG autoscaler targets per pool. | SAFE |

## Lab output from a healthy cluster

These blocks were captured on a three-OSD lab cluster (19.2.3) with all PGs clean. Use them to recognise normal
output; the numbers mean nothing on your cluster.

```bash
ceph --connect-timeout 10 -s
```

Lab output (19.2.3)

```text
  cluster:
    id:     f1eee601-5959-4891-b4d7-a0b80f1ef32d
    health: HEALTH_OK

  services:
    mon: 1 daemons, quorum lab1 (age 13m)
    mgr: x(active, since 2m)
    mds: 1/1 daemons up
    osd: 3 osds: 3 up (since 12m), 3 in (since 12m)
    rgw: 1 daemon active (1 hosts, 1 zones)

  data:
    volumes: 1/1 healthy
    pools:   12 pools, 244 pgs
    objects: 733 objects, 1.8 GiB
    usage:   5.7 GiB used, 24 GiB / 30 GiB avail
    pgs:     244 active+clean
```

```bash
ceph osd stat
ceph mgr stat
```

Lab output (19.2.3), from `ceph osd stat` and `ceph mgr stat`

```text
3 osds: 3 up (since 12m), 3 in (since 12m); epoch: e121
```

```text
{
    "epoch": 39,
    "available": true,
    "active_name": "x",
    "num_standby": 0
}
```

`num_standby: 0` is a finding: a manager failure would stop the dashboard, the metrics and the orchestrator.

```bash
ceph osd tree
```

Lab output (19.2.3)

```text
ID  CLASS  WEIGHT   TYPE NAME      STATUS  REWEIGHT  PRI-AFF
-1         0.02939  root default
-3         0.02939      host vm
 0    hdd  0.00980          osd.0      up   1.00000  1.00000
 1    hdd  0.00980          osd.1      up   1.00000  1.00000
 2    hdd  0.00980          osd.2      up   1.00000  1.00000
```

```bash
ceph df
ceph osd df tree
ceph osd dump | grep ratio
```

Lab output (19.2.3), `osd df tree` shortened to one OSD

```text
ID  CLASS  WEIGHT   REWEIGHT  SIZE    RAW USE  DATA     OMAP     META     AVAIL    %USE   VAR   PGS  STATUS  TYPE NAME
-1         0.02939         -  30 GiB  5.7 GiB  5.5 GiB    3 KiB  168 MiB   24 GiB  19.00  1.00    -          root default
-3         0.02939         -  30 GiB  5.7 GiB  5.5 GiB    3 KiB  168 MiB   24 GiB  19.00  1.00    -              host vm
 0    hdd  0.00980   1.00000  10 GiB  1.9 GiB  1.8 GiB    1 KiB   56 MiB  8.1 GiB  19.00  1.00  244      up          osd.0
MIN/MAX VAR: 1.00/1.00  STDDEV: 0
```

Lab output (19.2.3), from `ceph osd dump | grep ratio`

```text
full_ratio 0.95
backfillfull_ratio 0.9
nearfull_ratio 0.85
```

```bash
ceph pg stat
```

Lab output (19.2.3)

```text
244 pgs: 244 active+clean; 1.8 GiB data, 5.7 GiB used, 24 GiB / 30 GiB avail
```

A muted check still shows in the output, and the status turns to `HEALTH_OK`. A script that compares only the first word
misses the mute. Always read the text in the brackets.

```bash
ceph osd set noout
ceph health detail
ceph health mute OSDMAP_FLAGS 10m
ceph health
ceph health unmute OSDMAP_FLAGS
ceph osd unset noout
```

Lab output (19.2.3), from `ceph health detail`

```text
HEALTH_WARN noout flag(s) set
[WRN] OSDMAP_FLAGS: noout flag(s) set
```

Lab output (19.2.3), from `ceph health`

```text
HEALTH_OK (muted: OSDMAP_FLAGS(9m))
```

## Example health read

Run these in order, not as a single loop:

```bash
ceph -s
ceph health detail
ceph osd tree down
ceph pg dump_stuck inactive
```

Illustrative output (`ceph health detail`, shaped after the upstream docs; values are made up):

```text
HEALTH_WARN 1 osds down; Degraded data redundancy: 12/3000 objects degraded (0.400%), 3 pgs degraded
[WRN] OSD_DOWN: 1 osds down
    osd.7 (root=default,host=ceph-osd-02) is down
[WRN] PG_DEGRADED: Degraded data redundancy: 12/3000 objects degraded (0.400%), 3 pgs degraded
    pg 2.1f is active+undersized+degraded, acting [3,11]
```

Next steps for the output above: [OSD down runbook](../runbooks/osd-down.md) and
[degraded recovery runbook](../runbooks/degraded-recovery.md).

## Related

- [OSD and PG commands](osd-pg.md), [config and auth](config-and-auth.md).
- Capacity and health reports: [capacity report](../../scripts/capacity-report.sh) and
  [cluster health](../../scripts/cluster-health.sh).
- Upstream: [monitoring](https://docs.ceph.com/en/umbrella/rados/operations/monitoring/).
