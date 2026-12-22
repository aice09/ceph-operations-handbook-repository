---
title: "BlueStore DB and WAL: sizing, spillover and migration"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# BlueStore DB and WAL: sizing, spillover and migration

> **CRITICAL** — BlueFS migration moves OSD metadata between devices, and a source device is removed on success. The OSD
> must be stopped for the migration. A wrong target destroys the metadata on the source volume.

## 1. Purpose

Size the RocksDB (`block.db`) and write-ahead log (`block.wal`) devices for BlueStore OSDs, clear `BLUEFS_SPILLOVER`
warnings, and add or move a DB or WAL device with `ceph-bluestore-tool` and `ceph-volume`.

## 2. Scope

Sizing, spillover diagnosis, growing a DB logical volume, and attaching or migrating a DB or WAL device. New OSDs with a
shared DB are created through [add OSDs](add-osd.md). FileStore journals are in [FileStore to BlueStore](filestore-to-bluestore.md).

## 3. Applicable versions

Squid 19.2.x, Tentacle 20.2.x and Umbrella 21.2.x. `ceph-bluestore-tool bluefs-bdev-new-db`, `bluefs-bdev-new-wal`,
`bluefs-bdev-migrate` and `bluefs-bdev-expand` are in the 21.2.2 man page. The spillover health code and its
`bluestore_warn_on_bluefs_spillover` option are in 21.2.2.

## 4. Deployment method

cephadm for the normal path (`cephadm unit` and `cephadm shell --name osd.<id>` run the tool inside the OSD's
container). Package-based clusters run `ceph-bluestore-tool` on the host with the OSD stopped.

## 5. Prerequisites

- The DB or WAL device is an empty logical volume (LVM) or partition, of the size you chose in section 9.
- Redundancy is `active+clean` for PGs on the OSD, and `ceph osd ok-to-stop <id>` succeeds before you stop it.
- A recent backup of the cluster configuration. The migration touches only the OSD, but the rollback path is a rebuild.

## 6. Required privileges

`client.admin` for the health checks. Root on the OSD host, and access to the container runtime for `cephadm shell`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Migration to the wrong device or the wrong OSD | Low | OSD cannot start, metadata lost | Confirm `--path` and `--dev-target` with `show-label` first |
| Migration started while the OSD is running | Low | Corruption | Stop the OSD; the procedure requires it |
| Undersized DB keeps spilling onto slow media | High | Lower metadata performance | Size per section 9; check `bluefs-stats` |
| Losing redundancy during the stop | Medium | Degraded PGs | `ceph osd ok-to-stop` gate, one OSD at a time |
| A new DB device larger than needed wastes SSD space | Low | Other OSDs short of DB space | Use `db_slots` to slice shared devices |

## 8. Pre-operation health checks

```bash
OSD_ID=76
ceph health detail | grep -i bluefs
ceph osd ok-to-stop $OSD_ID
ceph osd metadata $OSD_ID | grep -i -E "bluefs|objectstore|bluestore_bdev"
ceph -s
```

## 9. Procedure

### Step 1 — Size the DB

The sizing guidance in the BlueStore configuration reference is:

- At least **2.5 %** of the `block` device when the DB is offloaded to a faster device.
- At least **4 %** for RGW workloads, because RGW stores many omap keys in the DB.
- About **1 % to 2 %** for RBD workloads.
- Older releases (before Squid) did not compress RocksDB, so they needed larger offload shares.
- A DB that is not offloaded needs no separate device; BlueStore colocates DB and WAL on `block`.

Example: a 10 TB `block` device with RGW on it needs at least 400 GB of DB space.

The orchestrator equivalent for a shared DB device is `db_slots` in an OSD spec, and `block_db_size` to pin the DB size
for each OSD. Field names are verified in the OSD service page; see [add OSDs](add-osd.md).

### Step 2 — Diagnose spillover

`BLUEFS_SPILLOVER` means that RocksDB data has moved from the DB device to the slow device. It is not an error by
itself, but it means the DB is too small for the workload.

```bash
ceph health detail | grep BLUEFS_SPILLOVER
```

`Lab output (19.2.3)`: the spillover warning on a lab OSD with a 128 MiB DB:

```text
[WRN] BLUEFS_SPILLOVER: 1 OSD(s) experiencing BlueFS spillover
     osd.3 spilled over 255 MiB metadata from 'db' device (49 MiB used of 128 MiB) to slow device
```

Mute the alert per OSD only when you have decided not to add space: `ceph config set osd.76 bluestore_warn_on_bluefs_spillover false`.
Do not mute it cluster-wide.

### Step 3 — Attach a new DB device to an OSD that has none

Stop the OSD first, then attach. `ceph-volume lvm new-db` fails if the OSD already has a DB.

```bash
OSD_ID=76
CEPH_FSID=REPLACE_WITH_CLUSTER_FSID     # ceph fsid
OSD_FSID=REPLACE_WITH_OSD_FSID          # from ceph-volume lvm list on the host
cephadm unit --fsid $CEPH_FSID --name osd.$OSD_ID stop
cephadm shell --fsid $CEPH_FSID --name osd.$OSD_ID -- \
  ceph-volume lvm new-db --osd-id $OSD_ID --osd-fsid $OSD_FSID --target vgdb/db-76
cephadm unit --fsid $CEPH_FSID --name osd.$OSD_ID start
```

