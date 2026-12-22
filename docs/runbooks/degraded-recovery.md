---
title: "Degraded PGs and slow recovery (PG_DEGRADED, PG_RECOVERY_FULL, PG_BACKFILL_FULL)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Degraded PGs and slow recovery (PG_DEGRADED, PG_RECOVERY_FULL, PG_BACKFILL_FULL)

> **CAUTION** — PGs have fewer copies than the pool asks for. Speeding recovery up loads clients and disks. Pausing
> recovery leaves data with less redundancy for longer. Neither is a fix by itself.

## Impact and data-loss risk

A degraded PG still serves I/O, but one more failure in the same PG can make it inactive or lose data. The risk grows
with the number of degraded PGs and with how long they stay degraded. `PG_RECOVERY_FULL` and `PG_BACKFILL_FULL` mean
recovery cannot move data because one or more OSDs are above the `full` or `backfillfull` threshold, so the risk does not
clear on its own.

## Decision tree

```mermaid
flowchart TD
  A[PG_DEGRADED raised] --> B{Any OSD down}
  B -- yes --> C[Fix the OSD first. See OSD down]
  B -- no --> D{Recovery or backfill progressing}
  D -- yes --> E[Wait and watch the rate]
  D -- no --> F{recovery_toofull or backfill_toofull}
  F -- yes --> G[Capacity fault. See nearfull and full]
  F -- no --> H{Norecover or nobackfill flag set}
  H -- yes --> I[Unset the flag in a planned window]
  H -- no --> J[Check PG states and throttles]
  E --> V[Validation]
  C --> V
  G --> V
  I --> V
  J --> V
```

## Diagnosis

```bash
ceph -s
ceph health detail
ceph pg stat
ceph osd dump | grep flags
ceph osd tree down
```

`ceph -s` shows the recovery and backfill rates and the number of degraded and misplaced objects. `ceph pg stat` gives
the number of PGs in each state.

Find the affected PGs and what they are waiting for:

```bash
PGID=2.4
ceph pg ls degraded
ceph tell $PGID query
```

Check whether the flags that pause data movement are still set. `norecover`, `nobackfill` and `norebalance` are the
usual ones:

```bash
ceph osd dump | grep flags
```

## Remediation

### R1 — Fix the OSD that is missing

Degraded PGs almost always mean an OSD is down or out. Restore it first, using [OSD down](osd-down.md). Recovery of the
PGs follows automatically once the OSD is back.

### R2 — Remove a pause flag that should not be set

Unset `norecover` or `nobackfill` only in a planned window, because the rate of data movement will rise immediately:

```bash
ceph osd unset norecover
ceph osd unset nobackfill
```

Flags are explained in [flags and weights](../sop/osd/osd-flags-and-weights.md).

### R3 — Adjust recovery throttles (use only with a reason)

Recovery speed is controlled by per-OSD throttles. The defaults protect client I/O. Change them only for a short,
watched period, and set them back afterwards:

```bash
ceph config get osd osd_max_backfills
ceph config get osd osd_recovery_max_active
ceph config set osd osd_max_backfills 2
ceph config rm osd osd_max_backfills
```

`Lab output (19.2.3)`: the throttles on a lab OSD with the mClock scheduler. A plain `config set` of a throttle was reverted until the override flag was on:

```text
$ ceph config set osd osd_max_backfills 5
$ ceph config show osd.0 osd_max_backfills
1
# OSD log
maybe_override_options_for_qos Removing Key: osd_max_backfills for osd from Mon db
log [WRN] : Change to osd_max_backfills on osd.0 did not take effect. Enable osd_mclock_override_recovery_settings before setting this option.

$ ceph config set osd osd_recovery_sleep_hdd 0.5
$ ceph config show osd.0 osd_recovery_sleep_hdd
0.000000
$ ceph config dump
osd          advanced  osd_recovery_sleep_hdd              0.500000
```

The option names are documented in the OSD configuration reference (`osd_max_backfills`, `osd_recovery_max_active`).
Set values only after checking client latency. The mClock scheduler manages these differently when it is in use: see
the mClock configuration reference before you change them.

> **UNVERIFIED** — the defaults of `osd_max_backfills` and `osd_recovery_max_active` on Squid, Tentacle and Umbrella.
> Read them with `ceph config get osd <option>` on the cluster, and record the value before you change it.

### R4 — Capacity: recovery_toofull or backfill_toofull

The cluster cannot move data onto a full OSD. Follow [nearfull and full](nearfull-full.md). Do not raise the full ratio
to unblock recovery without a capacity plan.

### R5 — Pause recovery during an incident (last resort)

If client I/O is failing and recovery is the cause, pause recovery for a bounded time, and record when you paused it:

```bash
ceph osd set norecover
# ... fix the incident ...
ceph osd unset norecover
```

Recovery left paused for a long time leaves data at reduced redundancy. Set a time to unpause in the incident log.

## Validation

```bash
ceph pg stat                 # degraded and undersized count falling
ceph -s                      # recovery rate non-zero
ceph health detail | grep -E "PG_DEGRADED|PG_RECOVERY_FULL|PG_BACKFILL_FULL"   # nothing
```

Finished recovery means every PG is `active+clean`.

## Escalation

- `PG_DEGRADED` persists more than one day with all OSDs up.
- A second OSD fails in the same failure domain while PGs are degraded.
- Any PG goes inactive: follow [inactive PGs](inactive-pgs.md).
- Recovery is blocked by capacity and cannot be fixed in the window: follow [nearfull and full](nearfull-full.md).

## Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/osd-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mclock-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/operations/pg-states/>
