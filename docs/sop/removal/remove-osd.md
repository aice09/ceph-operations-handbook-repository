---
title: "Remove an OSD"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Remove an OSD

> **CRITICAL** — moves data off an OSD, deletes the OSD from the cluster, and can erase its device. Clients see recovery load.

## 1. Purpose

Take an OSD out of the cluster for good, without reducing redundancy at any point, and decide explicitly whether its
device is erased.

## 2. Scope

Covers the orchestrator path (`ceph orch osd rm`) and the manual path. To put a new disk in the same slot, use
[replace-disk](../osd/replace-disk.md). To remove every OSD of a server, use [remove-host](remove-host.md).

## 3. Applicable versions

All three series accept the same options, but they behave differently:

| Behaviour | 19.2.8 | 20.2.6 | 21.2.2 |
|---|---|---|---|
| `--replace` also zaps the device, even without `--zap` | **Yes** | **Yes** | No, only with `--zap` |
| `--zap` fails during removal | Can loop on that OSD | Can loop on that OSD | Error is logged and the OSD leaves the queue; check the device yourself |
| Empty OSD whose daemon is in `error` state | Waits for `safe-to-destroy` | Waits | Removed without waiting |

The first row comes from the 21.x release notes ("`mgr/cephadm` no longer forces a zap on `osd rm --replace`") and was
checked in the `mgr/cephadm` source of each tag. On 19 and 20, treat `--replace` as "erase the old device".

## 4. Deployment method

Path A is for cephadm. Path B is for package-based clusters, and for OSDs that the orchestrator does not manage.

## 5. Prerequisites

- OSD ID, host, device path and serial number, recorded from the cluster and matched on the host.
- Enough free space in the same device class and failure domain.
- A decision on the device: keep, zap, or physically destroy.
- If an OSD spec matches the device, a plan to stop cephadm from building a new OSD on it (step A1).

## 6. Required privileges

`client.admin`, or a key with `mon 'allow *'`, `mgr 'allow *'` and `osd 'allow *'`. Root on the OSD host for Path B.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Removing the last good copy of a PG | Low with checks, high with `--force` | Permanent data loss | Wait for `safe-to-destroy`; never use `--force` on a cluster with degraded PGs |
| Remaining OSDs fill up | Medium on small clusters | Backfill stops, then writes stop | Check `ceph osd df tree` against `nearfull_ratio` |
| cephadm redeploys on the freed disk | High with `all-available-devices` | Unwanted OSD, second rebalance | Set the OSD service unmanaged first |
| Wrong device zapped | Low | Loss of another OSD or of the OS disk | Match OSD ID, LV and serial number |
| Recovery slows clients | Medium | Latency | Remove one failure domain at a time; see [recovery tuning](../osd/recovery-backfill-tuning.md) |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
OSD_ID=12
ceph osd find "$OSD_ID"
ceph osd metadata "$OSD_ID" | grep -E '"(hostname|devices|device_ids|bluestore_bdev_type|osd_objectstore)"'
ceph pg stat
ceph osd df tree
ceph osd ok-to-stop "$OSD_ID"
ceph pg ls-by-osd "osd.$OSD_ID" | head
```

`ok-to-stop` answers "will PGs stay available if this OSD stops now". `safe-to-destroy` answers "is every object that
was on it stored fully elsewhere". Removal needs the second. It is expected to fail until the OSD is drained.

## 9. Procedure

### Path A — cephadm

#### A1. Stop the OSD service from reusing the disk

```bash
ceph orch ls osd --export > osd-specs-before.yaml
SERVICE=osd.default_drive_group
ceph orch set-unmanaged "$SERVICE"
```

If the disk should stay out for good, edit the spec so that it no longer matches, then set the service managed again.

#### A2. Confirm and schedule the removal

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The OSD ID, host and serial number match the change record.
> - [ ] All PGs are `active+clean` and capacity after removal stays below `nearfull_ratio`.
> - [ ] The choice about `--zap` is written down. On 19.2 and 20.2, `--replace` erases the device too.
> - [ ] No other OSD, host or rack is down or draining.

```bash
OSD_ID=12
ceph orch osd rm "$OSD_ID"
```

| Option | Effect |
|---|---|
| none | Sets the CRUSH weight to 0, waits until empty and `safe-to-destroy`, removes the daemon, purges the OSD. The LV and its data stay on the disk |
| `--zap` | The same, then erases the devices of the OSD, including its DB and WAL LVs |
| `--zap --no-destroy` | Erases content but keeps the LVs and VGs |
| `--replace` | Marks the OSD `out` instead of reweighting it, then `destroyed` instead of purged. ID and CRUSH position are kept |
| `--force` | Skips the drain **and** the `safe-to-destroy` check. Only for an OSD that is already dead, when all PGs are `active+clean` without it |

#### A3. Watch the drain

```bash
ceph orch osd rm status
ceph pg stat
```

cephadm drains at most `mgr/cephadm/max_osd_draining_count` OSDs at the same time (default 10), and starts only those
that pass `ok-to-stop`. To cancel while it drains:

```bash
OSD_ID=12
ceph orch osd rm stop "$OSD_ID"
```

### Path B — manual

#### B1. Drain

```bash
OSD_ID=12
ceph osd crush reweight "osd.$OSD_ID" 0
```

`ceph osd out` also drains, but the host bucket keeps its weight, so data moves a second time when the OSD is purged.
Reweighting to 0 moves data once. On very small clusters `out` can also leave PGs stuck in `active+remapped`.

#### B2. Wait until it is empty

```bash
OSD_ID=12
until ceph osd safe-to-destroy "$OSD_ID"; do sleep 60; done
```

#### B3. Stop the daemon (on the OSD host)

```bash
OSD_ID=12
systemctl disable --now "ceph-osd@$OSD_ID"
```

A cephadm-managed daemon uses the unit `ceph-FSID@osd.ID` instead; from an admin host run `ceph orch daemon stop osd.ID`.

#### B4. Purge

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph osd safe-to-destroy` returned success for this ID, after the daemon was stopped.
> - [ ] `ceph osd tree` shows this ID `down`, and nothing else unexpected is `down`.

