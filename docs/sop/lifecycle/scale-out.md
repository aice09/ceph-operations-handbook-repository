---
title: "Scale out: add hosts and OSDs"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Scale out: add hosts and OSDs

> **CAUTION** — adding OSDs makes CRUSH move PGs onto them, so a large share of the cluster's data is copied at once.
> Without throttling, that copying competes with client I/O. Add capacity in steps, and throttle the movement.

## 1. Purpose

Add hosts and OSDs to a running cluster, and control how fast the new capacity fills, so that clients keep their
latency targets.

## 2. Scope

This page covers adding a host, adding OSDs on it, and throttling the resulting backfill. It does not cover:

- adding monitors or managers: see [add hosts and services](../installation/add-hosts-and-services.md);
- replacing a failed disk: see [replace a failed disk](../osd/replace-failed-disk.md);
- adding a new pool or CRUSH rule, which changes where data lands; see [pools and CRUSH](../../storage/pools-and-crush.md).

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/pybind/mgr/orchestrator/module.py` (`orch host add` with `--addr`, `--labels`,
`--maintenance`; `orch device zap`; `orch apply osd` with `--all-available-devices` and `--dry-run`; `orch daemon add osd`),
`src/mon/MonCommands.h` (`osd set`/`unset` with `norebalance` and `nobackfill`, `osd set-group`, `osd crush reweight`),
`src/common/options/osd.yaml.in` (`osd_mclock_profile` values `balanced`, `high_recovery_ops`, `high_client_ops`, `custom`;
`osd_mclock_override_recovery_settings`), and `doc/rados/configuration/mclock-config-ref.rst`.

> **UNVERIFIED** — the mClock profile defaults and the `osd_max_backfills` interaction in Squid 19.2.x and Tentacle 20.2.x.
> Check `ceph config help osd_mclock_profile` on the target cluster.

## 4. Deployment method

cephadm for the orchestrator commands. The throttling commands are the same on any release.

## 5. Prerequisites

- `ceph -s` is clean and `ceph pg stat` shows `active+clean`. Scaling out a cluster that is already recovering doubles the
  movement.
- The new host has the same OS packages and time sync as the others. Check [planning and hardware](../installation/planning-and-hardware.md).
- The new host is reachable as root with the cluster SSH key (step 1). It passes `ceph cephadm check-host` after it is added (step 1).
- [capacity-report.sh](../../../scripts/capacity-report.sh) shows the expected data movement and the fill level after
  the change.
- The window and the owner of each pool are in the change record.

## 6. Required privileges

`client.admin` in `cephadm shell`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Backfill saturates the network or disks | High | Client latency | Throttle with mClock (step 4) and run in a quiet window |
| `--all-available-devices` takes disks not meant for Ceph | Medium | Data loss on other uses | Use `--dry-run`; prefer explicit devices |
| Full-ratio pressure during the move | Medium | Writes blocked | Check the fill level; add capacity before it reaches the nearfull ratio |
| New host added without the `_admin` label where needed | Low | Keys not distributed | Check labels in step 1 |
| Throttle left in place | Medium | Slow recovery later | Restore the profile in step 6 |

## 8. Pre-operation health checks

```bash
ceph -s
ceph pg stat
ceph config get osd osd_mclock_profile
ceph health detail | grep -A4 OSD_FLAGS
```

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph -s` is clean and `ceph pg stat` shows `active+clean`.
> - [ ] `capacity-report.sh` predicts the fill level after the change stays below the nearfull ratio.
> - [ ] The cluster SSH key is installed on the new host (step 1), and the host passes `ceph cephadm check-host` after it is added (step 1).
> - [ ] The devices to be used are named; no `--all-available-devices` without a dry run that was reviewed.
> - [ ] The throttle values and the profile to restore afterwards are written in the change record.
> - [ ] The owners of the pools that will move data were told of the window.

### Step 1 — Install the SSH key and add the host

The cephadm key must be in the new host's root `authorized_keys` before the host is added. Run this from a host that
already has `/etc/ceph/ceph.pub`, and read the public key first (`doc/cephadm/host-management.rst`):

```bash
HOST=ceph-osd-08
ADDR=10.10.10.28
ceph cephadm get-pub-key
ssh-copy-id -f -i /etc/ceph/ceph.pub "root@$HOST"
```

```bash
HOST=ceph-osd-08
ADDR=10.10.10.28
ceph orch host add "$HOST" "$ADDR" --labels osd
ceph cephadm check-host "$HOST"
```

The `--labels` value is an example. Labels are used by placement rules in service specs; check that the labels in use
on other hosts are reproduced. `--maintenance` adds the host with the maintenance status, so it is not used until that status is cleared
(see [host maintenance mode](host-maintenance-mode.md)).

