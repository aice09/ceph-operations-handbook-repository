---
title: "Replace a failed disk"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm; package-based (ceph-volume)"
verified: "2026-12-22"
---

# Replace a failed disk

> **CRITICAL** — this destroys the OSD's data and its keys. Clients see extra latency during backfill. If another copy
> of the same PGs is already missing, it can destroy the last one.

## 1. Purpose

Swap a failed disk and give the new one the same OSD ID, so that CRUSH does not change and data moves once, not twice.

## 2. Scope

One data disk that carries one OSD. For a DB/WAL device shared by several OSDs use
[NVMe/SSD replacement](nvme-ssd-replacement.md). For two or more failed disks read
[multiple disk failures](multiple-disk-failures.md) first. To shrink the cluster use
[remove an OSD](../removal/remove-osd.md).

## 3. Applicable versions

19.2, 20.2 and 21.2. `ceph orch device replace` exists in all three; it handles LVM-based OSDs only.

## 4. Deployment method

Method A is cephadm. Method B is `ceph-volume` on package-based hosts.

## 5. Prerequisites

- The disk is proven bad: [failed-disk identification](failed-disk-identification.md).
- You have its serial number and slot, and a new disk of at least the same size and the same class.
- You know the OSD service spec and whether it is managed: `ceph orch ls osd --export`.

## 6. Required privileges

`client.admin` (or `mgr` and `mon` write), root on the OSD host, physical access.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wrong disk pulled | Medium | Second failure, possible inactive PGs | Match the serial, not the slot or `sdX` |
| Last good copy destroyed | Low | Permanent data loss | `safe-to-destroy` must pass |
| Orchestrator builds an OSD on the wrong disk | Medium | Unplanned data movement | Dry-run the spec, or set it unmanaged |
| Backfill hurts clients | Medium | Latency | [Tune recovery](recovery-backfill-tuning.md) |

## 8. Pre-operation health checks

```bash
OSD_ID=12
ceph -s
ceph health detail
ceph osd df tree
ceph osd safe-to-destroy $OSD_ID
ceph pg ls-by-osd $OSD_ID | head
```

Stop when any PG is `down`, `incomplete` or has unfound objects, or when another OSD is down in a different failure
domain. Also check that the remaining OSDs stay below the nearfull ratio once they have absorbed this one.

## 9. Procedure

### Step 1 — Let the cluster heal first

Ceph marks a down OSD `out` after `mon_osd_down_out_interval` (10 minutes) and rebuilds the copies elsewhere. If the
OSD still runs but the disk is dying, start the same thing by hand:

```bash
OSD_ID=12
ceph osd out $OSD_ID
while ! ceph osd safe-to-destroy $OSD_ID; do sleep 60; done
```

`Lab output (19.2.3)`

```text
Error EBUSY: OSD(s) 3 have 150 pgs currently mapped to them.
marked out osd.3.
Error EBUSY: OSD(s) 3 have 44 pgs currently mapped to them.
OSD(s) 3 are safe to destroy without reducing data durability.
```

> This loop never ends in a cluster that has exactly as many failure domains as replicas: with three hosts and
> `size=3` there is nowhere to rebuild. In the lab, an OSD marked `out` in a 3-OSD, size-3 cluster kept all its PGs.
> There, accept running with two copies, confirm that every PG is `active+undersized` with **no other** OSD down, and
> replace the disk without delay.

### Step 2 — Confirm

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph osd find` names this host, and the serial number matches the disk that failed.
> - [ ] `ceph osd safe-to-destroy` passed, or the disk is already dead and every PG is active on the remaining OSDs.
> - [ ] No PG is `down`, `incomplete` or `unfound`.
> - [ ] If the OSD is encrypted: you accept that its LUKS key is deleted with it.

### Step 3A — cephadm

```bash
OSD_ID=12
ceph orch osd rm $OSD_ID --replace
ceph orch osd rm status
```

`--replace` drains the OSD, then marks it `destroyed` and keeps its ID and CRUSH position. Without it the OSD is purged.
Add `--force` only when the daemon is already dead: it skips both the drain and the safety check.

`Lab output (19.2.3)` — the tree after an OSD has been destroyed:

```text
ID  CLASS  WEIGHT   TYPE NAME      STATUS     REWEIGHT  PRI-AFF
-3         0.02939      host vm
 1    hdd  0.00980          osd.1         up   1.00000  1.00000
 2    hdd  0.00980          osd.2  destroyed   1.00000  1.00000
