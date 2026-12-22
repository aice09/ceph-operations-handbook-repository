---
title: "OSD maintenance"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# OSD maintenance

> **CAUTION** — stops OSDs for a short time. Affected PGs run degraded, and I/O latency can rise.

## 1. Purpose

Restart one or more OSDs, or stop them for a cable, slot or enclosure job, without rebalancing.

## 2. Scope

OSDs that come back with their data. New disk: [replace-disk](../osd/replace-disk.md). Whole host:
[node-shutdown-reboot](node-shutdown-reboot.md). Slow or corrupt BlueStore:
[BlueStore troubleshooting](../osd/bluestore-troubleshooting.md).

## 3. Applicable versions

All.

## 4. Deployment method

Orchestrator commands for cephadm; the package-based unit is `ceph-osd@ID`.

## 5. Prerequisites

The OSDs that go down together belong to one failure domain. All PGs are `active+clean`.

## 6. Required privileges

`client.admin`; root on the host for physical work.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| PGs fall below `min_size` | Low with `ok-to-stop` | I/O to these PGs stops | Pass all OSDs in one check |
| OSD is marked `out` during the work | Medium without `noout` | Needless rebalancing | `set-group noout` on these OSDs only |
| The wrong disk is pulled | Medium | Second failure | Blink the LED; stop the OSD first and see which disk falls silent |
| `noout` is left behind | Medium | A dead OSD is never rebuilt | Remove it in step 4 |

## 8. Pre-operation health checks

Pass every line of the [maintenance gate](README.md#maintenance-gate). `HEALTH_OK` alone is not enough.

```bash
OSDS="12 13"
ceph osd ok-to-stop $OSDS
ceph osd tree
ceph pg stat
ceph osd perf | head
```

`ok_become_degraded` in the answer lists the PGs that will run with reduced redundancy.

## 9. Procedure

### Step 1 — Protect against `out`

Not needed for a restart that takes less than 10 minutes.

```bash
OSDS="osd.12 osd.13"
ceph osd set-group noout $OSDS
```

### Step 2 — Stop or restart

```bash
OSD_ID=12
ceph osd ok-to-stop "$OSD_ID"
ceph orch daemon stop "osd.$OSD_ID"
```

Use `restart` instead of `stop` if nothing physical has to be done. Never use `ceph orch restart osd.SERVICE`: it ignores
CRUSH failure domains, and the documentation warns about data unavailability.

To find the disk:

```bash
OSD_ID=12
ceph osd metadata "$OSD_ID" | grep -E 'hostname|device_ids|"devices"'
ceph device ls-by-daemon "osd.$OSD_ID"
ceph device light on REPLACE_WITH_DEVICE_ID
```

### Step 3 — Work, then start

```bash
OSD_ID=12
ceph orch daemon start "osd.$OSD_ID"
ceph osd tree down
ceph pg stat
```

Repeat steps 2 and 3 for the next failure domain only when all PGs are `active+clean` again.

### Step 4 — Remove the flag

```bash
OSDS="osd.12 osd.13"
ceph osd unset-group noout $OSDS
ceph health detail
```

## 10. Expected output

Lab output (19.2.3), `size 3`, `min_size 2`, three OSDs. One may stop, two may not:

```text
$ ceph osd ok-to-stop 2
{"ok_to_stop":true,"osds":[2],"num_ok_pgs":244,"num_not_ok_pgs":0,"ok_become_degraded":["1.0","2.0",...]}
$ ceph osd ok-to-stop 1 2
{"ok_to_stop":false,"osds":[1,2],"num_ok_pgs":0,"num_not_ok_pgs":244,"bad_become_inactive":["1.0","2.0",...]}
Error EBUSY: unsafe to stop osd(s) at this time (244 PGs are or would become offline)
```

We stopped the second OSD anyway. PGs became `peered` instead of `active`, and `rados ls` hung:

```text
[WRN] PG_AVAILABILITY: Reduced data availability: 27 pgs inactive
    pg 2.3 is stuck inactive for 9m, current state undersized+degraded+peered, last acting [0]
```

The PGs recovered by themselves when the OSDs were started. No data was lost, but clients had an outage.

## 11. Validation

```bash
ceph osd tree down
ceph osd dump | grep -i noout || echo "no noout"
ceph pg stat
ceph osd perf | sort -nk2 | tail -5
```

## 12. Rollback

Start the OSD. If it does not start after the physical work, put the disk back in its old slot and check the cabling. If it
is dead, remove `noout` and follow [replace-disk](../osd/replace-disk.md).

## 13. Escalation

If an OSD crashes repeatedly at start, collect `ceph crash ls-new` and the journal; do not zap it. If more than one failure
domain is affected, go to [multiple OSD failures](../../runbooks/multiple-osd-failures.md).

## 14. Post-operation checks

Turn the LED off (`ceph device light off`), then check SMART and slow operations, and let the next scrub finish without errors.

## 15. Official references

- [Troubleshooting OSDs: stopping without rebalancing](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [cephadm operations: daemon control](https://docs.ceph.com/en/umbrella/cephadm/operations/)
- [Device management](https://docs.ceph.com/en/umbrella/rados/operations/devices/)
