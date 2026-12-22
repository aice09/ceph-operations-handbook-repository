---
title: "Reweight an OSD"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Reweight an OSD

> **CAUTION** — every weight change moves data at once. Small steps keep clients calm.

## 1. Purpose

Change how much data or how many reads an OSD gets, with the right one of five overlapping mechanisms.

## 2. Scope

Existing OSDs. Rule changes are in [CRUSH verification](crush-verification.md).

| Mechanism | Command | Changes | Survives `out`/`in` | Use it for |
|---|---|---|---|---|
| CRUSH weight | `ceph osd crush reweight osd.12 14.55` | Share of data; also changes the host's weight, so data moves between hosts | Yes | Real capacity, gradual drain or fill |
| Reweight | `ceph osd reweight 12 0.9` | Override 0–1 that rejects some PGs; host weight stays | Yes: 0.9 came back as 0.9 after `out` and `in` in the lab | Emergency relief of one full OSD |
| Primary affinity | `ceph osd primary-affinity osd.12 0.5` | How often it is primary, so reads. **Moves no data** | Yes | Slow but healthy disk |
| Balancer (upmap) | `ceph balancer mode upmap` | Exact PG placement, automatically | Kept until PGs remap | Normal state for every cluster |
| Manual upmap | `ceph osd pg-upmap-items 6.0 2 1` | One PG from osd.2 to osd.1 | Same | Surgical moves |

## 3. Applicable versions

19.2, 20.2, 21.2. Upmap needs `require-min-compat-client` luminous or later. The balancer's `read` and `upmap-read` modes
need reef clients or later.

## 4. Deployment method

Any.

## 5. Prerequisites

`ceph osd df tree` shows a real imbalance, and you know whether the balancer is on. The balancer and a manual
`reweight` can work against each other.

## 6. Required privileges

`mon` write (`client.admin`).

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Target OSDs become backfillfull | Medium | Backfill stalls | Check free space of the peers first |
| Too few candidates for CRUSH | Low | PGs undersized or remapped | Keep `reweight` above 0.8 |
| Large data movement | High | Latency | Steps of 5–10 %, wait for clean |

## 8. Pre-operation health checks

```bash
ceph pg stat
ceph osd df tree
ceph balancer status
ceph osd get-require-min-compat-client
```

## 9. Procedure

### Step 1 — Prefer the balancer

```bash
ceph balancer on
ceph balancer mode upmap
ceph balancer eval
```

`Lab output (19.2.3)`

```text
    "mode": "upmap",
    "optimize_result": "Unable to find further optimization, or pool(s) pg_num is decreasing, or distribution is already perfect",
```

The balancer pauses while PGs are inactive or too many objects are misplaced
(`target_max_misplaced_ratio`, 5 % by default).

### Step 2 — Relieve one full OSD now

```bash
OSD_ID=12
ceph osd reweight $OSD_ID 0.95
```

For several OSDs, preview first. The dry run changes nothing:

```bash
ceph osd test-reweight-by-utilization
ceph osd reweight-by-utilization
```

### Step 3 — Fill or drain gradually

```bash
OSD_ID=12
ceph osd crush reweight osd.$OSD_ID 10.0
ceph pg stat
```

The number is a weight in TiB, not a percentage. Repeat with the next value when PGs are clean.

### Step 4 — Take reads off a slow disk

```bash
OSD_ID=12
ceph osd primary-affinity osd.$OSD_ID 0.5
```

## 10. Expected output

`Lab output (19.2.3)`

```text
$ ceph osd reweight 1 0.8
reweighted osd.1 to 0.8 (cccc)
    pgs:     30/786 objects misplaced (3.817%)
             139 active+clean
             19  active+clean+remapped
```

`misplaced` means that full redundancy is kept while data moves. In this three-OSD lab the PGs that rejected osd.1 had
nowhere else to go, which is why `reweight` is a poor tool for small clusters.

`Lab output (19.2.3)`

```text
$ ceph osd pg-upmap-items 6.0 2 1
set 6.0 pg_upmap_items mapping to [2->1]
osdmap e337 pg 6.0 (6.0) -> up [0,3,1] acting [0,3,1]
```

## 11. Validation

```bash
ceph osd df tree
ceph pg stat
ceph osd dump | grep -c pg_upmap_items
```

`STDDEV` falls and no OSD is above nearfull.

## 12. Rollback

```bash
OSD_ID=12
ceph osd reweight $OSD_ID 1.0
ceph osd primary-affinity osd.$OSD_ID 1
ceph osd rm-pg-upmap-items 6.0
```

Restore the CRUSH weight you wrote down before starting. Data moves back again.

## 13. Escalation

Escalate when PGs stay remapped for hours or an OSD keeps growing after the change.

## 14. Post-operation checks

Set every temporary `reweight` back to 1.0 once the balancer is on. Forgotten overrides are a common cause of
"mysterious" imbalance months later.

## 15. Official references

- [Control Commands](https://docs.ceph.com/en/umbrella/rados/operations/control/)
- [Using pg-upmap](https://docs.ceph.com/en/umbrella/rados/operations/upmap/)
- [Balancer Module](https://docs.ceph.com/en/umbrella/rados/operations/balancer/)
- [Operating the Read (Primary) Balancer](https://docs.ceph.com/en/umbrella/rados/operations/read-balancer/)
