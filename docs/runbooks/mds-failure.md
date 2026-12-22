---
title: "MDS failure"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# MDS failure

## Impact and data-loss risk

Metadata operations on that rank stop: `ls`, `open` and `mkdir` hang. File data that is already open may still flow. The MDS keeps
no local state; everything is in RADOS, so losing the daemon loses nothing. A standby normally takes over within about 30 seconds.

## Decision tree

```mermaid
flowchart TD
  A[CephFS hangs or MDS warning] --> B{State of the rank in ceph fs status}
  B -- laggy --> C[MDS dead and no standby: start one]
  B -- failed --> C
  B -- replay for minutes --> D[Long journal: wait, watch position]
  B -- damaged --> E[cephfs-unavailable]
  B -- active --> F{MDS_SLOW_REQUEST?}
  F -- yes --> G{Slow metadata IO?}
  G -- yes --> H[Fix RADOS first]
  G -- no --> I[Client holds caps]
  C --> J{Starts?}
  J -- crashes in replay --> E
```

## Diagnosis

```bash
ceph fs status
ceph fs dump | grep -E "laggy|standby|state"
ceph health detail
ceph orch ps --daemon-type mds
```

> **A dead MDS may raise no alarm.** With one MDS and no standby, killing the process left the cluster at `HEALTH_OK` for the
> 20 seconds and again without any MDS warning for the 75 seconds that we watched. Only `ceph fs status` showed it:

`Lab output (19.2.3)`

```text
RANK      STATE      MDS  ACTIVITY   DNS    INOS   DIRS   CAPS
 0    active(laggy)   a                0      3      2      0
```

Ask for a standby and you also get an alert:

```bash
ceph fs set cephfs standby_count_wanted 1
```

`Lab output (19.2.3)`

```text
[WRN] MDS_INSUFFICIENT_STANDBY: insufficient standby MDS daemons available
    have 0; want 1 more
```

## Remediation

**No active MDS.** Start or deploy daemons:

```bash
FS=cephfs
ceph orch ps --daemon-type mds
ceph orch apply mds $FS --placement="2"
```

In the lab a restarted MDS went from `up:replay` to `up:active` in two seconds with a tiny journal.

**Hanging but alive.** Force a failover. Do this only if a standby exists:

```bash
ceph mds fail cephfs:0
```

**Long `replay`.** Progress is `journal_read_pos` moving towards `journal_write_pos`. Do not restart: replay begins again.

```bash
ceph tell mds.cephfs:0 status
```

**`MDS_SLOW_METADATA_IO`.** The metadata pool is slow or has inactive PGs. Fix that first.

**`MDS_CLIENT_LATE_RELEASE`, `MDS_CLIENT_RECALL`, `MDS_SLOW_REQUEST`.** Find the client and, if needed, evict it:

```bash
ceph tell mds.cephfs:0 session ls
ceph tell mds.cephfs:0 dump_ops_in_flight
ceph tell mds.cephfs:0 client evict id=4305
```

Eviction blocklists the client. Its unwritten data is lost and a kernel client usually has to be remounted.

**`MDS_CACHE_OVERSIZED` or OOM kills.** Raise `mds_cache_memory_limit` and leave about 50 % headroom, or reduce client caps.

**`MDS_TRIM`.** The journal grows. Reduce the load; check the speed of the metadata pool.

## Validation

```bash
ceph fs status
ceph health detail
ceph tell mds.cephfs:0 damage ls
```

Then test from a client: `ls`, create a file, delete it.

## Escalation

Escalate when an MDS crashes repeatedly during replay, or when a rank is `damaged`. Do **not** reset the journal to get a quick
start.

## Official references

- [Troubleshooting](https://docs.ceph.com/en/umbrella/cephfs/troubleshooting/)
- [CephFS health messages](https://docs.ceph.com/en/umbrella/cephfs/health-messages/)
- [Terminology](https://docs.ceph.com/en/umbrella/cephfs/standby/)
- [Ceph file system client eviction](https://docs.ceph.com/en/umbrella/cephfs/eviction/)