Read `OSD_FSID` from `ceph-volume lvm list` on the host, not from memory. The FSID is the one the OSD was created with.

### Step 3b — Attach a WAL device to an OSD that has none

Stop the OSD first. `ceph-volume lvm new-wal` attaches the logical volume as the WAL and fails if the OSD already has a
DB attached (`ceph-volume/lvm/newwal.rst`):

```bash
cephadm unit --fsid $CEPH_FSID --name osd.$OSD_ID stop
cephadm shell --fsid $CEPH_FSID --name osd.$OSD_ID -- \
  ceph-volume lvm new-wal --osd-id $OSD_ID --osd-fsid $OSD_FSID --target vgwal/wal-76
cephadm unit --fsid $CEPH_FSID --name osd.$OSD_ID start
```

### Step 4 — Grow a DB that is already attached

After you extend the logical volume (`lvextend`), tell BlueFS about the new size while the OSD is stopped:

```bash
cephadm unit --fsid $CEPH_FSID --name osd.$OSD_ID stop
cephadm shell --fsid $CEPH_FSID --name osd.$OSD_ID -- \
  ceph-bluestore-tool bluefs-bdev-expand --path /var/lib/ceph/osd/ceph-$OSD_ID
cephadm unit --fsid $CEPH_FSID --name osd.$OSD_ID start
```

`Lab output (19.2.3)`: `bluefs-bdev-expand` on a lab OSD, which expanded its DB device to 1 GiB:

```text
1 : Expanding to 0x40000000(1 GiB)
1 : size updated to 0x40000000(1 GiB)
2 : nothing to do, skipped
```

### Step 5 — Move the DB to a larger device

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph osd ok-to-stop $OSD_ID` succeeded, and the PGs on this OSD are `active+clean`.
> - [ ] `show-label` on the source and target devices shows the OSD's own `osd_uuid`, and the target is empty.
> - [ ] A verified copy of the OSD's configuration and keys is saved outside the host.
> - [ ] Data-loss consequence accepted: `ceph-volume lvm migrate` removes the source DB volume on success. If it fails
>       midway, the OSD may not start and must be rebuilt by [recreate an OSD](recreate-osd.md).

```bash
OSD_FSID=REPLACE_WITH_OSD_FSID          # from ceph-volume lvm list on the host
cephadm unit --fsid $CEPH_FSID --name osd.$OSD_ID stop
cephadm shell --fsid $CEPH_FSID --name osd.$OSD_ID -- \
  ceph-volume lvm migrate --osd-id $OSD_ID --osd-fsid $OSD_FSID --from db --target vgdb/db-76-new
cephadm unit --fsid $CEPH_FSID --name osd.$OSD_ID start
```

The replacement rules in `ceph-volume/lvm/migrate.rst`: if the source list has a DB volume, the target replaces it; if it
has a WAL volume, the target replaces that; if the source list has only the slow (data) volume, the operation is refused
and you must attach the device with `ceph-volume lvm new-db` (Step 3) instead. The raw equivalent,
`ceph-bluestore-tool bluefs-bdev-migrate`, is documented in the ceph-bluestore-tool man page; use it only if
`ceph-volume` is unavailable, and check `show-label` on the devices first.

Check the migrated OSD with `ceph health detail` (section 11) before you move on to the next OSD. Do not run the command again
on the same OSD if it reports an error.

## 10. Expected output

After migration, `ceph health detail` no longer lists `BLUEFS_SPILLOVER` for the OSD, and `ceph osd metadata $OSD_ID`
reports the new DB size.

## 11. Validation

```bash
ceph health detail | grep -i bluefs        # nothing for this OSD
ceph osd tree | grep -w "osd.$OSD_ID"      # up, in
ceph orch ps --daemon-type osd | grep "osd.$OSD_ID"
ceph -s                                     # active+clean after recovery
```

To confirm DB usage afterwards, run `ceph-bluestore-tool bluefs-stats --path /var/lib/ceph/osd/ceph-$OSD_ID` on the
stopped OSD (the man page lists `bluefs-stats` with `--path`; whether it also works on a running OSD is
**UNVERIFIED**, so use it with the OSD stopped).

## 12. Rollback

- Before the migration step: restart the OSD with `cephadm unit ... start`. Nothing has changed.
- After a successful migration: the old DB volume is gone. Reverting means another migration to a DB device of the
  old size, which is more work than the original change.
- After a failed migration: do not run the command again. Collect `ceph-bluestore-tool fsck` output and escalate.

## 13. Escalation

`ceph-bluestore-tool fsck` or the OSD failing to start after migration, `BLUEFS_AVAILABLE_SPACE` or
`BLUEFS_LOW_SPACE` that does not clear, or `BLUESTORE_*` errors. Go to [OSD down](../../runbooks/osd-down.md) and
involve the storage owner before any rebuild.

## 14. Post-operation checks

- Record DB size, device and date in the change log.
- Watch `BLUEFS_SPILLOVER` on the other OSDs of the same host: they likely need the same sizing.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/configuration/bluestore-config-ref/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph-bluestore-tool/>
- <https://docs.ceph.com/en/umbrella/ceph-volume/lvm/newdb/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
