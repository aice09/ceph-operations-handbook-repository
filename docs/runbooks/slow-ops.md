---
title: "Slow operations"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Slow operations

## Impact and data-loss risk

`SLOW_OPS` means that requests have waited for more than 30 seconds (`osd_op_complaint_time`). Clients see frozen I/O. No data is lost.

## Decision tree

```mermaid
flowchart TD
  A[SLOW_OPS] --> B{PGs inactive?}
  B -- yes --> I[inactive-pgs]
  B -- no --> C{Always the same OSD?}
  C -- reported by it --> D[Its disk or host]
  C -- named in waiting for sub ops --> E[The peer it waits for]
  C -- many OSDs --> F{Recovery, scrub or snaptrim running?}
  F -- yes --> G[Protect clients]
  F -- no --> H{Network errors or slow heartbeats?}
  H -- yes --> N[network-partition]
  H -- no --> J[Overload: find the client]
```

## Diagnosis

```bash
ceph health detail
ceph osd perf
ceph osd blocked-by
OSD_ID=0
ceph tell osd.$OSD_ID dump_blocked_ops
ceph tell osd.$OSD_ID dump_historic_slow_ops
```

The OSD in the warning is often the victim. `flag_point` tells you what it waits for:

| `flag_point` or last event | Look at |
|---|---|
| `waiting for sub ops` | A replica OSD: the network, or that peer's disk |
| `queued_for_pg` | This OSD is overloaded, or one PG is hot |
| `waiting for readable` | The PG just peered, or a peer stopped answering |
| `waiting for missing object`, `waiting for degraded object` | Recovery has not reached the object |
| `commit_sent`, or long commit times | This OSD's own disk |

`Lab output (19.2.3)` — osd.1 was frozen, yet osd.0 and osd.2 raised the warning:

```text
[WRN] SLOW_OPS: 0 slow ops, oldest one blocked for 44 sec, daemons [osd.0,osd.2] have slow ops.
            "description": "osd_op(client.4377.0:3 6.1b ... write 0~65536 ...)",
            "age": 48.650698525000003,
                "flag_point": "waiting for sub ops",
```

To find the peer: `ceph pg map 6.1b` for several blocked PGs. The OSD that is in all of them is the culprit. (The "0 slow ops" in
the message was shown while ops really were blocked. Trust the daemon list.)

## Remediation

1. **One bad OSD.** Check its disk ([identification](../sop/osd/failed-disk-identification.md)). If its process hangs but it is still
   `up`, restart it. When you cannot reach the host, `ceph osd down 1` makes the PGs peer again. If the disk is slow, take it out:
   `ceph osd out 1`.
2. **Recovery or backfill.**

```bash
ceph config set osd osd_mclock_profile high_client_ops
ceph osd set norebalance
```

   Do this only while no PG is below `min_size`, and undo both afterwards.
3. **Scrubs in peak hours.** Set `osd_scrub_begin_hour` and `osd_scrub_end_hour`. In an emergency, `ceph osd set nodeep-scrub`,
   with a reminder to unset it.
4. **One heavy client.** `rbd perf image iotop` for RBD; `ceph fs perf stats` for CephFS (needs
   `ceph mgr module enable stats`). Limit it with RBD QoS.
5. **All flash OSDs of a host.** CPU, NUMA or a firmware problem on the host.

Do not raise `osd_op_complaint_time` to silence it.

## Validation

```bash
ceph health detail
ceph osd perf
ceph osd dump | grep ^flags
```

## Escalation

Escalate when ops stay blocked after the suspect OSD is out, or when the warning comes back daily.

## Official references

- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [mClock Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/mclock-config-ref/)
