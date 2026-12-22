---
title: "Multiple OSD failures"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Multiple OSD failures

## Impact and data-loss risk

| OSDs down in | `size=3 min_size=2` | EC `k=4 m=2`, `min_size=5` |
|---|---|---|
| One failure domain | I/O continues | I/O continues |
| Two failure domains | Shared PGs stop: `undersized+peered` | Shared PGs stop at 4 of 5 shards |
| Three failure domains | Shared PGs may be lost if the disks are dead | Fewer than `k` shards: lost if the disks are dead |

Down is not lost. As long as the disks can be read, the data can come back.

## Decision tree

```mermaid
flowchart TD
  A[Several OSDs down] --> B{Common cause: host, switch, power, SSD, release?}
  B -- yes --> C[Fix the cause first]
  B -- no --> D{Inactive PGs?}
  D -- no --> E[Speed up recovery, replace disks one by one]
  D -- yes --> F{Can one of the needed OSDs start?}
  F -- yes --> G[Start it, wait for active]
  F -- no --> H{Disk readable elsewhere?}
  H -- yes --> I[Clone it or export its PGs]
  H -- no --> J[inactive-pgs: last resort]
```

## Diagnosis

```bash
ceph osd tree down
ceph health detail
ceph pg dump_stuck inactive
ceph osd find 1 | grep '"host"'
```

For each inactive PG ask who is missing:

```bash
PGID=9.0
ceph tell $PGID query | grep -A12 '"recovery_state"'
ceph pg map $PGID
```

## Remediation

1. Stop CRUSH from moving more data while you look: `ceph osd set noout`.
2. If all OSDs crash with the same assert after an upgrade or a config change, revert the change. Do not restart them in a
   loop.
3. If OSDs keep being marked down although their processes run, it is the network:
   [network partition](network-partition.md).
4. Start OSDs a few at a time. Many OSDs that peer at once can run out of memory and take each other down.
5. Prioritise recovery:

```bash
ceph config set osd osd_mclock_profile high_recovery_ops
ceph pg ls undersized
ceph osd unset noout
```

6. For dead disks follow [multiple disk failures](../sop/osd/multiple-disk-failures.md).

Before any destroy, purge or zap in this state:

> **STOP — CONFIRM**
>
> - [ ] `ceph osd safe-to-destroy` passes for that OSD, or its PGs are active and clean elsewhere.
> - [ ] The OSD is not listed in `down_osds_we_would_probe` or `might_have_unfound` of any PG.
> - [ ] A second operator agrees.

## Validation

```bash
ceph pg stat
ceph pg dump_stuck inactive
ceph config rm osd osd_mclock_profile
```

## Escalation

Escalate immediately when PGs are `down` or `incomplete`. Keep every failed disk, labelled with its OSD ID and the time of failure.

## Official references

- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
