---
title: "Performance diagnostics cheatsheet"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Performance diagnostics cheatsheet

Work from the outside to the inside: which clients, which pool, which OSD, which stage, which device. The privileges are `mon r, mgr r` for `ceph osd …`, and `admin` for `ceph tell` unless the table says something else.

## Where is it slow?

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph health detail` | `SLOW_OPS`, `OSD_SLOW_PING_TIME_*`, `BLUESTORE_SLOW_OP_ALERT` | SAFE | mon r | all | Names the daemons |
| `ceph osd perf` | Commit and apply latency by OSD, ms | SAFE | mgr r | all | Device side only. Look for the outlier |
| `ceph osd pool stats` | I/O and recovery by pool | SAFE | mgr r | all | |
| `ceph iostat -p 2` | Cluster I/O, live | SAFE | mgr r | all | Runs until you stop it |
| `rbd perf image iostat POOL` | Busiest images | SAFE | rbd | all | No output without I/O |
| `ceph fs perf stats` | CephFS client metrics | SAFE | mgr r | all | Needs the `stats` module |

```bash
ceph osd perf
ceph osd pool stats
timeout 10 ceph iostat
```

Lab output (19.2.3), idle cluster

```text
osd  commit_latency(ms)  apply_latency(ms)
  2                   0                  0
  1                   0                  0
  0                   0                  0
```

## Which requests are slow, and in which stage?

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph tell osd.N dump_ops_in_flight` | Requests now | SAFE | admin | all | |
| `ceph tell osd.N dump_blocked_ops` | Older than `osd_op_complaint_time` (30 s) | SAFE | admin | all | |
| `ceph tell osd.N dump_historic_ops_by_duration` | Slowest recent requests, with all stages | SAFE | admin | all | Keeps 20 requests of the last 10 minutes |
| `ceph tell mds.FS:0 dump_blocked_ops` | The same for the MDS | SAFE | admin | all | |

```bash
OSD_ID=0
ceph tell "osd.$OSD_ID" dump_blocked_ops
ceph tell "osd.$OSD_ID" dump_historic_ops_by_duration | python3 -c '
import json, sys
for op in json.load(sys.stdin)["ops"][:3]:
    print(round(op["duration"], 3), op["description"][:80])
    for e in sorted(op["type_data"]["events"], key=lambda e: -e["duration"])[:3]:
        print("   ", round(e["duration"], 3), e["event"])'
```

Lab output (19.2.3), from `dump_blocked_ops`

```json
{
    "ops": [],
    "complaint_time": 30,
    "num_blocked_ops": 0
}
```

| Longest stage | Meaning | Look at |
|---|---|---|
| `queued_for_pg` to `reached_pg` | The OSD is overloaded, or the PG is locked | CPU, mClock profile, recovery |
| `waiting for subops from N` to `sub_op_commit_rec` | A replica is slow | OSD `N` in the message and the network to it |
| `op_commit` late | The local device is slow | `iostat`, BlueStore counters |
| `waiting for degraded object`, `waiting for scrub` | Recovery or scrub blocks this object | Recovery and scrub settings |

## BlueStore and device

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph tell osd.N perf dump bluestore` | Latency by state | SAFE | admin | all | Averages since the start of the daemon |
| `ceph tell osd.N perf reset all` | Sets the counters to 0 | CAUTION | admin | all | Makes a gap in Prometheus graphs |
| `ceph tell osd.N perf dump bluefs` | DB size and spillover | SAFE | admin | all | `slow_used_bytes` must be 0 |
| `ceph tell osd.N bluestore allocator score block` | Fragmentation, 0 to 1 | SAFE | admin | all | Above about 0.8 is high |
| `ceph tell osd.N compact` | Compacts RocksDB | CAUTION | admin | all | The OSD is slow meanwhile. One OSD at a time |
| `ceph tell osd.N bench` | Write test of one OSD | CAUTION | admin | all | Real load. See [Benchmarking](../monitoring/benchmarking.md) |
| `ceph daemonperf osd.N` | Live counters on the host | SAFE | root | all | |

```bash
OSD_ID=0
ceph tell "osd.$OSD_ID" perf dump osd | python3 -c '
import json, sys
o = json.load(sys.stdin)["osd"]
for k in ("op_r_latency", "op_w_latency", "op_w_process_latency"):
    print(k, round(o[k]["avgtime"] * 1000, 2), "ms")'
ceph tell "osd.$OSD_ID" bluestore allocator score block
```

Lab output (19.2.3), from `allocator score`

```json
{
    "fragmentation_rating": 8.3831243040345151e-05
}
```

## Network between OSDs

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph tell osd.N dump_osd_network 0` | Heartbeat times to all peers, ms, `front` and `back` | SAFE | admin | all | Without the `0`, only values above the warning limit |
| `ceph tell mgr dump_osd_network` | The slowest pairs of the cluster | SAFE | admin | all | |

```bash
ceph tell osd.0 dump_osd_network 0 | head -25
```

If all slow pairs share one host, look at that host. If only `back` is slow, look at the cluster network.

## Memory and cache

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph tell osd.N dump_mempools` | Memory by purpose | SAFE | admin | all | |
| `ceph tell osd.N heap stats` | tcmalloc: used and not returned | SAFE | admin | all | |
| `ceph tell osd.N heap release` | Returns free memory to the system | CAUTION | admin | all | Treats the symptom |
| `ceph config show osd.N osd_memory_target` | Target | SAFE | mgr r | all | A target, not a hard limit |
| `ceph tell mds.FS:0 cache status` | MDS cache | SAFE | admin | all | |

```bash
ceph tell osd.0 heap stats | head -8
ceph config show osd.0 osd_memory_target
```

## Scheduler and recovery

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph config get osd osd_mclock_profile` | `balanced`, `high_client_ops` or `high_recovery_ops` | SAFE | mon r | all | |
| `ceph config set osd osd_mclock_profile high_client_ops` | Clients first | CAUTION | mon rw | all | Recovery takes longer: more time at risk |
| `ceph config show osd.N osd_mclock_max_capacity_iops_ssd` | Measured capacity | SAFE | mgr r | all | A wrong value slows the OSD for good |

```bash
ceph config get osd osd_mclock_profile
ceph config dump | grep osd_mclock_max_capacity
```

With mClock, `osd_max_backfills` and the recovery limits have no effect unless `osd_mclock_override_recovery_settings` is `true`. See [Recovery tuning](../sop/osd/recovery-backfill-tuning.md).

## On the host

| Command | What to look for |
|---|---|
| `iostat -xmt 5` | One disk with a much higher `w_await` than its neighbours |
| `sar -n DEV,EDEV 5` | Traffic close to the link speed, errors, drops |
| `smartctl -x DEV`, `nvme smart-log DEV` | Reallocated sectors, media errors, temperature |
| `dmesg -T` | I/O errors, resets, memory pressure |
| `top -H -p PID` | One OSD thread at 100 % CPU |

All SAFE, as root, in all releases.

## Related pages

- [Slow operations runbook](../runbooks/slow-ops.md)
- [Metrics guide](../monitoring/metrics-guide.md)
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mclock-config-ref/>