### Step 2 — Choose the devices

```bash
HOST=ceph-osd-08
ceph orch device ls "$HOST"
```

Read the output. A device marked as available and not in use is a candidate; a device with data is not, and is never
zapped here.

To see what an all-devices rule would do, without changing anything:

```bash
ceph orch apply osd --all-available-devices --dry-run
```

Use `--all-available-devices` only after the dry run has been reviewed.

### Step 3 — Add the OSDs

```bash
HOST=ceph-osd-08
ceph orch daemon add osd "${HOST}:/dev/sdb"
ceph orch daemon add osd "${HOST}:/dev/sdc"
```

The command syntax is `ceph orch daemon add osd <host>:<device-path>`, as in `doc/cephadm/services/osd.rst`. Add the OSDs
in small groups. Each group starts a backfill that runs until the PGs settle.

### Step 4 — Throttle the backfill

Choose one of these, and record it:

**4a. Client-first profile.** The mClock scheduler gives client I/O priority over recovery and backfill:

```bash
ceph config set osd osd_mclock_profile high_client_ops
```

**4b. Explicit backfill limits, under mClock.** When the scheduler is active, `osd_max_backfills` is not
applied unless the override option is enabled. Enable it on the OSDs, set the limit, check it on one OSD, and turn the
override off when done:

```bash
ceph config set osd osd_mclock_override_recovery_settings true
ceph config set osd osd_max_backfills 1
ceph config show osd.0 osd_max_backfills
```

**4c. Pause movement entirely.** Use this only to stop a move in progress. It stops all data movement for the cluster:

```bash
ceph osd set norebalance
ceph osd set nobackfill
```

Unset both with `ceph osd unset norebalance` and `ceph osd unset nobackfill` when the move should resume. Do not use the
group form for these: `osd set-group` accepts only `noup`, `nodown`, `noin` and `noout`.

### Step 5 — Watch the move

```bash
ceph -s
ceph pg stat
ceph osd df tree
```

PGs go through `active+remapped` and `backfill_wait` to `backfilling`, then back to `active+clean`. Client latency must stay
within the target during the move. If it does not, change the throttle or pause the move (4c).

### Step 6 — Restore the normal settings

When the move is complete:

```bash
ceph config rm osd osd_mclock_override_recovery_settings
ceph config rm osd osd_max_backfills
ceph config rm osd osd_mclock_profile
```

This removes the change and returns to the default (`balanced`). If the cluster had a different value before step 4, set that value instead (`ceph config set osd osd_mclock_profile <previous value>`). Check it with `ceph config dump` first.

## 10. Expected output

```text
Illustrative output of ceph -s during the move
  data:
    pools:   4 pools, 256 pgs
    objects: 1.2M objects, 4.6 TiB
    pgs:     212 active+clean
             36  active+remapped+backfill_wait
             8   active+remapped+backfilling
```

```text
Illustrative output of ceph orch daemon add osd ceph-osd-08:/dev/sdb
Created osd(s) 14 on host 'ceph-osd-08'
```

## 11. Validation

```bash
ceph osd tree | grep "$HOST"
ceph -s
ceph pg stat
ceph config dump | grep -E "mclock|backfill"
```

The new OSDs are `up` and `in`. `ceph pg stat` returns to `active+clean`. The throttle options are gone from the dump.

## 12. Rollback

- **Before the OSDs are added:** remove the host with [remove a host](../removal/remove-host.md) (it has no OSDs yet).
- **After OSDs are added but before data settles:** remove the new OSDs with `ceph orch osd rm <id>`, which drains them
  first. Expect a second, opposite backfill. Do not use `--force`.
- **Throttle:** restore the settings in step 6. The override and profile are reversible at any time.
- **Paused movement:** `ceph osd unset norebalance` and `ceph osd unset nobackfill`.

## 13. Escalation

- Client latency exceeds the target during the move: pause the move (4c) and escalate. See [slow ops](../../runbooks/slow-ops.md).
- Nearfull or backfillfull warnings appear: stop adding OSDs and see [nearfull and full](../../runbooks/nearfull-full.md).
- PGs stay in `remapped` for a long time: see [inactive PGs](../../runbooks/inactive-pgs.md) and [degraded recovery](../../runbooks/degraded-recovery.md).

## 14. Post-operation checks

- Update the capacity records and the inventory with [osd-inventory.sh](../../../scripts/osd-inventory.sh).
- Run [capacity-report.sh](../../../scripts/capacity-report.sh) and record the new fill level.
- Confirm the throttle values are restored (section 11).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/#deploy-osds>
- <https://docs.ceph.com/en/umbrella/cephadm/host-management/#adding-hosts>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mclock-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/#adding-osds>
