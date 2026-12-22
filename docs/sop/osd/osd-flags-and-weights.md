---
title: "OSD flags, weights and upmap"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# OSD flags, weights and upmap

> **CAUTION** — flags and weights change where data lives and whether it moves. Setting `noup`, `nodown` or `noin`
> during an incident can hide a failed OSD from the cluster. Weight changes start data movement.

## 1. Purpose

Use cluster flags to control maintenance and recovery, choose the right kind of weight for a placement change, and
understand when the balancer and upmap own placement.

## 2. Scope

Cluster-wide and per-OSD flags, `ceph osd reweight` (override weight), `ceph osd crush reweight` (CRUSH weight),
`reweight-by-utilization`, and the balancer's upmap mode. Stopping OSDs for maintenance is in
[host maintenance mode](../lifecycle/host-maintenance-mode.md) and [rolling reboot](../lifecycle/rolling-reboot.md).

## 3. Applicable versions

Squid 19.2.x, Tentacle 20.2.x and Umbrella 21.2.x. `osd add-noout`, `osd rm-noout` and the other `add-*` and `rm-*`
flag commands are **deprecated** in the Umbrella monitor command table (marked `DEPRECATED`); use `osd set` and
`osd unset` instead. `osd set-group` and `osd unset-group` apply flags to named OSDs.

## 4. Deployment method

Any. Commands are the same under cephadm and package-based deployments.

## 5. Prerequisites

- Know which flags are already set: `ceph osd dump | grep flags`.
- For a maintenance window, the `ok-to-stop` check for the affected OSDs passes (`ceph osd ok-to-stop <ids>`).
- Balancer state known: `ceph balancer status`.

## 6. Required privileges

`client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| `noout` left on after maintenance | High | A failed OSD is never marked out; PGs stay degraded | Put the unset in the change checklist; check `ceph osd dump \| grep flags` after |
| `nodown` or `noup` during an incident | Medium | Dead OSDs look alive; clients hang on them | Use only with a named reason and a timer; remove within the same shift |
| `norecover` or `nobackfill` left on | Medium | Redundancy stays reduced | Same as above; the health check `OSDMAP_FLAGS` reports it |
| Lowering a CRUSH weight to zero on many OSDs at once | Medium | Large migration, client latency | Change in steps; watch `ceph -s` |
| Override reweight conflicts with the balancer | Medium | Balancer and reweight fight | Use one mechanism; see section 9 |

## 8. Pre-operation health checks

```bash
ceph -s
ceph health detail
ceph osd dump | grep flags
ceph osd df tree
ceph balancer status
```

## 9. Procedure

### Step 1 — Set and clear cluster flags

```bash
ceph osd set noout
ceph osd unset noout
```

What each flag does, from the health-check reference:

| Flag | Effect | Typical use |
|---|---|---|
| `noout` | A `down` OSD is not marked `out` after the interval | Planned host or OSD maintenance |
| `norebalance` | No rebalancing of misplaced data | Adding OSDs in batches |
| `nobackfill` | No backfill | Pausing data movement during peak load |
| `norecover` | No recovery of degraded objects | Last resort; reduces redundancy |
| `noscrub`, `nodeep-scrub` | Scrubbing disabled | Short window only; scrub debt grows |
| `noup` | OSDs are not allowed to come up | Only when a bad OSD must stay down |
| `nodown` | Failure reports are ignored; monitors do not mark OSDs down | Almost never; hides dead OSDs |
| `noin` | Previously out OSDs do not come back in | Only when an OSD must stay out |
| `notieragent` | Cache tiering suspended | Cache-tier maintenance |
| `pauserd`, `pausewr`, `pause` | I/O paused | Emergency only; clients block |
| `full` | Cluster flagged full; writes refused | Set by the cluster, not by operators |

Set flags for a few OSDs at once with `set-group`:

```bash
ceph osd set-group noup,noout osd.0 osd.1
ceph osd unset-group noup,noout osd.0 osd.1
```

Flags set for `set-group` apply only to the named OSDs. Flags set cluster-wide with `ceph osd set` apply to all OSDs.

### Step 2 — Weights: pick the right one

| Mechanism | Command | Range | Effect |
|---|---|---|---|
| Override (reweight) | `ceph osd reweight <id> <weight>` | 0.0 to 1.0 | Forces CRUSH to move `1 - weight` of the OSD's data. Bucket weights above the OSD do not change. |
| CRUSH weight | `ceph osd crush reweight <name> <weight>` | Capacity-based weight | Changes the OSD's place in the CRUSH map. Use it for capacity planning. Setting `0` drains the OSD. |
| Utilization | `ceph osd reweight-by-utilization [threshold [max_change [max_osds]]]` | Adjusts override weights | Default adjusts OSDs at ±20 % of average. Use `--no-increasing` to only lower. |

Dry-run the utilization change before you apply it:

```bash
ceph osd test-reweight-by-utilization
ceph osd reweight-by-utilization 115 0.05 10
```

`reweight-by-utilization` changes override weights, and override weights conflict with the balancer. The reference
says override values should not be used when the balancer is active.

Set a CRUSH weight for one OSD, in steps:

```bash
OSD_NAME=osd.12
ceph osd crush reweight $OSD_NAME 9.0
ceph -s
```

Wait for `active+clean` (or for the expected backfill) before the next step.

### Step 3 — Upmap and the balancer

`pg-upmap-items` maps individual PGs to specific OSDs. The monitor command table marks `osd pg-upmap-items` and
`osd rm-pg-upmap-items` as **developer-only**, so do not edit upmap entries by hand. Use the balancer in upmap mode:

```bash
ceph balancer status
ceph balancer eval
ceph balancer mode upmap
```

`Lab output (19.2.3)`: `ceph balancer status` in upmap mode, once the balancer had no further gain to find:

```text
    "mode": "upmap",
    "optimize_result": "Unable to find further optimization, or pool(s) pg_num is decreasing, or distribution is already perfect",
