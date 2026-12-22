---
title: "Stuck PGs"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Stuck PGs

## Impact and data-loss risk

A PG is reported as stuck when it stays in a non-final state for longer than `mon_pg_stuck_threshold` (60 s). `peering`,
`activating` and `stale` block I/O. `unclean` does not.

## Decision tree

```mermaid
flowchart TD
  A[Stuck PG] --> B{Which state?}
  B -- down, incomplete, peered --> I[inactive-pgs]
  B -- unfound --> U[degraded-pgs]
  B -- peering --> P{Same OSD in all of them?}
  P -- yes --> R[Restart that OSD]
  P -- no --> N[Network or MTU]
  B -- activating --> Q[PG per OSD limit]
  B -- stale --> S[Its OSDs are down, or the mgr lags]
  B -- unknown --> M[Check the mgr]
  B -- remapped or undersized --> C[CRUSH cannot place it]
```

## Diagnosis

```bash
ceph pg dump_stuck inactive
ceph pg dump_stuck unclean
ceph pg dump_stuck stale
ceph osd blocked-by
```

`ceph osd blocked-by` counts how many PGs wait for each OSD. The highest number is the suspect.

`Lab output (19.2.3)` — osd.1 frozen, but still marked up:

```text
[WRN] PG_AVAILABILITY: Reduced data availability: 4 pgs inactive, 4 pgs peering
    pg 3.a is stuck peering for 97s, current state peering, last acting [0,1,2]
    pg 3.c is stuck peering for 97s, current state peering, last acting [0,1,2]
```

## Remediation

### peering

1. Restart the OSD that `blocked-by` shows, one at a time, after `ceph osd ok-to-stop`.
2. If it is not always the same OSD, test the cluster network with full-size packets between the hosts involved. An MTU mismatch
   lets heartbeats through and stops peering:

```bash
PEER=10.10.20.12
ping -M do -s 8972 -c 3 $PEER
```

3. Kick one PG: `ceph pg repeer PGID`.

### activating

The OSD refuses new PGs above a hard limit of `mon_max_pg_per_osd` × `osd_max_pg_per_osd_hard_ratio`. This happens after a host
failure or a big `pg_num` increase.

```bash
ceph osd df
ceph config get mon mon_max_pg_per_osd
```

`mon_max_pg_per_osd` is 250 in 19.2 and 20.2 and 500 in 21.2. As a bridge, raise it, then reduce PGs or add OSDs:

```bash
ceph config set global mon_max_pg_per_osd 400
```

### stale and unknown

If OSDs are up but all PGs look `stale` or `unknown`, the manager is the problem: `ceph mgr fail`. If only some are stale,
their last acting OSDs are down; start them.

### undersized or remapped, and never clean

CRUSH cannot find enough failure domains. Compare the number of hosts with the pool size, and look for a `reweight` below 1,
missing device classes or a rule that points to an empty root:

```bash
ceph osd tree
ceph osd pool get rbd crush_rule
ceph osd crush rule dump
```

Test the rule offline: [CRUSH verification](../sop/osd/crush-verification.md).

### backfill_wait for days

Not stuck, only slow: [recovery tuning](../sop/osd/recovery-backfill-tuning.md).

## Validation

```bash
ceph pg stat
ceph pg dump_stuck unclean
```

## Escalation

Escalate when peering stays stuck after the suspect OSD was restarted and the network was tested.

## Official references

- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
- [Placement Group States](https://docs.ceph.com/en/umbrella/rados/operations/pg-states/)
- [Monitoring OSDs and PGs](https://docs.ceph.com/en/umbrella/rados/operations/monitoring-osd-pg/)
