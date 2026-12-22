---
title: "HEALTH_ERR"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# HEALTH_ERR

## Impact and data-loss risk

At least one check says that data is unavailable, at risk or damaged. Common causes: full OSDs (writes stop), scrub
errors (one bad copy), CephFS offline or damaged, unfound objects.

## Decision tree

```mermaid
flowchart TD
  A[HEALTH_ERR] --> B{Which ERR line?}
  B -- OSD_FULL --> F[full-cluster]
  B -- PG_DAMAGED or OSD_SCRUB_ERRORS --> S[Inconsistent PGs below]
  B -- MDS_ALL_DOWN or MDS_DAMAGE --> C[cephfs-unavailable]
  B -- OBJECT_UNFOUND --> U[degraded-pgs]
  B -- PG_AVAILABILITY --> I[inactive-pgs]
  B -- OSD_OUT_OF_ORDER_FULL --> R[Fix the ratios]
  B -- AUTH_INSECURE_SERVICE_TICKETS --> K[cephx-key-migration]
```

## Diagnosis

```bash
ceph health detail | grep -A6 "^\[ERR\]"
ceph pg ls inconsistent
ceph fs status
```

## Remediation

### Inconsistent PGs

Scrub found copies that differ. Clients normally still read good data, because BlueStore checks every read and falls back to
another copy. Do not repair blindly: first see which copy is bad and why.

`Lab output (19.2.3)` — one replica overwritten on purpose with `ceph-objectstore-tool`:

```text
HEALTH_ERR 2 scrub errors; Possible data damage: 1 pg inconsistent
[ERR] OSD_SCRUB_ERRORS: 2 scrub errors
[ERR] PG_DAMAGED: Possible data damage: 1 pg inconsistent
    pg 6.1a is active+clean+inconsistent, acting [0,1,2]
```

```bash
PGID=6.1a
rados list-inconsistent-obj $PGID --format=json-pretty
```

| `errors` in a shard | Likely cause |
|---|---|
| `read_error` | Disk. Check `dmesg` and [SMART](../sop/osd/smart-diagnostics.md) on that OSD |
| `data_digest_mismatch_info`, `size_mismatch_info` | That copy is wrong; the others match the recorded checksum |
| `missing` | The copy does not exist on that shard |
| All shards agree but differ from the object info | No clear winner: do not repair, escalate |

If the result is empty with "No scrub information available", start `ceph pg deep-scrub PGID` and wait.

When the bad shard is clear:

```bash
PGID=6.1a
ceph pg repair $PGID
```

`Lab output (19.2.3)`

```text
6.1a repair starts
6.1a repair 0 missing, 1 inconsistent objects
6.1a repair 2 errors, 1 fixed
6.1a deep-scrub ok
```

If the errors come from one OSD again and again, [replace the disk](../sop/osd/replace-disk.md). Reset the
`OSD_TOO_MANY_REPAIRS` counter afterwards with `ceph tell osd.12 clear_shards_repaired`.

### Full ratios out of order

`Lab output (19.2.3)`

```text
[ERR] OSD_OUT_OF_ORDER_FULL: full ratio(s) out of order
    backfillfull_ratio (0.015) < nearfull_ratio (0.96), increased
```

```bash
ceph osd set-full-ratio 0.95
ceph osd set-backfillfull-ratio 0.90
ceph osd set-nearfull-ratio 0.85
```

Raise ratios in the order full, backfillfull, nearfull; lower them in the opposite order.

## Validation

```bash
ceph health detail
ceph pg ls inconsistent
```

## Escalation

Escalate when no shard is authoritative, when the errors span several OSDs, or when repairs keep coming back: that can be RAM,
a controller or a software bug.

## Official references

- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
