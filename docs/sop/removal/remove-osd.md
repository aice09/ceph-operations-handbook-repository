---
title: "Remove an OSD"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Remove an OSD

> **CRITICAL** — removing an OSD moves its placement groups to other OSDs, then deletes the OSD id, its cephx key and its
> CRUSH entry. The purge cannot be undone. Removing too many OSDs at once, or one OSD from a cluster that is not clean,
> can cause data loss.

## 1. Purpose

Take one OSD out of service for good, or prepare it for a different device, without losing redundancy.

Two routes exist. cephadm clusters use `ceph orch osd rm`, which drains the OSD, waits for `safe-to-destroy` and purges
it. Package-based clusters do the same steps by hand with `ceph osd out`, `ceph osd safe-to-destroy` and
`ceph osd purge`.

## 2. Scope

This page removes an OSD that is working or failed, one or several at a time. It does not:

- replace a failed disk and keep its OSD id: use [replace a failed disk](../osd/replace-failed-disk.md),
  which calls `ceph orch osd rm --replace`;
- remove a whole host: use [remove a host](remove-host.md).

## 3. Applicable versions

Source checked: Umbrella 21.2.2 (`src/pybind/mgr/orchestrator/module.py`, `src/pybind/mgr/cephadm/services/osd.py`,
`src/mgr/MgrCommands.h`, `src/mon/MonCommands.h`, `doc/cephadm/services/osd.rst`).

The flags of `ceph orch osd rm` (`--replace`, `--force`, `--zap`, `--no-destroy`) are verified in the Umbrella 21.2.2
orchestrator source. For those flags on other releases:
> **UNVERIFIED** — Squid 19.2.x and Tentacle 20.2.x are not checked here. Run `ceph orch osd rm --help` on the cluster
> before you rely on a flag.

`ceph osd rm` is deprecated in the monitor command table; do not use it.

## 4. Deployment method

cephadm: `ceph orch osd rm`. Package-based: `ceph osd out`, `ceph osd safe-to-destroy`, `ceph osd purge`. Both routes are
on this page; use the one that matches the cluster.

## 5. Prerequisites

- The cluster has enough free capacity to absorb the data of the OSD. Run [capacity-report.sh](../../../scripts/capacity-report.sh)
  and confirm that the remaining OSDs stay below the nearfull ratio after the move.
- Every PG is `active+clean`, or the only non-clean PGs are unrelated to this OSD. Run
  [pg-health.sh](../../../scripts/pg-health.sh).
- The OSD is not the last member of a CRUSH failure domain needed by a pool. [Pool inventory](../../../scripts/pool-inventory.sh)
  lists the rule and size of each pool.
- The OSD is not in a drivegroup spec that will recreate it on the same device. Set `unmanaged: true` on that spec
  first, or change it so it no longer matches (see the note in step 4a).
- A current backup exists for any pool whose data would be at risk, and the owner of each pool has been told.

## 6. Required privileges

`client.admin`, from `cephadm shell` on a host with the `_admin` label, or from a root shell on a monitor host for the
package-based route.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Backfill slows client I/O | High | Latency spikes | Schedule a quiet window; throttle with mClock (see [scale-out](../lifecycle/scale-out.md)) |
| A second OSD fails during the move | Medium | Degraded or inactive PGs | Stop when `ok-to-stop` or `safe-to-destroy` stop succeeding; do not use `--force` |
| The drivegroup spec recreates the OSD on the same device | Medium | Surprise new OSD, data movement | Set the spec to `unmanaged` before removal |
| `--zap` erases a device that still holds data of another OSD | Low | Data loss | Use `--zap` only after the purge succeeded and `ceph osd tree` no longer lists the id |
| `--force` purges an OSD that still holds the only copy of a PG | Low | Data loss | Do not use `--force` on a live OSD |
| Purge of a wrong id | Low | Loss of an OSD that was healthy | Check the host and device in `ceph orch ps` and `ceph osd tree` first |

## 8. Pre-operation health checks

```bash
OSD_ID=12
ceph osd tree
ceph orch ps --daemon_type osd
ceph osd ok-to-stop "$OSD_ID"
ceph pg stat
```

