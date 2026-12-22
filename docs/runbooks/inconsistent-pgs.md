---
title: "Inconsistent PGs (PG_DAMAGED, OSD_SCRUB_ERRORS)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Inconsistent PGs (PG_DAMAGED, OSD_SCRUB_ERRORS)

> **CAUTION** — `ceph pg repair` overwrites the copies that scrub marked bad with the copy Ceph chose as authoritative.
> Ceph's choice is not always the correct one. Check the cause before you repair, and never repair while a disk is still
> returning read errors.

## Impact and data-loss risk

A scrub found that the copies of one or more objects in a PG do not agree. Reads of the bad object may return the wrong
data or an error. On a replicated pool with BlueStore, checksums let Ceph find the bad copy, so repair usually
succeeds. The risk is a wrong guess about which copy is good, or a repair on a disk that keeps failing, which spreads
the problem.

## Decision tree

```mermaid
flowchart TD
  A[PG_DAMAGED or OSD_SCRUB_ERRORS] --> B[List the inconsistent objects]
  B --> C{Shard errors include read_error}
  C -- yes --> D[Hardware suspected. Check the device first]
  D --> E{Device has errors in dmesg or SMART}
  E -- yes --> F[Replace the disk first. Then repair]
  E -- no --> G[Read the errors and decide]
  C -- no --> H{Digest or size mismatch only}
  H -- yes --> I[Review the authoritative copy]
  I --> J[Repair the PG]
  G --> J
  F --> J
  J --> V[Validation]
```

## Diagnosis

```bash
POOL=rbd
ceph health detail
rados list-inconsistent-pg $POOL
PGID=1.4
rados list-inconsistent-obj $PGID --format=json-pretty
```

`Lab output (19.2.3)`: `ceph health detail` after one replica was overwritten on purpose:

```text
HEALTH_ERR 2 scrub errors; Possible data damage: 1 pg inconsistent
[ERR] OSD_SCRUB_ERRORS: 2 scrub errors
[ERR] PG_DAMAGED: Possible data damage: 1 pg inconsistent
    pg 6.1a is active+clean+inconsistent, acting [0,1,2]
```

Illustrative output (abridged; the field names follow the troubleshooting guide):

```json
{
  "inconsistents": [
    {
      "object": {"name": "rbd_data.example", "pool": 1},
      "errors": ["data_digest_mismatch_info"],
      "shards": [
        {"osd": 0, "errors": [], "size": 4194304},
        {"osd": 2, "errors": ["read_error"], "size": 0}
      ]
    }
  ]
}
```

Read the `shards` array. An error in `errors` on a shard names the shard that has the problem:

- `read_error` on a shard: the disk could not read the data. Physical storage fault is likely.
- `*_info` errors (for example `data_digest_mismatch_info`, `size_mismatch_info`): the copy disagrees with the object info
  recorded for it.

Check the disk of every OSD listed as the bad shard:

```bash
ceph device ls-by-daemon osd.2
dmesg -T | grep -i -E "I/O error|medium error|sense" | tail -n 50
```

Use the device health page to read SMART data before a repair.

## Remediation

### R1 — Hardware suspected (`read_error`)

Do not repair yet. Follow [device health](../sop/osd/device-health.md) and [replace a failed disk](../sop/osd/replace-failed-disk.md)
for the bad OSD. After the replacement and backfill, run the scrub again. If the PG is still inconsistent, go to R2.

### R2 — Repair the PG

Confirm that the cause is not a disk that is still failing, then repair:

```bash
ceph pg repair $PGID
```

`Lab output (19.2.3)`: the repair and the deep scrub that followed:

```text
6.1a repair starts
6.1a repair 0 missing, 1 inconsistent objects
6.1a repair 2 errors, 1 fixed
6.1a deep-scrub ok
```

`pg repair` overwrites the bad copies with the authoritative copy. For a replicated pool it marks the bad copy missing and
recovery brings a new copy. For erasure-coded and BlueStore pools, the troubleshooting guide notes automatic repair when
`osd_scrub_auto_repair` is `true` and the error count is at or below `osd_scrub_auto_repair_num_errors`. The default of
`osd_scrub_auto_repair` is `false`, so automatic repair does not run unless you enable it.

### R3 — Cannot tell which copy is correct

If the object content matters and the copies disagree in a way that repair does not resolve, do not repair the PG
blindly. Involve the application owner. The troubleshooting guide says human intervention is needed in that case and
sometimes uses `ceph-objectstore-tool`, which is a destructive, expert procedure. Keep the object as it is and open a
ticket for the owner.

### R4 — Check the scrub schedule

Repeat the scrub after the repair to confirm the fix:

```bash
ceph pg scrub $PGID
ceph pg deep-scrub $PGID
```

## Validation

```bash
rados list-inconsistent-pg $POOL           # empty list
ceph health detail | grep -E "PG_DAMAGED|OSD_SCRUB_ERRORS"   # nothing
ceph tell $PGID query | grep '"state"'       # active+clean
```

Run a deep scrub before you close the change. A repair followed by a clean deep scrub is the acceptance test.

## Escalation

- The inconsistency returns after repair and a new deep scrub.
- More than one PG per pool is inconsistent, or the same OSD keeps appearing.
- `OSD_TOO_MANY_REPAIRS` appears with a read error on the same disk (see the health-check reference). Replace the disk.
- The application owner cannot confirm which content is correct.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/>
- <https://docs.ceph.com/en/umbrella/rados/operations/monitoring-osd-pg/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
