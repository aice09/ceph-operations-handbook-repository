---
title: "Replace a failed disk"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Replace a failed disk

> **CRITICAL** — removes an OSD's data from the cluster and zaps the device. Done in the wrong order, it reduces
> redundancy for every PG on that OSD and can lose data.

## 1. Purpose

Swap a failed drive and bring a new OSD up under the **same OSD ID**, so CRUSH placement and any ID-based configuration
stay the same.

## 2. Scope

One OSD on one device. Several disks on one host follow the same steps, one at a time, after each one has backfilled.
Adding new disks is in [add OSDs](add-osd.md). Removing an OSD without replacing it is in
[remove an OSD](../removal/remove-osd.md).

## 3. Applicable versions

Squid 19.2.x, Tentacle 20.2.x and Umbrella 21.2.x. `ceph orch osd rm --replace` keeps the OSD ID by setting the
`destroyed` flag instead of removing the OSD from CRUSH.

## 4. Deployment method

cephadm (Path A, `orch osd rm --replace`). Package-based clusters use the manual path in section 9, Path B.

## 5. Prerequisites

- The OSD is not the last healthy copy of any PG. Check with `ceph osd ok-to-stop` and `ceph osd safe-to-destroy`.
- A new device of at least the same size, or a size that the spec accepts, is in the chassis.
- The OSD's host is `online` in `ceph orch host ls`.
- Spare capacity exists in the failure domain, so backfill has somewhere to go (`ceph osd df tree`).

## 6. Required privileges

`client.admin` from a `cephadm shell` on an admin host. Root on the OSD host for the physical swap and for Path B.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| `--force` used on an OSD that still holds PGs that are not replicated elsewhere | Low | Data loss or PGs `down` | Never use `--force` unless the OSD is already dead and section 9 confirms it has no other copy |
| Zapping the wrong device | Low | Loss of a healthy OSD | Match the serial number and `ceph device info` to the host and path before zap |
| Second disk fails during backfill | Medium | Degraded or inactive PGs | Replace one disk at a time, and wait for `active+clean` |
| Recreated OSD does not get the old ID | Medium | CRUSH and config mismatch | Keep the spec matching the new disk; check `ceph orch osd rm status` |
| Backfill saturates clients | High | Latency | Use the quiet window; see [flags and weights](osd-flags-and-weights.md) |

## 8. Pre-operation health checks

```bash
OSD_ID=12
ceph -s
ceph health detail
ceph osd ok-to-stop $OSD_ID
ceph device ls-by-daemon osd.$OSD_ID
```

`ceph osd ok-to-stop` answers whether stopping the OSD reduces data availability. It is the gate. `HEALTH_OK` alone
does not allow the swap: check redundancy and capacity too.

## 9. Procedure

### Step 1 — Confirm the device and the OSD

Find the device name and serial number for the OSD, and check that the device is the one that failed:

```bash
OSD_ID=12
HOST=ceph-osd-01
ceph osd find osd.$OSD_ID
ceph device ls-by-host $HOST
```

Blink the LED for the physical swap, if the enclosure supports it:

```bash
ceph device light on EXAMPLE_HDD_0003 ident
```

### Step 2 — Mark the OSD out and let it drain (if it is still up)

If the OSD is `up` and `in` and the disk is failing but still readable, drain it first. This keeps the data redundant
while the copies move.

```bash
ceph osd out $OSD_ID
while ! ceph osd safe-to-destroy $OSD_ID; do sleep 60; done
```

`Lab output (19.2.3)`: the drain loop on a lab OSD, which was still busy at first:

```text
Error EBUSY: OSD(s) 3 have 150 pgs currently mapped to them.
marked out osd.3.
Error EBUSY: OSD(s) 3 have 44 pgs currently mapped to them.
OSD(s) 3 are safe to destroy without reducing data durability.
```

`Lab output (19.2.3)`: `ceph osd safe-to-destroy` on an OSD whose PGs were still peering. The answer is an error, not a yes:

```text
Error EAGAIN: OSD(s) 2 have no reported stats, and not all PGs are active+clean; we cannot draw any conclusions.
```

If the OSD is already `down` and cannot be restarted, skip to Step 3. `safe-to-destroy` will not return success while
the PGs have no other copy.

### Step 3 — Stop the OSD and replace it with `--replace`

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph osd ok-to-stop $OSD_ID` returned success, or the OSD is already dead and no PG depends on it alone.
> - [ ] `ceph osd safe-to-destroy $OSD_ID` returned success, or the OSD is dead and `ceph pg dump_stuck` shows no
>       `incomplete` or `down` PG that lists this OSD.
> - [ ] The device to be removed is confirmed by serial number, host and path.
> - [ ] There is spare capacity in the failure domain (`ceph osd df tree`).
> - [ ] Data-loss consequence accepted: `--force` is **not** used unless the OSD is already gone.

Schedule the replacement. `--replace` drains the PGs, then sets the OSD to `destroyed` and keeps its ID:

```bash
ceph orch osd rm $OSD_ID --replace
ceph orch osd rm status
```

Illustrative output:

```text
OSD_ID  HOST         STATE                    PG_COUNT  REPLACE  FORCE  STARTED_AT
12      ceph-osd-01  draining                 17        True     False  2026-12-23 10:02:11
```

Wait until the state is `done, waiting for purge` and PG_COUNT is 0.

`Lab output (19.2.3)`: `ceph osd tree` after the OSD was destroyed. The ID and the CRUSH position stay in the map:

```text
ID  CLASS  WEIGHT   TYPE NAME      STATUS     REWEIGHT  PRI-AFF
-3         0.02939      host vm
 1    hdd  0.00980          osd.1         up   1.00000  1.00000
 2    hdd  0.00980          osd.2  destroyed   1.00000  1.00000
