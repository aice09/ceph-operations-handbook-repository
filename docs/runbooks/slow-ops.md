---
title: "Slow requests and slow ops (SLOW_OPS, BLUESTORE_SLOW_OP_ALERT)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Slow requests and slow ops (SLOW_OPS, BLUESTORE_SLOW_OP_ALERT)

> **CAUTION** — slow operations mean clients are waiting. Restarting an OSD to clear them interrupts I/O on its PGs and
> can make the wait longer for a while. Find the slow device before you act on the daemon.

## Impact and data-loss risk

`SLOW_OPS` reports OSD or monitor requests that take too long. Clients see latency, timeouts and, in extreme cases,
application errors. Data is not lost by slow requests, but a slow disk is often the first sign of a failing device. A
slow device that is also in a degraded PG adds risk.

## Decision tree

```mermaid
flowchart TD
  A[SLOW_OPS or BLUESTORE_SLOW_OP_ALERT] --> B[Find the daemons with slow ops]
  B --> C{Daemon is an OSD}
  C -- no --> D[Monitor or manager. See mon quorum or mgr failure]
  C -- yes --> E[Read the in-flight and historic ops]
  E --> F{One device or one host}
  F -- one device --> G[Check device health and dmesg]
  G --> H{Device errors}
  H -- yes --> I[Replace the disk. See replace a failed disk]
  H -- no --> J[Reduce load and check the device queue]
  F -- one host --> K[Check host CPU, memory, network]
  F -- many OSDs --> L[Cluster load or recovery. Throttle recovery]
  J --> V[Validation]
  K --> V
  L --> V
  I --> V
```

## Diagnosis

```bash
ceph health detail
ceph osd perf
ceph device ls-by-host ceph-osd-01
```

`ceph osd perf` shows per-OSD commit and apply latency. An OSD far above its peers is the suspect. Then read the
operations on that OSD. The command runs on the OSD's host through the admin socket:

```bash
OSD_ID=17
cephadm shell --name osd.$OSD_ID -- ceph daemon osd.$OSD_ID dump_ops_in_flight
cephadm shell --name osd.$OSD_ID -- ceph daemon osd.$OSD_ID dump_historic_ops
```

`Lab output (19.2.3)`: osd.1 was frozen, yet osd.0 and osd.2 raised the warning. The `SLOW_OPS` line and an in-flight op from osd.0:

```text
[WRN] SLOW_OPS: 0 slow ops, oldest one blocked for 44 sec, daemons [osd.0,osd.2] have slow ops.
            "description": "osd_op(client.4377.0:3 6.1b ... write 0~65536 ...)",
            "age": 48.650698525000003,
                "flag_point": "waiting for sub ops",
```

Look at the `flag_point` and `age` fields. A request stuck in `waiting for sub ops` is waiting on a peer OSD, not on
its own disk. A request stuck in a device-level flag points to the disk. The troubleshooting guide describes the states
in detail.

Check the device and the kernel log:

```bash
ceph device ls-by-daemon osd.$OSD_ID
dmesg -T | tail -n 100
```

Check the host:

```bash
uptime
free -g
iostat -x 1 5
```

`iostat` is part of the `sysstat` package and may not be installed on every host.

## Remediation

### R1 — Single device

1. Confirm with the device health data (see [device health](../sop/osd/device-health.md)).
2. If there are I/O errors or SMART alarms, replace the disk through [replace a failed disk](../sop/osd/replace-failed-disk.md).
3. If the device is healthy but slow, reduce the load on the PGs that depend on it: pause the work that is adding load
   (backups, scrubs during business hours), and let the balancer or CRUSH weight move data away only in a planned change
   (see [flags and weights](../sop/osd/osd-flags-and-weights.md)).

### R2 — Single host

Check CPU, memory, network errors and bond status on the host. A host with swap activity or a saturated NIC makes all of
its OSDs slow. Fix the host first. Do not restart the OSDs to clear the symptom.

### R3 — Many OSDs (cluster load or recovery)

If the slow ops appear during recovery or backfill, throttle recovery for a window and watch the rate:

```bash
ceph config get osd osd_max_backfills
ceph config set osd osd_max_backfills 1
```

Record the previous value, and set it back when the window ends (see [degraded recovery](degraded-recovery.md) R3).

### R4 — Restart a daemon (last resort)

Only when the daemon is stuck, not just slow, and only after `ok-to-stop` passes:

```bash
ceph osd ok-to-stop $OSD_ID
ceph orch daemon restart osd.$OSD_ID
```

### R5 — Monitor requests

If `SLOW_OPS` is raised for a monitor, the monitor is slow to commit. Check the monitor's disk latency and the clock
(see [clock skew](clock-skew.md)) before anything else.

## Validation

```bash
ceph health detail | grep -E "SLOW_OPS|BLUESTORE_SLOW_OP_ALERT"   # nothing
ceph osd perf | sort -n -k2 | tail -n 5                              # no OSD far above the rest
```

Client latency returns to the baseline in the monitoring dashboards.

## Escalation

- A slow OSD with SMART or `dmesg` errors: go to disk replacement.
- Slow ops that persist after the load is reduced.
- Slow ops that come with `PG_AVAILABILITY` or `PG_DEGRADED`: go to [inactive PGs](inactive-pgs.md) or [degraded recovery](degraded-recovery.md).

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/cephfs/troubleshooting/>