```

> **UNVERIFIED** — the exact command that re-enables a stopped balancer (`ceph balancer on` is used in common
> practice but does not appear in the 21.2.2 balancer page). Check `ceph balancer --help` on a test cluster.

Upmap requires that no pre-Luminous client is connected. Set the minimum client release first (check with `ceph features`):

```bash
ceph features
ceph osd set-require-min-compat-client luminous
```

If you use a different balancer, turn the upmap balancer off first (`ceph balancer off`) to avoid conflicting changes.

Balancer modes in the reference are `upmap`, `upmap-read`, `read` and `crush-compat`. Read the balancer page before you
change the mode, because `crush-compat` changes CRUSH weights.

## 10. Expected output

Illustrative output of ceph osd dump | grep flags:

```text
flags noout,norebalance,sortbitwise,recovery_deletes,purged_snapdirs
```

After you unset a flag, `OSDMAP_FLAGS` disappears from `ceph health detail` if no other flag is set.

## 11. Validation

```bash
ceph osd dump | grep flags             # only the flags you expect
ceph health detail                     # no OSDMAP_FLAGS you did not plan
ceph -s                                # active+clean once data movement finishes
ceph osd df tree                       # utilization converging
```

## 12. Rollback

- Flag: `ceph osd unset <flag>` returns the cluster to the default behaviour.
- Override weight: `ceph osd reweight <id> 1.0` restores the default override.
- CRUSH weight: `ceph osd crush reweight <name> <previous weight>`. Keep the old value in the change record.
- Balancer: `ceph balancer off`.

## 13. Escalation

A flag that the owner did not set, `OSDMAP_FLAGS` that persists after the change, or `OSD_FULL` or `OSD_BACKFILLFULL`
during a reweight. Stop, go to [nearfull and full](../../runbooks/nearfull-full.md) and
[degraded recovery](../../runbooks/degraded-recovery.md).

## 14. Post-operation checks

- No flag remains that is not in the change record.
- Utilization is within the expected band (`ceph osd df tree`).
- The balancer state matches what was intended.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/control/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/upmap/>
- <https://docs.ceph.com/en/umbrella/rados/operations/balancer/>
