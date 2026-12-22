---
title: "NVMe and SSD replacement"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm; package-based (ceph-volume)"
verified: "2026-12-22"
---

# NVMe and SSD replacement

> **CRITICAL** — a dead DB/WAL device kills **every** OSD that uses it. Those OSDs cannot be repaired by giving them a new,
> empty DB. They must be rebuilt from other replicas.

## 1. Purpose

Replace flash devices that carry either whole OSDs or the DB/WAL of several HDD OSDs.

## 2. Scope

Failed and worn-out SSDs. A single flash OSD with its own data is handled like any disk:
[replace a disk](replace-disk.md).

## 3. Applicable versions

19.2, 20.2, 21.2.

## 4. Deployment method

cephadm; `ceph-volume` steps for package-based hosts.

## 5. Prerequisites

- The list of affected OSDs (step 1).
- Free capacity to rebuild all of them, or a decision to run degraded.
- A new device with power-loss protection and at least the same size.

## 6. Required privileges

`client.admin`, root on the host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| All OSDs behind the device lost together | Certain when it fails | Large recovery | Keep the group in one host; the failure domain must be `host` or higher |
| Second failure during the long rebuild | Medium | Inactive PGs | `high_recovery_ops`, no other maintenance |
| Whole batch wears out together | Medium | Several hosts fail in the same week | Replace on `percentage_used`, not on failure |

## 8. Pre-operation health checks

```bash
HOST=ceph-osd-01
ceph osd tree down
ceph pg dump_stuck inactive
ceph osd df tree
ceph device ls-by-host $HOST
```

## 9. Procedure

### Step 1 — Find every OSD on the device

```bash
DEVID=SAMSUNG_MZQL23T8_S64GEXAMPLE
ceph device info $DEVID
cephadm ceph-volume lvm list | grep -E "====|\[(db|wal)\]|devices"
```

### Step 2 — Is the device dead or only worn?

**Worn but readable: migrate.** Nothing has to be rebuilt. For each OSD, create a logical volume on the new device, then:

```bash
OSD_ID=12
OSD_FSID=$(ceph osd dump | awk -v o=osd.$OSD_ID '$1==o {print $NF}')
ceph osd set-group noout osd.$OSD_ID
cephadm unit --name osd.$OSD_ID stop
cephadm shell --name osd.$OSD_ID -- ceph-volume lvm migrate --osd-id $OSD_ID --osd-fsid $OSD_FSID \
  --from db wal --target vg_newdb/db-$OSD_ID
cephadm unit --name osd.$OSD_ID start
ceph osd unset-group noout osd.$OSD_ID
```

Use `--from db` if there is no separate WAL.

**Dead: the OSDs are gone.** In the lab an OSD whose DB file was missing aborted at start, and one with a damaged DB said:

`Lab output (19.2.3)`

```text
bluestore(.../osd.3) _open_db failed to prepare db environment:
 ** ERROR: osd init failed: (5) Input/output error
```

The main device's label was still readable, which can mislead: the object map was in RocksDB, so the data on the HDD is
no longer usable.

### Step 3 — Confirm

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The affected OSD list was checked with both `ceph device info` and `ceph-volume lvm list`.
> - [ ] The device really is unreadable, also in another slot.
> - [ ] No PG is `down`, `incomplete` or unfound without these OSDs.

### Step 4 — Destroy and rebuild the group

cephadm does the whole group at once and keeps the IDs:

```bash
HOST=ceph-osd-01
DEV=/dev/nvme0n1
ceph orch device replace $HOST $DEV
```

The first answer lists the OSDs that will be destroyed. Compare it with your list, then repeat with the flag:

`Illustrative output`

```text
Error EINVAL: /dev/nvme0n1 is a shared device.
Replacing /dev/nvme0n1 implies destroying OSD(s): ['0', '1'].
Please, *be very careful*, this can be a very dangerous operation.
If you know what you are doing, pass --yes-i-really-mean-it
```

```bash
HOST=ceph-osd-01
DEV=/dev/nvme0n1
ceph orch device replace $HOST $DEV --yes-i-really-mean-it
```

It still refuses when the OSDs are not safe to destroy. If the device no longer answers at all, cephadm cannot find
it. Then remove the OSDs by ID:

```bash
ceph orch osd rm 0 1 2 3 --replace --force --zap
```

Package-based: `ceph osd destroy` and `ceph-volume lvm zap --destroy` for each OSD, then
`ceph-volume lvm batch --osd-ids 0 1 2 3 --db-devices /dev/nvme0n1 -- /dev/sda /dev/sdb /dev/sdc /dev/sdd`. Add
`--report` first to see the plan.

### Step 5 — Swap the device and rebuild

NVMe drives in hot-plug bays: check `nvme list`, light the LED, swap, then run `ceph orch device ls ceph-osd-01 --refresh`.
The OSD spec recreates the OSDs with new DB volumes.

## 10. Expected output

`ceph osd tree` shows the group as `destroyed`, then `up` with the same IDs. Recovery reads from every other host.

## 11. Validation

```bash
OSD_ID=12
ceph osd metadata $OSD_ID | grep -E '"(bluefs_dedicated_db|bluefs_db_devices|devices)"'
ceph health detail
ceph pg stat
```

`bluefs_dedicated_db` must be `1`. If it is `0`, the OSD was rebuilt without its DB on flash: fix the spec and
[recreate it](recreate-osd.md).

## 12. Rollback

Migration: move the DB back while the old device lives. Destruction: none.

## 13. Escalation

Escalate when PGs are inactive because the group spanned failure domains, or when a second device of the same model
fails.

## 14. Post-operation checks

- Compare `percentage_used` of all devices of the same age and schedule replacements in different weeks.
- Four to twelve HDDs per NVMe is a common ratio. Remember that it is also the number of OSDs you lose together.

## 15. Official references

- [Cephadm Operations](https://docs.ceph.com/en/umbrella/cephadm/operations/)
- [migrate](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/migrate/)
- [batch](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/batch/)
- [BlueStore Configuration Reference](https://docs.ceph.com/en/umbrella/rados/configuration/bluestore-config-ref/)