`ok-to-stop` must succeed before the OSD is stopped or removed. `safe-to-destroy` is checked later, right before the purge,
and it is not expected to succeed yet on an OSD that still holds PGs. `HEALTH_OK` alone is not enough.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph osd ok-to-stop` returns success for this id, and the output is saved to the change record.
> - [ ] The purge gate is understood: `ceph osd safe-to-destroy` must succeed before the purge. The orchestrator waits for
>   it on its own; the package-based loop in step 2 waits for it by hand. It is expected to fail while PGs remain on the OSD.
> - [ ] `ceph pg stat` shows all PGs `active+clean`, or the non-clean PGs are explained in the change record.
> - [ ] `capacity-report.sh` shows the cluster stays below the nearfull ratio after the OSD's data moves.
> - [ ] A backup of the affected pools is confirmed, and its restore was tested within 30 days.
> - [ ] The owners of every pool stored on this OSD have been notified of the window.
> - [ ] The OSD id, host and device were checked against `ceph orch ps` and `ceph osd tree`.
> - [ ] No other removal, upgrade or host maintenance is running.
> - [ ] The rollback step is understood: `ceph orch osd rm stop` works only before the purge.

### Step 1 — cephadm: schedule the removal

```bash
OSD_ID=12
ceph orch osd rm "$OSD_ID"
```

The command only queues the OSD. The orchestrator then:

1. checks that the OSD is empty (no PGs left) and that `osd safe-to-destroy` succeeds, unless `--force` was given;
2. marks the OSD down and removes its daemon;
3. runs `osd purge-actual` on the monitors, which removes the id from CRUSH and the OSD map and deletes its cephx key.

Flags, as defined in `src/pybind/mgr/orchestrator/module.py`:

| Flag | Effect |
|---|---|
| `--replace` | Destroy instead of purge: the id is kept with the `destroyed` flag so the next OSD on this host reuses it. Use [replace a failed disk](../osd/replace-failed-disk.md). |
| `--zap` | After the OSD is removed, ceph-volume removes the LVM or partition data on its device. Without it, the device keeps its LVM data. |
| `--force` | Skips the empty and `safe-to-destroy` checks. Only for an OSD whose daemon is already in error and whose backing device is gone. |
| `--no-destroy` | Passed to the zap step so that ceph-volume does not run with `--destroy`. |

Do not pass `--force` for a healthy OSD. The orchestrator then does not wait for the data to move.

### Step 1b — cephadm: watch and stop

```bash
ceph orch osd rm status
```

```text
Illustrative output
OSD_ID  HOST         STATE                    PG_COUNT  REPLACE  FORCE  STARTED_AT
12      ceph-osd-01  draining                 17        False    False  2026-12-20 10:04:11.000000
```

To cancel a queued or draining removal before the purge:

```bash
ceph orch osd rm stop 12
```

Stopping resets the OSD to its normal state and takes it off the queue. Data already moved stays where it is.

### Step 1c — cephadm: zap the device, if wanted

`--zap` is best passed on the removal command. If you did not pass it, zap the device after the purge with the
orchestrator device command. That command erases the device and requires `--force`:

```bash
HOST=ceph-osd-01
DEVICE=/dev/sdx
ceph orch device zap "$HOST" "$DEVICE" --force
```

`orch device zap` erases all data on the device. Confirm the device path with `ceph orch device ls "$HOST"` first.

### Step 2 — Package-based: take the OSD out and wait

```bash
OSD_ID=12
ceph osd out "$OSD_ID"
while ! ceph osd safe-to-destroy "$OSD_ID"; do sleep 60; done
```

`ceph osd out` makes CRUSH move the data away. The loop waits until the monitors confirm that no PG depends on the OSD.
Do not skip the loop. The purge must not run before `safe-to-destroy` succeeds.

### Step 3 — Package-based: stop the daemon and purge

```bash
OSD_ID=12
ssh ceph-osd-01 sudo systemctl stop "ceph-osd@${OSD_ID}"
ceph osd safe-to-destroy "$OSD_ID"
ceph osd purge "$OSD_ID" --yes-i-really-mean-it
```

The stop comes before the purge, as in the upstream manual procedure. `safe-to-destroy` is repeated as the last check.

`ceph osd purge` in the mgr command table (`src/mgr/MgrCommands.h`) takes `--force` and the older
`--yes-i-really-mean-it` as a synonym for it. `osd purge` removes the id from CRUSH, the OSD map and the auth database.
Expect the id to be free for reuse afterwards.

The flag is what makes the purge dangerous. In a captured 19.2.3 run, an OSD that still held data was refused without it. With the flag the purge went through while the PGs were still degraded: that is the data-loss path. Run `safe-to-destroy` first, every time.

Lab output (19.2.3):

```text
$ ceph osd purge 3
Error EAGAIN: OSD(s) 3 have no reported stats, and not all PGs are active+clean; we cannot draw any conclusions.
You can proceed by passing --force, but be warned that this will likely mean real, permanent data loss.
$ ceph osd purge 3 --yes-i-really-mean-it
purged osd.3
$ ceph pg stat
306 pgs: ... 128 active+undersized, 98 active+undersized+degraded, 78 active+clean; ... 1405/6675 objects degraded (21.049%)
```

### Step 4 — Remove the leftover config entry

If `ceph.conf` on the hosts still has an `[osd.12]` section, remove it. Cephadm clusters do not keep one.

### Step 5 — Clean the device (package-based only)

On a package-based host, zap the device with `ceph-volume lvm zap --destroy` on the host. This is destructive. Do it only after
the purge succeeded and the device is no longer in `ceph osd tree`.

> **UNVERIFIED** — the exact `ceph-volume lvm zap` flags for the release in use. Check `ceph-volume lvm zap --help` on the host.

## 10. Expected output

Lab output (19.2.3):

```text
$ ceph osd safe-to-destroy 4
Error EBUSY: OSD(s) 4 have 99 pgs currently mapped to them.
$ ceph osd crush reweight osd.4 0
reweighted item id 4 name 'osd.4' to 0 in crush map
$ ceph osd safe-to-destroy 4
OSD(s) 4 are safe to destroy without reducing data durability.
```

```text
Illustrative output of ceph osd tree after the purge
ID  CLASS  WEIGHT   TYPE NAME          STATUS  REWEIGHT  PRI-AFF
-1         5.45799  root default
-3         1.81933      host ceph-osd-01
 0    hdd  0.90970          osd.0          up   1.00000  1.00000
