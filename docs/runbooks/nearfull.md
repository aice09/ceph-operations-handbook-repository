---
title: "Nearfull and backfillfull OSDs"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Nearfull and backfillfull OSDs

## Impact and data-loss risk

Clients still work, but the margin is nearly gone. One failed host can push the rest over the full ratio, and then all writes
stop. Pools are flagged nearfull as soon as **one** of their OSDs is, because data is spread evenly.

| Ratio | Default | Effect |
|---|---|---|
| `nearfull_ratio` | 0.85 | Warning only |
| `backfillfull_ratio` | 0.90 | No backfill to that OSD: rebalancing and healing stall |
| `full_ratio` | 0.95 | Writes to every pool on that OSD stop |
| `osd_failsafe_full_ratio` | 0.97 | The OSD itself refuses writes |

## Decision tree

```mermaid
flowchart TD
  A[OSD_NEARFULL or OSD_BACKFILLFULL] --> B{Above 95 percent?}
  B -- yes --> F[full-cluster]
  B -- no --> C{Average use much lower than the fullest OSD?}
  C -- yes --> D[Imbalance: balancer, reweight]
  C -- no --> E{Can data be deleted?}
  E -- yes --> G[Delete snapshots, trash, old data]
  E -- no --> H[Add OSDs now]
```

## Diagnosis

```bash
ceph health detail
ceph df detail
ceph osd df tree
ceph balancer status
```

`Lab output (19.2.3)` — ratios lowered to provoke it:

```text
[WRN] OSD_NEARFULL: 3 nearfull osd(s)
    osd.0 is near full
[WRN] OSD_BACKFILLFULL: 2 backfillfull osd(s)
    osd.1 is backfill full
[WRN] POOL_BACKFILLFULL: 9 pool(s) backfillfull
    pool 'rbd' is backfillfull
```

In `ceph osd df tree` read `VAR` and `STDDEV`. A maximum `VAR` above about 1.1 is imbalance that you can win back.

## Remediation

1. **Imbalance.** Turn on the [balancer](../sop/osd/reweight-osd.md). For the single fullest OSD: `ceph osd reweight 12 0.95`.
2. **Garbage.** Look here before you ask users to delete anything:

```bash
rbd trash ls rbd
rbd du --pool rbd
radosgw-admin gc list | head
rados df
```

   Old snapshots, RBD trash, incomplete multipart uploads and objects waiting for RGW garbage collection are common. Space comes
   back slowly: snapshot trimming and garbage collection run in the background.
3. **A pool that nobody caps.** `ceph osd pool set-quota POOL max_bytes N` stops the growth of one tenant.
4. **More hardware.** [Add OSDs](../sop/osd/add-osd.md) in all failure domains, not in one.
5. **Healing is blocked by `backfillfull`.** Raise it a little, for the duration of the backfill, if the targets have room:

```bash
ceph osd set-backfillfull-ratio 0.92
ceph pg ls backfill_toofull
ceph osd set-backfillfull-ratio 0.90
```

Do not raise `nearfull` to silence the alarm.

## Validation

```bash
ceph df
ceph osd df tree
ceph osd dump | grep ratio
```

Plan so that the cluster survives the loss of its largest host below 85 %: with `N` equal hosts, stay under
`0.85 × (N-1)/N`. For five hosts that is 68 %.

## Escalation

Escalate when growth will reach 95 % before new hardware arrives.

## Official references

- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [Monitor Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/)
- [Balancer Module](https://docs.ceph.com/en/umbrella/rados/operations/balancer/)
