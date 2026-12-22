---
title: "Multiple OSD failures"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Multiple OSD failures

## Impact and data-loss risk

What breaks depends on how many failure domains lost OSDs, and on the pool layout:

| OSDs down in | Replicated `size=3 min_size=2` | Erasure coded `k=4 m=2`, `min_size=5` |
|---|---|---|
| One failure domain | I/O continues | I/O continues |
| Two failure domains | PGs that span both stop: `undersized+peered` | PGs that span both stop when fewer than 5 shards are up |
| Three failure domains | PGs may be lost if the disks are dead | Fewer than `k` shards: lost if the disks are dead |

Down is not lost. As long as the disks can be read, the data can come back. The rows above assume the pools use the
failure domain `host` or wider. A pool that uses `osd` as the failure domain can lose a whole PG to one host.

> **STOP — CONFIRM** before any destroy, purge or zap in this state. Full gate below.

## Decision tree

```mermaid
flowchart TD
  A[Several OSDs down] --> B{Common cause: host, switch, power, SSD or release}
  B -- yes --> C[Fix the cause first]
  B -- no --> D{Inactive PGs}
  D -- no --> E[Speed up recovery, replace disks one by one]
  D -- yes --> F{One of the needed OSDs can start}
  F -- yes --> G[Start it, wait for active]
  F -- no --> H{Disk readable elsewhere}
  H -- yes --> I[Export the PGs from the disk, see the gate]
  H -- no --> J[Inactive PGs: last resort]
```

## Diagnosis

```bash
ceph osd tree down
ceph health detail
ceph pg dump_stuck inactive
ceph osd find 1 | grep '"host"'
```

`ceph osd tree down` shows which OSDs and hosts are down. `ceph osd find` shows the host of one OSD.

For each inactive PG, ask who is missing:

```bash
PGID=9.0
ceph tell $PGID query | grep -A12 '"recovery_state"'
ceph pg map $PGID
```

`Lab output (19.2.3)`: `ceph health detail` and the PG listing, with two of three OSDs down in a three-OSD lab, and the
pools at `size=3 min_size=2`:

```text
HEALTH_WARN 2 osds down; Reduced data availability: 4 pgs inactive; Degraded data redundancy: 522/783 objects degraded (66.667%)
PG_STAT  STATE              UP   UP_PRIMARY  ACTING  ACTING_PRIMARY
7.1      undersized+peered  [0]           0     [0]               0
```

## Remediation

1. Stop CRUSH from moving more data while you look: `ceph osd set noout`.
2. If every OSD crashes with the same assert after an upgrade or a configuration change, revert the change. Do not restart
   the OSDs in a loop.
3. If OSDs keep being marked down while their processes run, the cause is the network. See
   [network partition](network-partition.md).
4. Start the OSDs a few at a time. Many OSDs that peer at once can run out of memory and take each other down.
5. Prioritise recovery, then unset `noout` once the OSDs are up:

```bash
ceph config set osd osd_mclock_profile high_recovery_ops
ceph pg ls undersized
ceph osd unset noout
```

   Remove the profile override again when recovery is finished: `ceph config rm osd osd_mclock_profile`.

6. For dead disks, follow [replace a failed disk](../sop/osd/replace-failed-disk.md) one disk at a time.

> **STOP — CONFIRM** before any destroy, purge or zap of an OSD in this state:
>
> - [ ] `ceph osd safe-to-destroy` passes for that OSD, or its PGs are active and clean on other OSDs.
> - [ ] The OSD is not listed in `down_osds_we_would_probe` or in `might_have_unfound` for any PG.
> - [ ] A second operator agrees, and the decision is written in the incident record.

## Validation

```bash
ceph pg stat
ceph pg dump_stuck inactive
ceph config dump | grep osd_mclock_profile
```

`ceph pg dump_stuck inactive` lists nothing once every PG is active again.

## Escalation

Escalate immediately when PGs are `down` or `incomplete`. Keep every failed disk, labelled with its OSD ID and the time of
the failure, until the post-incident review is done.

## Official references

- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Placement Group States](https://docs.ceph.com/en/umbrella/rados/operations/pg-states/)
