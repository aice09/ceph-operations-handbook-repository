---
title: "HEALTH_ERR"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# HEALTH_ERR

## Impact and data-loss risk

At least one check says that data is unavailable, at risk or damaged. Common causes are full OSDs (writes stop), scrub
errors (one bad copy), CephFS offline or damaged, unfound objects, and full-ratio settings out of order.

This page is a triage page. It names the ERR line, then points to the runbook for that cause. The repairs themselves
are in those runbooks, and most of them carry their own gate.

## Decision tree

```mermaid
flowchart TD
  A[HEALTH_ERR] --> B{Which ERR line}
  B -- OSD_FULL or POOL_FULL --> F[Nearfull and full]
  B -- OSD_OUT_OF_ORDER_FULL --> R[Nearfull and full, ratio section]
  B -- PG_DAMAGED or OSD_SCRUB_ERRORS --> S[Inconsistent PGs]
  B -- OBJECT_UNFOUND --> U[Unfound objects]
  B -- PG_AVAILABILITY --> I[Inactive PGs]
  B -- MDS_ALL_DOWN or MDS_DAMAGE --> C[CephFS and MDS issues]
  B -- AUTH_INSECURE_SERVICE_TICKETS --> K[Cephx key migration]
  B -- none of these --> X[Read the code in the health-check reference]
```

## Diagnosis

Read every ERR line, not only the first one:

```bash
ceph health detail | grep -A6 "^\[ERR\]"
ceph pg ls inconsistent
ceph fs status
```

`ceph pg ls inconsistent` lists the PGs with scrub errors. `ceph fs status` shows whether each file system has an
active MDS.

## Remediation

Work through the ERR lines in this order: the monitors, then the OSDs, then the PGs, then the services. A PG that is
inactive will also show slow operations and client errors, so fix the PG first.

| ERR code | Runbook | Notes |
|---|---|---|
| `OSD_FULL`, `POOL_FULL` | [Nearfull and full](nearfull-full.md) | Writes are refused. Raising a ratio buys minutes only. |
| `OSD_OUT_OF_ORDER_FULL` | [Nearfull and full](nearfull-full.md) | The nearfull ratio must stay below the backfillfull ratio, and that below the full ratio. |
| `PG_DAMAGED`, `OSD_SCRUB_ERRORS` | [Inconsistent PGs](inconsistent-pgs.md) | Find the bad copy before `ceph pg repair`. |
| `OBJECT_UNFOUND` | [Unfound objects](unfound-objects.md) | `mark_unfound_lost` is destructive and gated. |
| `PG_AVAILABILITY` | [Inactive PGs](inactive-pgs.md) | Treat as an outage for the clients of that pool. |
| `MDS_ALL_DOWN`, `FS_DEGRADED`, `MDS_DAMAGE` | [CephFS and MDS issues](cephfs-mds-issues.md) | Metadata repair is gated. |
| `AUTH_INSECURE_SERVICE_TICKETS` | [Cephx key migration](../sop/upgrades/cephx-key-migration.md) | A key or ticket setting predates the migration. |

For the scrub-error case, the shard table in [Inconsistent PGs](inconsistent-pgs.md) tells a read error, a digest
mismatch and a missing copy apart. Only repair once that table names a bad copy and the disk behind it is not failing.

The full-ratio case is set with `ceph osd set-full-ratio`, `ceph osd set-backfillfull-ratio` and
`ceph osd set-nearfull-ratio`. Raise the ratios in the order full, backfillfull, nearfull. Lower them in the opposite order.

## Validation

```bash
ceph health detail
ceph pg ls inconsistent
ceph fs status
```

`HEALTH_ERR` is gone and no ERR line remains. Then go back to [HEALTH_WARN](health-warn.md) for any warning the
repair left behind.

## Escalation

Escalate when no shard is authoritative, when the errors span several OSDs, or when repairs keep coming back. That can
point at RAM, a controller or a software bug. Escalate at once for `PG_AVAILABILITY` with clients blocked, and for any
step that is marked as destructive in the runbook you are using.

## Official references

- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