```bash
OSD_ID=12
ceph osd purge "$OSD_ID"
```

<a id="why-the-flag-is-dangerous"></a>
**Do not add `--yes-i-really-mean-it` here**, although most guides show it. It does not confirm the action; it skips
the safety check. In the lab we stopped an OSD that still held data:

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

> **UNVERIFIED** — this was observed on 19.2.3 only. On 20.2 and 21.2 the command still accepts the flag. If the
> command without the flag is refused, read the message: a `safe-to-destroy` refusal means wait, not force.

#### B5. Erase the device, only if it will be reused or leave the site

Run on the OSD host, after matching the LV to the OSD ID. `ceph-volume` refuses while the OSD unit runs.

```bash
OSD_ID=12
ceph-volume lvm list "$OSD_ID"
ceph-volume lvm zap --destroy --osd-id "$OSD_ID"
```

On a cephadm host prefix both with `cephadm ceph-volume --`. A zap is not certified sanitisation: use the drive's
secure erase or physical destruction when policy requires it.

#### B6. Clean up

Remove any `[osd.12]` section from `/etc/ceph/ceph.conf`, and per-OSD settings from the configuration database:

```bash
OSD_ID=12
ceph config dump | grep "osd.$OSD_ID " || true
rm -rf "/var/lib/ceph/osd/ceph-$OSD_ID"
```

The last command applies to package-based hosts; the directory is a small tmpfs for BlueStore. Unmount it first if
`mount` still lists it.

## 10. Expected output

Before the drain, the check refuses. After it, the check passes and the purge acts without a prompt.

Lab output (19.2.3):

```text
$ ceph osd safe-to-destroy 4
Error EBUSY: OSD(s) 4 have 99 pgs currently mapped to them.
$ ceph osd crush reweight osd.4 0
reweighted item id 4 name 'osd.4' to 0 in crush map
$ ceph osd safe-to-destroy 4
OSD(s) 4 are safe to destroy without reducing data durability.
```

A running OSD cannot be purged, even with the flag: `Error EBUSY: osd.4 is not `down`.`

Illustrative output of `ceph orch osd rm status`:

```text
OSD  HOST         STATE                    PGS  REPLACE  FORCE  ZAP    DRAIN STARTED AT
12   ceph-osd-01  draining                 41   False    False  False  2026-12-22 10:15:02.123456
```

With `ceph osd destroy` (what `--replace` uses) the ID stays in the tree:

Lab output (19.2.3):

```text
 3    hdd  0.00980          osd.3  destroyed         0  1.00000
```

## 11. Validation

```bash
OSD_ID=12
ceph osd tree | grep -w "osd.$OSD_ID" || echo "not in the CRUSH map"
ceph auth get "osd.$OSD_ID"
ceph pg stat
ceph osd df tree
ceph orch ps --daemon-type osd
```

`ceph auth get` must fail with `ENOENT`, and all PGs must be `active+clean`.

## 12. Rollback

- **Draining:** `ceph orch osd rm stop`, or set the CRUSH weight back to its old value. Data moves back.
- **Purged, not zapped:** the data is still on the disk, but the OSD's ID and key are gone. Do not zap. Follow
  [accidental OSD removal](../../runbooks/accidental-osd-removal.md).
- **Zapped:** no rollback. Redundancy comes from the other replicas or shards only.

## 13. Escalation

Stop and escalate when `safe-to-destroy` still fails after recovery is finished, when PGs become `inactive`, or when any
object is `unfound`. Do not reach for `--force`. See [degraded PGs](../../runbooks/degraded-pgs.md).

## 14. Post-operation checks

- `ceph orch device ls` shows the disk in the state you intended, and no new OSD appeared on it.
- Set the OSD service managed again: `ceph orch set-managed`, after the spec is correct.
- Update capacity plans, the asset register and disk alerts.

## 15. Official references

- [cephadm OSD service: removing and replacing OSDs](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [Adding and removing OSDs (manual)](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/)
- [ceph-volume lvm zap](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/zap/)
- [ceph(8)](https://docs.ceph.com/en/umbrella/man/8/ceph/)