```

Light the LED, swap the disk, turn the LED off:

```bash
DEVID=SEAGATE_ST16000NM_ZL2EXAMP
ceph device light on $DEVID fault
ceph device light off $DEVID fault
```

Then let the spec claim the new disk:

```bash
HOST=ceph-osd-01
ceph orch device ls $HOST --refresh
ceph orch ls osd --export > osd-spec.yaml
ceph orch apply -i osd-spec.yaml --dry-run
```

A managed spec that matches the disk builds the OSD on its own and reuses the destroyed ID on that host. When the
service is unmanaged, create it by hand:

```bash
HOST=ceph-osd-01
DEV=/dev/sdf
ceph orch daemon add osd $HOST:$DEV
```

If the new disk was used before, `ceph orch device ls` shows it as not available. Erase it only after checking its serial:

```bash
HOST=ceph-osd-01
DEV=/dev/sdf
ceph orch device zap $HOST $DEV --force
```

One-command variant for a disk that is still readable: `ceph orch device replace $HOST $DEV`. It refuses while the OSD is
not safe to destroy and marks the disk `Is being replaced`, so the orchestrator does not reuse it too early. Clear that
mark with `--clear`.

### Step 3B — ceph-volume (package-based)

```bash
OSD_ID=12
DEV=/dev/sdf
systemctl stop ceph-osd@$OSD_ID
ceph osd destroy $OSD_ID --yes-i-really-mean-it
umount /var/lib/ceph/osd/ceph-$OSD_ID
# swap the disk here, then check the serial of the new one
smartctl -i $DEV
ceph-volume lvm create --osd-id $OSD_ID --data $DEV
```

For a used disk, run `ceph-volume lvm zap --destroy $DEV` before `create`. When the OSD had its DB on an SSD, reuse or
recreate that logical volume and add `--block.db vg_db/db-12`.

> `ceph osd destroy` and `ceph osd purge` first check that the OSD is safe to destroy, but **`--yes-i-really-mean-it`
> skips that check**. Run the command once without the flag and read the answer.

`Lab output (19.2.3)`

```text
$ ceph osd destroy 2
Error EBUSY: OSD(s) 2 have 120 pgs currently mapped to them.
You can proceed by passing --force, but be warned that this will likely mean real, permanent data loss.
$ ceph osd destroy 2 --yes-i-really-mean-it
destroyed osd.2
```

## 10. Expected output

The OSD returns with the same ID and CRUSH weight, and backfill starts:

`Lab output (19.2.3)`

```text
    pgs:     160/783 objects degraded (20.434%)
             72 active+undersized
             63 peering
             48 active+undersized+degraded
  io:
    recovery: 11 MiB/s, 0 keys/s, 18 objects/s
```

## 11. Validation

```bash
OSD_ID=12
ceph osd tree
ceph osd metadata $OSD_ID | grep -E '"(devices|device_ids|bluefs_dedicated_db|rotational)"'
ceph osd df $OSD_ID
ceph pg stat
```

All PGs are `active+clean`, the device ID shows the new serial, and the device class is right.

## 12. Rollback

None after `destroy`: the key is gone and the PGs have moved on. Before it, `ceph orch osd rm stop 12` cancels a queued
removal and `ceph osd in 12` undoes `out`. The disk contents stay readable until zap; see
[accidental OSD removal](../../runbooks/accidental-osd-removal.md).

## 13. Escalation

Escalate when `safe-to-destroy` fails for reasons you cannot explain, when a second disk fails during backfill
([multiple OSD failures](../../runbooks/multiple-osd-failures.md)), or when recovery makes no progress for an hour.

## 14. Post-operation checks

- Remove leftover flags: `ceph osd dump | grep flags`.
- Restore the spec if you set it unmanaged, and any changed recovery profile.
- Watch SMART on the new disk for a week and log the failed serial for the vendor return.
- Wipe or shred the old disk as your data policy requires. An unencrypted OSD disk contains readable customer data.

## 15. Official references

- [List Devices](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [Cephadm Operations](https://docs.ceph.com/en/umbrella/cephadm/operations/)
- [Adding/Removing OSDs](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/)
- [prepare](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/prepare/)
