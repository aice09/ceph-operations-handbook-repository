---
title: "Degraded PGs and unfound objects"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Degraded PGs and unfound objects

## Impact and data-loss risk

A degraded PG serves I/O with fewer copies than wanted. That is safe while it heals. **Unfound** objects are worse: Ceph knows
that an object, or a newer version of it, exists, but no running OSD has it. I/O to those objects hangs.

## Decision tree

```mermaid
flowchart TD
  A[PG_DEGRADED] --> B{OBJECT_UNFOUND?}
  B -- no --> C{Degraded count falling?}
  C -- yes --> D[Wait]
  C -- no --> E{Reason}
  E -- OSD down --> F[osd-down]
  E -- flag set --> G[Unset norecover, nobackfill]
  E -- toofull --> H[nearfull]
  E -- no room in CRUSH --> I[Too few hosts for size]
  B -- yes --> J{might_have_unfound lists a down OSD?}
  J -- yes --> K[Start that OSD]
  K --> L{Started?}
  L -- yes --> D
  L -- no --> M[Export its PG, then STOP - CONFIRM]
  J -- no --> M
```

## Diagnosis

```bash
ceph health detail
ceph osd dump | grep ^flags
ceph pg ls degraded | head
ceph pg ls recovery_toofull
ceph pg ls backfill_toofull
```

| State | Meaning | Action |
|---|---|---|
| `undersized` | Fewer OSDs than `size` | Bring back the OSD or add a host |
| `degraded` | Objects miss copies | Wait for recovery |
| `recovery_wait`, `backfill_wait` | Queued | Normal; [tune](../sop/osd/recovery-backfill-tuning.md) if needed |
| `backfill_toofull` | Target above backfillfull | [Nearfull](nearfull.md) |
| `remapped`, `misplaced` | Full redundancy, wrong place | Wait |

For unfound objects (`ceph tell PGID …` and the older `ceph pg PGID …` are equivalent):

```bash
PGID=9.0
ceph tell $PGID list_unfound
```

`Lab output (19.2.3)`

```text
[WRN] OBJECT_UNFOUND: 3/271 objects unfound (1.107%)
    pg 9.0 has 3 unfound objects

            "oid": { "oid": "o1", ... },
            "need": "96'4",          <- the version we know exists
            "have": "92'1",          <- the version that running OSDs have
    "might_have_unfound": [
        { "osd": "0", "status": "osd is down" }
    ],
```

`"have": "0'0"` means that there is no older version at all. `might_have_unfound` names the OSD you need.

How the lab produced it, which is also how it happens for real: `min_size=1`, one OSD took writes alone, the others came back
while recovery was blocked, and then that one OSD died.

## Remediation

### Recovery does not move

```bash
ceph osd unset norecover
ceph osd unset nobackfill
ceph osd unset norebalance
```

If CRUSH has nowhere to put the copy (three hosts, `size=3`, one host dead), nothing will heal until a host returns or is
added.

### Find the unfound objects

Start every OSD listed with `osd is down`, on another host if need be. That solves most cases with no loss.
If it cannot start but the disk is readable, save its version of the PG first. This turns a final decision into a
reversible one:

```bash
OSD_ID=0
PGID=9.0
cephadm shell --name osd.$OSD_ID --mount /root/export:/export -- ceph-objectstore-tool \
  --data-path /var/lib/ceph/osd/ceph-$OSD_ID --pgid $PGID --op export --file /export/pg-$PGID.osd-$OSD_ID.export
```

`Lab output (19.2.3)`

```text
Exporting 9.0 info 9.0( v 96'6 (0'0,96'6] ... n=4 ...)
Read #9:7800b0f3:::o1:head#
Read #9:bd8fda82:::onlyon0:head#
Export successful
```

### Give up on unfound objects

**What is lost:** `revert` returns each listed object to its previous version, and deletes objects that had none. `delete`
removes them all. Erasure-coded pools support only `delete`. An RBD image or a file built from reverted objects can be
corrupt without any error message.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `might_have_unfound` contains only `already probed`, or OSDs whose disks are proven unreadable.
> - [ ] The PG was exported from every readable disk that held it.
> - [ ] `list_unfound` was saved to a file, and the pool, images or files behind the objects are known.
> - [ ] The data owner accepts the loss in writing and plans a check or restore.

```bash
PGID=9.0
ceph tell $PGID list_unfound > /root/unfound-$PGID.json
ceph tell $PGID mark_unfound_lost revert
```

Ceph refuses while a possible source has not been checked:

`Lab output (19.2.3)`

```text
$ ceph pg 9.0 mark_unfound_lost revert
Error EINVAL: pg has 3 unfound objects but we haven't probed all sources, not marking lost
$ ceph osd lost 0 --yes-i-really-mean-it
marked osd lost in epoch 105
$ ceph pg 9.0 mark_unfound_lost revert
pg has 3 objects unfound and apparently lost marking
```

`ceph osd lost` affects **every** PG of that OSD, not only this one. Read
[what it loses](inactive-pgs.md#last-resort-actions) first.

Result in the lab: `o1` went back from `v2-1` to `v1-1` and `onlyon0` disappeared.

### Put exported objects back

A PG export can also be read by `rados import`, which writes the objects as a normal client. This recovered the "lost"
versions after the revert:

```bash
rados -p recovery-scratch import --dry-run /root/export/pg-9.0.osd-0.export
rados -p recovery-scratch import /root/export/pg-9.0.osd-0.export
```

`Lab output (19.2.3)`

```text
Importing from pgid 9.0
***Overwrite*** #9:7800b0f3:::o1:head#
Write #9:bd8fda82:::onlyon0:head#
```

Import into a scratch pool and compare. Into the original pool use `--no-overwrite`, which adds only missing objects;
without it, newer data is overwritten. The tool refuses exports from erasure-coded pools, because a shard is not a whole object.

## Validation

```bash
ceph pg stat
ceph health detail
ceph pg deep-scrub 9.0
```

After any loss, check at the application level: `fsck` on RBD images (on a clone), CephFS scrub, checksums of S3 objects.

## Escalation

Escalate before `mark_unfound_lost`, and whenever unfound objects are in a CephFS metadata pool or an RGW index pool. There, one
object can stand for thousands of files.

## Official references

- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
- [ceph-objectstore-tool -- modify or examine the state of an OSD](https://docs.ceph.com/en/umbrella/man/8/ceph-objectstore-tool/)
- [Placement Group States](https://docs.ceph.com/en/umbrella/rados/operations/pg-states/)
