---
title: "Health and status cheatsheet"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Health and status cheatsheet

Everything here reads, except muting and archiving. Start at the top and stop when you have the answer.

## Is the cluster healthy?

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph -s` | Summary of health, services, data and I/O | SAFE | mon r, mgr r | all | Hangs without quorum. Use `--connect-timeout 10` |
| `ceph health detail` | Every active check with the affected daemons | SAFE | mon r | all | Muted checks are listed, but do not change the status |
| `ceph -w` | Summary, then the cluster log as it grows | SAFE | mon r | all | Runs until you stop it |
| `ceph log last 50 warn cluster` | Recent warnings | SAFE | mon r | all | The monitors keep a limited number of lines |
| `ceph healthcheck history ls` | Checks seen earlier, with count and time | SAFE | mgr r | all | Needs the `prometheus` module |
| `ceph progress` | Recovery and autoscaler events | SAFE | mgr r | all | Estimates, not promises |

```bash
ceph --connect-timeout 10 -s
ceph health detail
ceph log last 50 warn cluster
ceph progress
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

## Which daemons run, and which version?

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph versions` | Number of daemons for each version | SAFE | mon r | all | More than one entry is normal only during an upgrade |
| `ceph mon stat`, `ceph quorum_status` | Quorum members and leader | SAFE | mon r | all | Without quorum, use `ceph daemon mon.NAME mon_status` on the host |
| `ceph mgr stat` | Active manager and standbys | SAFE | mon r | all | |
| `ceph mds stat`, `ceph fs status` | MDS ranks and standbys | SAFE | mon r, mgr r | all | |
| `ceph osd stat` | OSDs up and in | SAFE | mon r | all | |
| `ceph time-sync-status` | Clock difference of the monitors | SAFE | mon r | all | Covers monitors only |
| `ceph features` | Feature release of daemons and clients | SAFE | mon r | all | Kernel clients show the feature level, not the kernel version |
| `ceph node ls` | Daemons by host | SAFE | mon r | all | |

```bash
ceph versions
ceph quorum_status --format json-pretty
ceph osd stat
ceph mgr stat
```

Lab output (19.2.3), from `ceph osd stat` and `ceph mgr stat`

```text
3 osds: 3 up (since 12m), 3 in (since 12m); epoch: e121
{
    "epoch": 39,
    "available": true,
    "active_name": "x",
    "num_standby": 0
}
```

`num_standby: 0` is a finding: a manager failure would stop the dashboard, the metrics and the orchestrator.

## Is there enough space?

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph df` | Raw usage and usage by pool | SAFE | mon r | all | `MAX AVAIL` already includes replication and the fullest OSD |
| `ceph df detail` | Adds quotas, compression, omap | SAFE | mon r | all | |
| `ceph osd df tree` | Usage by OSD and host | SAFE | mgr r | all | Look at the fullest OSD, not at the average |
| `ceph osd dump` | Has the `full_ratio` lines | SAFE | mon r | all | |

```bash
ceph df
ceph osd df tree
ceph osd dump | grep ratio
```

Lab output (19.2.3)

```text
ID  CLASS  WEIGHT   REWEIGHT  SIZE    RAW USE  DATA     OMAP     META     AVAIL    %USE   VAR   PGS  STATUS  TYPE NAME
-1         0.02939         -  30 GiB  5.7 GiB  5.5 GiB    3 KiB  168 MiB   24 GiB  19.00  1.00    -          root default
-3         0.02939         -  30 GiB  5.7 GiB  5.5 GiB    3 KiB  168 MiB   24 GiB  19.00  1.00    -              host vm
 0    hdd  0.00980   1.00000  10 GiB  1.9 GiB  1.8 GiB    1 KiB   56 MiB  8.1 GiB  19.00  1.00  244      up          osd.0
MIN/MAX VAR: 1.00/1.00  STDDEV: 0
full_ratio 0.95
backfillfull_ratio 0.9
nearfull_ratio 0.85
```

## Are the PGs healthy?

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph pg stat` | One line with all states | SAFE | mgr r | all | |
| `ceph pg dump_stuck STATE` | PGs stuck in `inactive`, `unclean`, `stale`, `undersized`, `degraded` | SAFE | mgr r | all | |
| `ceph pg ls STATE` | PGs in a state | SAFE | mgr r | all | Long on a large cluster |
| `ceph pg PGID query` | Everything about one PG | SAFE | mgr r, osd r | all | Hangs when the primary OSD is down |
| `ceph osd blocked-by` | OSDs that block peering | SAFE | mgr r | all | |

```bash
ceph pg stat
ceph pg dump_stuck inactive unclean
ceph osd blocked-by
```

Lab output (19.2.3)

```text
244 pgs: 244 active+clean; 1.8 GiB data, 5.7 GiB used, 24 GiB / 30 GiB avail
```

## Mute a known problem

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph health mute CODE TTL` | Hides one check for a time | CAUTION | mon rw | all | Always give a TTL. Without it the mute stays until the check clears |
| `ceph health mute CODE TTL --sticky` | Stays even if the check clears and returns | CAUTION | mon rw | all | Can hide a new incident |
| `ceph health unmute CODE` | Shows it again | SAFE | mon rw | all | |

```bash
ceph osd set noout
ceph health detail
ceph health mute OSDMAP_FLAGS 10m
ceph health
ceph health unmute OSDMAP_FLAGS
ceph osd unset noout
```

Lab output (19.2.3)

```text
HEALTH_WARN noout flag(s) set
[WRN] OSDMAP_FLAGS: noout flag(s) set
HEALTH_OK (muted: OSDMAP_FLAGS(9m))
```

A muted check reports `HEALTH_OK`. A script that compares only the first word misses it.

## Crashes and devices

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph crash ls-new` | Crashes that nobody acknowledged | SAFE | mgr r | all | |
| `ceph crash info ID` | Backtrace and version | SAFE | mgr r | all | Attach it to a bug report |
| `ceph crash archive-all` | Acknowledges all, clears `RECENT_CRASH` | CAUTION | mgr rw | all | Read them first |
| `ceph device ls` | Disks, daemons, wear, life expectancy | SAFE | mgr r | all | |
| `ceph device get-health-metrics DEVID` | Stored SMART data | SAFE | mgr r | all | |

```bash
ceph crash ls-new
ceph device ls
```

## Related pages

- [HEALTH_WARN runbook](../runbooks/health-warn.md), [HEALTH_ERR runbook](../runbooks/health-err.md)
- [Alerting](../monitoring/alerting.md)
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/monitoring/>
