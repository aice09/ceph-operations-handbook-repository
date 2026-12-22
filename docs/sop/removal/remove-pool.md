---
title: "Remove a pool"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Remove a pool

> **CRITICAL** — deleting a pool deletes every object in it, with no trash and no undo. Monitors refuse the deletion by
> default; the guard is turned off only for the duration of one change and turned back on afterwards.

## 1. Purpose

Delete a pool that is no longer used, after its data is confirmed gone or copied elsewhere, and after the guard that stops
accidental deletion is lifted for this change only.

## 2. Scope

This page deletes a RADOS pool with `ceph osd pool delete`. It does not:

- remove a CephFS file system. Remove the file system with [remove CephFS](remove-cephfs.md) first; its pools remain
  until this page is used for them.
- remove RBD images inside a pool. Use [remove an RBD image](remove-rbd-image.md) for each image, or accept that the
  pool deletion removes them.
- remove RGW zone pools. Use [remove RGW](remove-rgw.md), which covers the zone steps.

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/mon/MonCommands.h` (`osd pool delete` takes the pool name twice and
`--yes-i-really-really-mean-it`), `src/mon/MonCommands.h` (`osd pool set`, `osd pool get`), and the default of
`mon_allow_pool_delete` in `src/common/options/global.yaml.in` (`default: false`). The `nodelete` pool flag is described
in `doc/rados/operations/pools.rst`.

> **UNVERIFIED** — whether Squid 19.2.x and Tentacle 20.2.x use the same default for `mon_allow_pool_delete`. Check with
> `ceph config get mon mon_allow_pool_delete` on the target cluster.

## 4. Deployment method

Any. The commands are `ceph` commands and work the same on cephadm and package-based clusters.

## 5. Prerequisites

- The pool is listed and understood: `ceph osd pool ls detail` shows its size, CRUSH rule, application and flags.
- No CephFS file system, RGW zone or RBD mirror uses the pool. Check every application tag.
- The owner of the pool has confirmed in writing that the data may be deleted, or that a copy exists.
- A tested backup exists for the data, if it is not reproducible.
- The `nodelete` flag is understood. A pool with `nodelete` set refuses deletion until the flag is cleared; clearing it is
  a second, separate decision.

## 6. Required privileges

`client.admin`, with permission to change the `mon` configuration.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wrong pool name | Medium | Loss of an unrelated pool | Type the name twice as the command requires, after reading `ceph osd pool ls detail` |
| Pool still used by a file system or RGW | Medium | Immediate client outage | Check application tags and `ceph fs ls`, `radosgw-admin zone get` |
| Guard left disabled after the change | Medium | Later accidental deletion is possible | Reset in step 4; check in step 5 |
| Data needed later is not backed up | Medium | Permanent loss | Confirm backups before step 2 |
| CRUSH rule left behind | Low | Clutter, not data loss | Remove unused rules as a separate step |

## 8. Pre-operation health checks

```bash
POOL=scratch-pool
ceph osd pool ls detail
ceph osd pool get "$POOL" nodelete
ceph osd pool application get "$POOL"
ceph fs ls
ceph config get mon mon_allow_pool_delete
ceph -s
```

`mon_allow_pool_delete` is expected to be `false` before the change. If it is already `true`, record that and do not reset
it to a value it did not have before; reset it to the value you found.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The pool name was read from `ceph osd pool ls detail` and typed twice on the command line by the operator who
>   will run it.
> - [ ] No CephFS file system, RGW zone or RBD mirror uses the pool. `ceph fs ls` and the zone configuration were checked.
> - [ ] The pool owner has signed off the deletion in the change record.
> - [ ] A backup is confirmed and restorable, or the data is reproducible from a documented source.
> - [ ] `nodelete` is `0` for the pool, or the flag clearing has its own approval.
> - [ ] The current value of `mon_allow_pool_delete` is recorded.
> - [ ] `ceph -s` is clean: `ceph pg stat` shows `active+clean` for every PG.
> - [ ] Client owners were notified of the window.
> - [ ] The rollback is understood: there is none for the pool itself.

### Step 1 — Allow the deletion for this change

```bash
ceph config set mon mon_allow_pool_delete true
```

The monitors read the value at the time of the command. Do not leave it set; step 4 resets it.

### Step 2 — Delete the pool

```bash
POOL=scratch-pool
ceph osd pool delete "$POOL" "$POOL" --yes-i-really-really-mean-it
```

The pool name must appear twice, and the flag must be given exactly. Without the second name, the monitor refuses.

### Step 3 — Confirm the pool is gone

```bash
POOL=scratch-pool
ceph osd pool ls
ceph osd dump | grep -c "^pool.* '${POOL}' "
```

The second command must print `0`.

### Step 4 — Reset the guard

```bash
ceph config rm mon mon_allow_pool_delete
```

`config rm` removes the override, so the monitor falls back to its default, which is `false`. If the value was `true` before
the change, set it back to `true` with `ceph config set mon mon_allow_pool_delete true` instead.

### Step 5 — Optional: remove an unused CRUSH rule

Only after every pool is checked for the rule.

```bash
ceph osd crush rule ls
ceph osd dump | grep "crush_rule"
```

Deleting the rule is a separate change. Do not include it in this change record unless it was approved.

## 10. Expected output

`ceph osd pool rm` is the same command as `ceph osd pool delete`; `src/mon/MonCommands.h` lists both. Captured on a disposable 19.2.3 cluster, each gate refuses until its condition is met:

Lab output (19.2.3), one refusal per gate, then success:

```text
$ ceph osd pool rm rbdpool
Error EPERM: WARNING: this will *PERMANENTLY DESTROY* all data stored in pool rbdpool.  If you are *ABSOLUTELY CERTAIN* that is what you want, pass the pool name *twice*, followed by --yes-i-really-really-mean-it.
$ ceph osd pool rm rbdpool rbdpool --yes-i-really-really-mean-it
Error EPERM: pool deletion is disabled; you must first set the mon_allow_pool_delete config option to true before you can destroy a pool
$ ceph osd pool rm rbdpool rbdpool --yes-i-really-really-mean-it
Error EPERM: pool deletion is disabled; you must unset nodelete flag for the pool first
$ ceph osd pool rm rbdpool rbdpool --yes-i-really-really-mean-it
pool 'rbdpool' removed
```

```text
Illustrative output of ceph osd pool ls after the deletion
device_health_metrics
.mgr
rbd-images
```

```text
Illustrative output of ceph config get mon mon_allow_pool_delete after step 4
false
```

## 11. Validation

```bash
ceph osd pool ls detail
ceph config get mon mon_allow_pool_delete
ceph -s
ceph pg stat
```

The pool is absent. The guard reads `false` again. `ceph -s` shows no PGs left stuck after the removal, and capacity has
gone down by the pool's use.

## 12. Rollback

There is no rollback for a deleted pool. The objects are gone from the cluster.

- Restore from backup into a new pool, then point the application at it. The restore procedure belongs to the owner of the
  data and is not described here.
- If the step 2 command was refused, nothing changed. Read the message, correct the command, and repeat from step 1.
- If the guard was left set, run step 4 now.

## 13. Escalation

- The deletion was done on the wrong pool: stop all other work, notify the change owner and the data owner immediately,
  and restore from backup. Do not try any monitor-side repair.
- A client reports errors after the deletion: check whether the pool was used by an application that was not in the
  inventory. Call the owner of that application.
- `nodelete` is set and the owner insists: the flag clearing is a separate decision. Escalate, do not change it here.

## 14. Post-operation checks

- Confirm `mon_allow_pool_delete` reads `false` again (step 4).
- Update the pool inventory with [pool-inventory.sh](../../../scripts/pool-inventory.sh) and the capacity records with
  [capacity-report.sh](../../../scripts/capacity-report.sh).
- Watch the cluster for a day with [cluster-health.sh](../../../scripts/cluster-health.sh).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/pools/#deleting-a-pool>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/operations/pools/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph/#osd>
