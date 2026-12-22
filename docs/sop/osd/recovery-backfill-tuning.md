---
title: "Recovery and backfill tuning"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Recovery and backfill tuning

Recovery restores redundancy; backfill also moves data for balance. Both compete with clients for the same disks.
Since Quincy the **mClock** scheduler divides that I/O, and most tuning advice from before then no longer does anything.

## Turn one knob: the profile

```bash
ceph config set osd osd_mclock_profile high_recovery_ops
sleep 10
ceph config show osd.0 osd_mclock_profile
```

| Profile | Client reservation | Recovery reservation | Best-effort | Use it when |
|---|---|---|---|---|
| `balanced` (default) | 50 % | 50 % | 5 %, limit 90 % | Normal operation |
| `high_client_ops` | 60 % | 40 % | 5 %, limit 70 % | Peak hours with all PGs at or above `min_size` |
| `high_recovery_ops` | 30 % | 70 % | 5 % | A second failure would hurt, or an outage window |

"Best-effort" covers backfill, scrub, snapshot trimming and PG deletion. So `high_recovery_ops` mostly helps degraded
PGs, while plain rebalancing of misplaced data stays slow. That is intended.

Return to the default when done: `ceph config rm osd osd_mclock_profile`.

## Knobs that no longer work

While mClock is active (`ceph config show osd.0 osd_op_queue` says `mclock_scheduler`):

| Old knob | What happens now |
|---|---|
| `osd_recovery_sleep*`, `osd_scrub_sleep`, `osd_snap_trim_sleep*`, `osd_delete_sleep*` | Forced to 0 |
| `osd_max_backfills`, `osd_recovery_max_active*` | Reverted unless the override flag is on |
| `osd_mclock_scheduler_*_res`, `_wgt`, `_lim` | Reverted unless the profile is `custom` |

The `ceph config set` command succeeds in every case, which is why these changes look as if they worked:

`Lab output (19.2.3)`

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

The dump still shows 0.5 while the OSD runs with 0. Always check with `ceph config show`, never with `config dump`, and
allow about ten seconds: in the lab a new value was not visible after three.

## More parallel backfills

Do this only when the disks are not busy and the profile alone is not enough:

```bash
ceph config set osd osd_mclock_override_recovery_settings true
ceph config set osd osd_max_backfills 3
sleep 10
ceph config show osd.0 osd_max_backfills
```

Undo:

```bash
ceph config rm osd osd_max_backfills
ceph config rm osd osd_mclock_override_recovery_settings
```

## Check that the measured capacity is sane

All shares are fractions of the measured IOPS. A wrong value makes every profile wrong.

```bash
ceph config dump | grep osd_mclock_max_capacity_iops
ceph config show osd.0 osd_mclock_max_capacity_iops_hdd
ceph config show osd.0 osd_mclock_max_capacity_iops_ssd
```

Typical trouble: one OSD of a batch benchmarked while its disk was busy and got a third of its peers' value. Set it by hand
or delete the entry and let the default apply:

```bash
ceph config set osd.12 osd_mclock_max_capacity_iops_ssd 21500
ceph config rm osd.12 osd_mclock_max_capacity_iops_hdd
```

## Pause and resume

| Flag | Stops | Danger |
|---|---|---|
| `norebalance` | Moving misplaced data only | Low |
| `nobackfill` | All backfill, including for degraded PGs | Redundancy is not restored |
| `norecover` | Log-based recovery | New copies are not made; objects can become unfound if another OSD stops |
| `noout` | Marking down OSDs out | No self-healing |

```bash
ceph osd set norebalance
ceph osd unset norebalance
```

> `norecover` caused a real data-loss path in the lab: with it set, two OSDs came back knowing about newer writes but not
> having them, then the only OSD with the data stopped. Result: unfound objects. Never leave it on.

To move the most endangered PGs to the front of the queue:

```bash
ceph pg ls degraded
ceph pg force-recovery 6.1a
ceph pg force-backfill 6.1a
```

## Watch progress

```bash
ceph -s
ceph progress
ceph osd perf
ceph pg ls backfill_toofull
```

Recovery that does not move is usually blocked, not slow: look for `backfill_toofull`, a down OSD or a flag first
([degraded PGs](../../runbooks/degraded-pgs.md)).

## Version notes

- `osd_op_num_shards_hdd` is 1 (with 5 threads) in 19.2.8, 20.2.6 and 21.2.2. A single queue makes mClock accurate on
  HDDs. Remove old overrides that set it to 5.
- `osd_mclock_max_starve_time_hdd` (0.1–0.5 s, default 0.25) exists in 20.2.6 and 21.2.2 but not in 19.2.8. It stops
  EC traffic from starving scrub and backfill.

## Official references

- [mClock Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/mclock-config-ref/)
- [OSD Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/osd-config-ref/)