```

### Step 4 — Remove the old data from the device

`ceph orch device zap` erases the device's data. The orchestrator refuses to run it without `--force`, and that flag is
the confirmation that the erase is intended. Before you zap, make sure cephadm will not redeploy an OSD onto the disk:
set the OSD service spec to `unmanaged: true` (or pull the disk from the slot). Zap only the failed device, and only
after you have matched its serial number to the host and path:

```bash
ceph orch device zap $HOST /dev/sdb --force
```

Do not run zap on a device that still belongs to a running OSD.

### Step 5 — Insert the new disk and let cephadm create the OSD

The OSD is created when the new disk matches an OSD service spec, and it takes the destroyed ID. Check first:

```bash
ceph orch apply osd --all-available-devices --dry-run      # or your spec with --dry-run
ceph orch device ls --hostname=$HOST --wide --refresh
```

If the dry run shows the new device with the old ID, apply the spec. Otherwise add the device explicitly with the same
ID (Path A below).

Path A (orchestrator, the ID is reused automatically when the spec matches):

```bash
ceph orch apply -i /root/osd-spec.yml
```

Path B (package-based, manual, same ID):

```bash
ceph osd destroy $OSD_ID --yes-i-really-mean-it   # only if the OSD is not already destroyed
ceph-volume lvm create --bluestore --data /dev/sdb --osd-id $OSD_ID
```

`Lab output (19.2.3)`: `ceph osd destroy` on an OSD that still held PGs. The guard refuses until the flag is given:

```text
$ ceph osd destroy 2
Error EBUSY: OSD(s) 2 have 120 pgs currently mapped to them.
You can proceed by passing --force, but be warned that this will likely mean real, permanent data loss.
$ ceph osd destroy 2 --yes-i-really-mean-it
destroyed osd.2
```

`ceph osd destroy` removes the OSD's cephx key and config-key data, and makes the old data unreadable. Use it only after
Step 3 completed for this OSD, never on a healthy OSD you still want.

`ceph osd purge` is different: it also removes the OSD ID and its CRUSH position. This runbook does not use purge, because a replacement must keep the ID.

### Shared DB or WAL device

When a failed device holds the DB or WAL of several OSDs, replacing it destroys all of them. The orchestrator asks first and
lists the OSDs that will be destroyed:

```bash
HOST=ceph-osd-01
DEV=/dev/nvme0n1
ceph orch device replace $HOST $DEV
```

Illustrative output (the first answer, before the flag is given; the wording is the one the cephadm module raises):

```text
Error EINVAL: /dev/nvme0n1 is a shared device.
Replacing /dev/nvme0n1 implies destroying OSD(s): ['0', '1'].
Please, *be very careful*, this can be a very dangerous operation.
If you know what you are doing, pass --yes-i-really-mean-it
```

Compare the listed OSDs with your list, and only then repeat the command with `--yes-i-really-mean-it`. The check comes from the
cephadm module of 21.2.2. Each listed OSD then follows the procedure in Step 3 for that OSD.

## 10. Expected output

Illustrative output of ceph osd tree after the swap:

```text
ID  CLASS  WEIGHT   TYPE NAME          STATUS  REWEIGHT  PRI-AFF
 12    hdd   10.91250          osd.12         up   1.00000  1.00000
```

Backfill of the new OSD appears in `ceph -s` as `misplaced` or `degraded` objects, then clears.

`Lab output (19.2.3)`: `ceph -s` while the replacement OSD backfilled:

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
ceph osd tree | grep -w "osd.$OSD_ID"        # up, in, same ID
ceph orch ps --daemon-type osd | grep "osd.$OSD_ID"
ceph device ls-by-daemon osd.$OSD_ID          # the new serial number
ceph -s                                       # active+clean when backfill ends
```

## 12. Rollback

- Before Step 3 finishes: `ceph orch osd rm stop $OSD_ID` cancels the queued removal, and `ceph osd in $OSD_ID` restores
  the OSD to service.
- After the OSD is destroyed: there is no undo. The data on the old device is gone, and the OSD must be re-created
  ([recreate an OSD](recreate-osd.md)). The cluster backfills the copies from the surviving replicas.

## 13. Escalation

Any PG becomes `incomplete`, `down` or `unfound` (see [inactive PGs](../../runbooks/inactive-pgs.md) and
[unfound objects](../../runbooks/unfound-objects.md)), the drain does not finish, or the new device is rejected.
Stop and involve the storage owner before any further zap.

## 14. Post-operation checks

- Check with `ceph device ls` that the failed device is no longer listed against the OSD. A stale device record can stay
  after the drive is removed; record it in the change log rather than editing the inventory by hand.
- Record the old serial, the new serial and the replacement date in the hardware log.
- Watch `ceph osd df tree` for the new OSD: it should fill to the same level as its peers within a few days.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/>
- <https://docs.ceph.com/en/umbrella/rados/operations/devices/>
- <https://docs.ceph.com/en/umbrella/ceph-volume/lvm/zap/>