```

The purged id no longer appears. PGs return to `active+clean` after backfill finishes.

## 11. Validation

```bash
ceph osd ls | grep -qx "$OSD_ID" && echo "id still present" || echo "id gone"
ceph osd tree
ceph pg stat
ceph health detail
```

Check that `active+clean` returns and the cluster has no `OSD_*`, `PG_DEGRADED` or `PG_AVAILABILITY` warning.

## 12. Rollback

- **Before the purge (cephadm):** `ceph orch osd rm stop "$OSD_ID"`. The OSD keeps its data and returns to service.
- **Before the purge (package):** `ceph osd in "$OSD_ID"` and restart the daemon. Data is moved back.
- **After the purge: no rollback.** The id, its key and its CRUSH entry are gone. To return the capacity, deploy a new
  OSD with [add OSD](../osd/add-osd.md). It gets a new id unless you used `--replace`. The data is rebuilt from the other
  copies; nothing is restored from the purged OSD.
- **After a zap:** the device data is gone. Restore it from backup, not from this cluster.

## 13. Escalation

Stop and call the change owner if any of these happens:

- `safe-to-destroy` keeps failing for more than one scrub cycle, or the removal stays in `draining`.
- PGs go `inactive`, or a second OSD goes down during the move. See the [inactive PGs runbook](../../runbooks/inactive-pgs.md)
  and the [OSD down runbook](../../runbooks/osd-down.md).
- A client reports errors. Stop the removal with `ceph orch osd rm stop` if it is still possible.

## 14. Post-operation checks

- Update the asset and capacity records; remove the device from the host inventory.
- Check the drivegroup spec: if you set `unmanaged: true`, decide whether the spec should be re-enabled.
- Run [osd-inventory.sh](../../../scripts/osd-inventory.sh) and [cluster-health.sh](../../../scripts/cluster-health.sh).
- Record the removal, the commands and the output in the change record.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/#remove-an-osd>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/#removing-osds-manual>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph/#osd>

The `safe-to-destroy` wait loop is taken from the replacement section of `add-or-rm-osds.rst`; the manual removal
section has no safe check. Stop, then purge, is the upstream order in both.
