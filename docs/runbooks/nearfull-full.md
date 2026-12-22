---
title: "Nearfull, backfillfull and full (OSD_NEARFULL, OSD_FULL, POOL_FULL)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Nearfull, backfillfull and full (OSD_NEARFULL, OSD_FULL, POOL_FULL)

> **CAUTION** — a full cluster refuses writes, which stops clients. Raising the full ratio buys minutes at the cost of
> margin: the cluster has less room to survive a failure. Deleting data is an owner decision, never a fix from this
> runbook.

## Impact and data-loss risk

- `OSD_NEARFULL` is a warning. The default threshold is 85 %.
- `OSD_BACKFILLFULL` blocks data movement onto an OSD. The default threshold is 90 %. Recovery stalls, so failed OSDs
  stay degraded longer.
- `OSD_FULL` means writes are refused. The default threshold is 95 %. Clients see errors.
- `POOL_FULL` means a pool has hit its quota or cannot take more writes.

Full clusters are not usually data-loss events, but a full OSD during recovery can keep PGs degraded for hours, and a
degraded PG on a full OSD adds risk. Capacity is the fix; threshold changes are a stop-gap.

The threshold values come from the monitor option table: `mon_osd_nearfull_ratio` (0.85), `mon_osd_backfillfull_ratio`
(0.9) and `mon_osd_full_ratio` (0.95).

## Decision tree

```mermaid
flowchart TD
  A[Full or nearfull warning] --> B[Find the fullest OSDs and pools]
  B --> C{One OSD far fuller than the rest}
  C -- yes --> D[Imbalance. Check weights and the balancer]
  C -- no --> E{Pool quota reached}
  E -- yes --> F[Owner raises quota or cleans up]
  E -- no --> G[Cluster capacity. Add OSDs or remove data]
  D --> H{Balancer can fix it}
  H -- yes --> V[Validation]
  H -- no --> G
  G --> I{Capacity can be added this week}
  I -- yes --> J[Add OSDs. See add OSDs SOP]
  I -- no --> K[Owner decides on data removal]
  J --> V
  K --> V
  F --> V
```

## Diagnosis

```bash
ceph health detail
ceph df
ceph osd df tree
ceph osd dump | grep -E "full_ratio|backfillfull_ratio|nearfull_ratio"
```

`Lab output (19.2.3)`: `ceph health detail` and `ceph df` on a lab pool that filled up:

```text
HEALTH_ERR 3 full osd(s); 9 pool(s) full
[ERR] OSD_FULL: 3 full osd(s)
    osd.0 is full
[WRN] POOL_FULL: 9 pool(s) full
    pool 'rbd' is full (no space)

POOL    ID  PGS   STORED  OBJECTS     USED   %USED  MAX AVAIL
rbd      6   32  160 MiB       45  480 MiB  100.00        0 B
```

`Lab output (19.2.3)`: the health lines with the ratios lowered on purpose to provoke the nearfull state:

```text
[WRN] OSD_NEARFULL: 3 nearfull osd(s)
    osd.0 is near full
[WRN] OSD_BACKFILLFULL: 2 backfillfull osd(s)
    osd.1 is backfill full
[WRN] POOL_BACKFILLFULL: 9 pool(s) backfillfull
    pool 'rbd' is backfillfull
```

Read `ceph osd df tree`: find the OSDs with the highest `%USE`, and whether they share a host or a CRUSH bucket. Read
`ceph df`: see which pools use the space and their quotas.

Check the pool quota for a `POOL_FULL` case:

```bash
POOL=rbd
ceph osd pool get-quota $POOL
```

Check the balancer state. A large spread of `%USE` across OSDs is usually an imbalance:

```bash
ceph balancer status
```

## Remediation

### R1 — Balance first

If a few OSDs are much fuller than the rest, the balancer (upmap mode) is the normal fix. Follow
[flags and weights](../sop/osd/osd-flags-and-weights.md). Override reweighting is a second choice and conflicts with the
balancer.

### R2 — Add capacity

Add OSDs in the failure domain that is short, using the [add OSDs](../sop/osd/add-osd.md) SOP. Expect backfill; set the
data-movement pause flags only as described there.

### R3 — Raise the thresholds (stop-gap, time-limited)

Use this only to restore writes while capacity is added. Each step lowers the safety margin. Record the old value and
restore it when capacity is in place:

```bash
ceph osd dump | grep full_ratio
ceph osd set-full-ratio 0.96
```

Restore the original value afterwards with the same command and the recorded ratio.

The backfillfull threshold can be set the same way with `ceph osd set-backfillfull-ratio`, and the nearfull threshold with
`ceph osd set-nearfull-ratio`. The health-check reference warns that the thresholds must stay in order: nearfull below
backfillfull, backfillfull below full.

`Lab output (19.2.3)`: the warning after a backfillfull ratio was set below nearfull. The monitor raised it:

```text
[ERR] OSD_OUT_OF_ORDER_FULL: full ratio(s) out of order
    backfillfull_ratio (0.015) < nearfull_ratio (0.96), increased
```

### R4 — Pool quota

For `POOL_FULL` caused by a quota, the owner raises the quota after a capacity check. The command is
`ceph osd pool set-quota` (see the pool quota documentation); do not raise a quota above the capacity the cluster can
hold.

### R5 — Remove data (owner decision only)

Deleting objects, snapshots or images frees space. Only the pool owner decides what is deleted. Do not delete objects
named `bench` or similar without checking with the owner: the health-check reference notes that `rados bench` leftovers
can be removed, but only after confirmation that nothing uses them.

## Validation

```bash
ceph health detail | grep -E "OSD_NEARFULL|OSD_BACKFILLFULL|OSD_FULL|POOL_FULL"   # nothing
ceph osd df tree                       # spread of %USE narrowing
ceph df                                # pool usage within plan
ceph osd dump | grep full_ratio        # the agreed value, after restore
```

## Escalation

- `OSD_FULL` is present and writes are failing for clients.
- Capacity cannot be added within the agreed window.
- An OSD is above the full threshold while recovery is needed for degraded PGs.
- The owner has not decided on data removal.

Escalate to the capacity owner and the incident commander. For clients affected, follow [slow ops](slow-ops.md) and the
incident template.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/control/>
