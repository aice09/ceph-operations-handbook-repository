---
title: "Unfound objects (OBJECT_UNFOUND)"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Unfound objects (OBJECT_UNFOUND)

> **STOP — CONFIRM**
>
> `mark_unfound_lost` is destructive. Do not run it until every line is true and a second operator has agreed:
>
> - [ ] `ceph pg <pgid> list_unfound` lists the objects, and `ceph tell <pgid> query` shows every OSD in
>       `might_have_unfound` as `already probed`, or as `osd is down` with its host and disk confirmed gone.
> - [ ] Every down OSD that might hold a newer copy has been started and checked (see [OSD down](osd-down.md)).
> - [ ] The application owners for the affected pool agree that the objects can be reverted or forgotten.
> - [ ] Data-loss consequence accepted, stated per option below. `delete` forgets the objects. `revert` rolls back to an
>       older version, which may not match what the application expects.
> - [ ] Output of `list_unfound` and `query` is saved for the post-incident review.

> **CRITICAL** — objects that are unfound may have a newer copy somewhere. Marking them lost decides that the newer copy
> is gone for good.

## Impact and data-loss risk

An unfound object is one that the cluster knows was written but cannot find on any online OSD. Reads and writes to that
object block. The object's PG is `active+degraded` (or `recovering`) and the cluster keeps trying. The usual cause is that
the last OSD holding a new copy went down before recovery finished. Waiting for that OSD to return is the safe path.

## Decision tree

```mermaid
flowchart TD
  A[OBJECT_UNFOUND raised] --> B[List unfound objects and might_have_unfound]
  B --> C{Any might_have_unfound OSD is down}
  C -- yes --> D[Start that OSD and check its host and disk]
  D --> E{Object found after the OSD rejoins}
  E -- yes --> V[Validation]
  E -- no --> F{All candidate OSDs probed}
  C -- no --> F
  F -- no --> G[Wait for querying to finish]
  G --> B
  F -- yes --> H{Owners accept revert or delete}
  H -- no --> I[Keep the PG degraded. Open an incident for the owner]
  H -- yes --> J[Run mark_unfound_lost with the agreed option]
  J --> V
```

## Diagnosis

```bash
PGID=2.4
ceph health detail
ceph pg $PGID list_unfound
ceph tell $PGID query
```

`list_unfound` shows the objects and, for each, `need` (the version the cluster wants) and `have` (the version present).
In `query`, `might_have_unfound` lists the OSDs that might hold a copy. Each has a status:

- `already probed`: checked, and the copy is not there.
- `querying`: still being checked. Wait.
- `osd is down`: the OSD might have the copy. Find it.
- `not queried (yet)`: wait.

`Lab output (19.2.3)`: `ceph tell $PGID list_unfound` on a lab PG with three unfound objects, abridged:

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

Find the down OSD and check its host and disk:

```bash
OSD_ID=2
ceph osd find osd.$OSD_ID
ceph osd tree down
```

## Remediation

### R1 — Bring the candidate OSD back (non-destructive)

```bash
ceph orch daemon start osd.$OSD_ID
```

If it starts, recovery can find the copy. Give recovery time; then check the object again. Follow [OSD down](osd-down.md)
if it does not start.

### R2 — Wait for every candidate to be probed

Check that `might_have_unfound` contains no `osd is down` entry and no `querying` entry:

```bash
ceph tell $PGID query | grep -A3 might_have_unfound
```

### R3 — Mark the objects lost (destructive; gated)

Run only when the STOP block at the top is complete. Choose the option the owners agreed:

- `delete`: the cluster forgets the objects entirely. Any read returns "not found".
- `revert`: the cluster rolls the object back to a previous version, or forgets it if it was new. Not available for
  erasure-coded pools. Applications may not expect the older version.

```bash
ceph pg $PGID mark_unfound_lost revert
```

`Lab output (19.2.3)`: `revert` refuses while a possible source is unchecked. After the OSD was declared lost, it was accepted:

```text
$ ceph pg 9.0 mark_unfound_lost revert
Error EINVAL: pg has 3 unfound objects but we haven't probed all sources, not marking lost
$ ceph osd lost 0 --yes-i-really-mean-it
marked osd lost in epoch 105
$ ceph pg 9.0 mark_unfound_lost revert
pg has 3 objects unfound and apparently lost marking
```

or

```bash
ceph pg $PGID mark_unfound_lost delete
```

> The form `ceph pg {pg-id} mark_unfound_lost revert|delete` is documented in the placement-group and control pages.
> The command-signature checker in this repository does not list it, so the checker reports it as unknown.

### R4 — Restore the lost data from a backup

If the owners chose `delete`, restore the affected objects from backup or re-create them. For RBD, restore the image from
its mirror or export. For CephFS, restore the files and check the metadata. Do not rely on the cluster to bring them back.

## Validation

```bash
ceph pg $PGID list_unfound         # num_unfound 0, or the objects you marked
ceph health detail | grep OBJECT_UNFOUND   # nothing
ceph tell $PGID query | grep '"state"'        # active+clean
```

Write and read a throwaway object in the pool to confirm the PG serves I/O.

## Escalation

- Unfound objects that persist after every candidate OSD is back.
- More than one PG has unfound objects, or the same OSD keeps appearing as a candidate.
- The application owner needs to decide between `revert` and `delete` and does not agree.
- Any step above would change data for more than one pool. Escalate to the incident commander before continuing.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/placement-groups/>
