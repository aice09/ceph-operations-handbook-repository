---
title: "Inactive, down and incomplete PGs"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Inactive, down and incomplete PGs

## Impact and data-loss risk

An inactive PG serves neither reads nor writes. Clients that touch it hang; they get no error. One inactive PG affects nearly
every large RBD image in the pool, because images are spread over all PGs.

| State | Data | Way out |
|---|---|---|
| `undersized+peered` | Present, below `min_size` | Bring back one more OSD |
| `down` | Newer writes may be on an OSD that is down | Bring back **that** OSD |
| `incomplete` | No OSD has a complete history | Find or import a complete copy |
| `stale` | Nobody reports: all its OSDs are down | Start them |
| `unknown` | The manager has no report yet | Check the manager, wait |

## Decision tree

```mermaid
flowchart TD
  A[PG_AVAILABILITY] --> B{State}
  B -- peered --> C[Start one more OSD of the PG]
  B -- down --> D[query: peering_blocked_by]
  D --> E{Can that OSD start?}
  E -- yes --> F[Start it: no loss]
  E -- no --> G{Disk readable?}
  G -- yes --> H[Export the PG, import it on a healthy OSD]
  G -- no --> L[STOP: osd lost]
  B -- incomplete --> I{Export with full history found?}
  I -- yes --> H
  I -- no --> J[STOP: escalate]
  B -- stale --> K[Start its OSDs]
```

## Diagnosis

```bash
ceph health detail
ceph pg dump_stuck inactive
PGID=9.0
ceph pg map $PGID
ceph tell $PGID query > /root/pg-$PGID.json
grep -A20 '"recovery_state"' /root/pg-$PGID.json
```

`Lab output (19.2.3)` — a `down` PG:

```text
[WRN] PG_AVAILABILITY: Reduced data availability: 1 pg down
    pg 9.0 is down, acting [1,2]

  "blocked": "peering is blocked due to down osds",
  "down_osds_we_would_probe": [ 0 ],
  "peering_blocked_by": [
    { "osd": 0,
      "comment": "starting or marking this osd lost may let us proceed"
```

Why it is down although two of three OSDs run: osd.0 once accepted writes alone. Ceph knows that such writes may exist, so it
waits. That is protection, not a fault.

> **Do not rely on `SLOW_OPS` to notice this.** With all PGs `peered` and a client blocked for 45 seconds, the lab reported
> zero slow ops and `dump_blocked_ops` was empty: the OSD tells clients to back off instead of queueing. Alert on
> `PG_AVAILABILITY`.

If `ceph pg ... query` hangs, no primary is running. Use `ceph pg map` and look at those OSDs.

## Remediation

### Start the missing OSD

This is the answer in nine cases out of ten, and the only one with no loss.

```bash
OSD_ID=0
ceph osd find $OSD_ID
ceph orch daemon start osd.$OSD_ID
```

### Do not lower min_size as a shortcut

`ceph osd pool set POOL min_size 1` makes a `peered` PG active again, with a single copy taking writes. If that disk stops,
those writes are gone or the PG goes `down`: the exact case above. Use it only when that single OSD is healthy, the business
cannot wait, and you set it back within minutes. For EC pools `min_size` must not go below `k`.

### Copy a PG from a dead OSD to a live one

Use this when the OSD does not start but `ceph-objectstore-tool` can still read the disk. Nothing is lost.

```bash
SRC=0
PGID=9.0
mkdir -p /root/export
cephadm shell --name osd.$SRC --mount /root/export:/export -- ceph-objectstore-tool \
  --data-path /var/lib/ceph/osd/ceph-$SRC --pgid $PGID --op export --file /export/pg-$PGID.osd-$SRC.export
```

Copy the file to a host with a healthy OSD that does **not** hold this PG, stop that OSD and import:

```bash
DST=7
PGID=9.0
ceph osd ok-to-stop $DST
ceph osd set noout
cephadm unit --name osd.$DST stop
cephadm shell --name osd.$DST --mount /root/export:/export -- ceph-objectstore-tool \
  --data-path /var/lib/ceph/osd/ceph-$DST --pgid $PGID --op import --file /export/pg-$PGID.osd-0.export
cephadm unit --name osd.$DST start
ceph osd unset noout
```

`Lab output (19.2.3)` — the PG had been removed from all three OSDs, then imported into one:

```text
Importing pgid 9.0
Write #9:7800b0f3:::o1:head#
Import successful
$ ceph health detail
HEALTH_OK
```

If the old OSD still blocks peering afterwards, it has to be declared lost. Because its data was imported, that is now safe for
this PG, but not for its other PGs: export those too.

## Last-resort actions

Each of these ends the search for the missing data. **What is lost:**

| Action | Lost |
|---|---|
| `ceph osd lost` | All writes that only this OSD had, in every PG it held. **No list, no error, no unfound objects** |
| `--op mark-complete` | Whatever this copy does not have. The PG accepts an incomplete history as truth |
| `ceph osd force-create-pg` | The entire PG: every object in it |

`Lab output (19.2.3)` — what `osd lost` does quietly. The latest acknowledged value of `o1` was `v3`, written while only osd.0 was up:

```text
$ ceph osd lost 0 --yes-i-really-mean-it
marked osd lost in epoch 123
$ rados -p unf get o1 -
v2-1
# osd.0 started again: the older value wins
$ rados -p unf get o1 -
v2-1
$ ceph health detail
HEALTH_OK
```

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph pg PGID query` names this OSD in `peering_blocked_by`, and the output is saved.
> - [ ] The disk was tried in another host, and cloning with `ddrescue` failed.
> - [ ] All PGs that can still be read from it were exported.
> - [ ] For `force-create-pg`: **no** copy or export of the PG exists anywhere.
> - [ ] The data owner accepts the loss, and the affected images, files or buckets are known.
> - [ ] Upstream or vendor support was asked, or explicitly waived.

Declare the OSD lost:

```bash
OSD_ID=0
ceph osd lost $OSD_ID --yes-i-really-mean-it
```

Recreate a PG that has no copy left, as an **empty** PG:

```bash
PGID=9.0
ceph osd force-create-pg $PGID --yes-i-really-mean-it
```

`Lab output (19.2.3)`

```text
Error EPERM: This command will recreate a lost (as in data lost) PG with data in it, such that the cluster will give up
ever trying to recover the lost data. ...
pg  now creating, ok
9.0        0         0          0        0      0            0           0    0         0  active+clean
```

Five objects were gone, and the cluster was `HEALTH_OK`.

`mark-complete` is meant for `incomplete` PGs, on the OSD with the newest `last_update` (`--op info`), after exporting all copies.
Run it only when an expert tells you to:

```bash
OSD_ID=0
PGID=9.0
cephadm shell --name osd.$OSD_ID -- ceph-objectstore-tool \
  --data-path /var/lib/ceph/osd/ceph-$OSD_ID --pgid $PGID --op mark-complete
```

After losing a PG of a CephFS data pool, list the damaged files with `cephfs-data-scan pg_files / 9.0`.

## Validation

```bash
ceph pg stat
ceph pg dump_stuck inactive
ceph osd dump | grep lost_at
ceph osd pool ls detail | grep min_size
```

`lost_at` stays in the OSD map as a record that the action was taken.

## Escalation

Escalate every `incomplete` PG and every PG that stays `down` for more than 30 minutes. Hand over the query output, the
`--op info` result from each copy, and the exports.

## Official references

- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
- [ceph-objectstore-tool -- modify or examine the state of an OSD](https://docs.ceph.com/en/umbrella/man/8/ceph-objectstore-tool/)
- [Placement Group States](https://docs.ceph.com/en/umbrella/rados/operations/pg-states/)
- [Disaster recovery](https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/)
