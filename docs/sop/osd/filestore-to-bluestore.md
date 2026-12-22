---
title: "Convert FileStore OSDs to BlueStore"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Convert FileStore OSDs to BlueStore

> **CRITICAL** — the conversion destroys each old OSD's data and re-creates the OSD on the same device. One host or one OSD
> at a time, and only with the cluster `active+clean`. FileStore is **not supported from Reef**: a cluster must be
> converted before it upgrades to Reef or later.

## 1. Purpose

Move every FileStore OSD to BlueStore, so the cluster can upgrade to Reef, Tentacle or Umbrella and so that no FileStore
data remains.

## 2. Scope

FileStore OSDs only. New OSDs are BlueStore already. Changing the RocksDB or WAL layout of a BlueStore OSD is in
[BlueStore DB and WAL](bluestore-db-wal.md).

## 3. Applicable versions

- **Squid 19.2.x:** FileStore is deprecated. Release notes say a deprecation warning (`OSD_FILESTORE`) is expected when a
  FileStore cluster upgrades from Quincy to Squid, and the warning can be muted temporarily.
- **Reef and later, including Tentacle 20.2.x and Umbrella 21.2.x:** FileStore is not supported. The release notes state
  "FileStore is not supported in Reef". The upgrade to Reef or later must not start while FileStore OSDs exist.

> **UNVERIFIED** — whether any Tentacle 20.2.x or Umbrella 21.2.x release still starts an existing FileStore OSD. The
> 21.2.2 doc tree states it is not supported; confirm on a test cluster before you rely on it.

## 4. Deployment method

Any. The steps use `ceph-volume` (on the host) and `cephadm unit --fsid … --name osd.N stop` on the host for cephadm daemons. Package-based clusters
use `systemctl`.

## 5. Prerequisites

- Cluster redundancy is healthy: `active+clean`, and enough free capacity to move one OSD's data (or one host's data).
- A spare device for each conversion, or a spare host for the whole-host strategy.
- The change is planned in a window with `noout` and recovery flags understood (see [flags and weights](osd-flags-and-weights.md)).

## 6. Required privileges

`client.admin`, and root on the OSD hosts.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Converting an OSD while another is down in the same failure domain | Medium | PGs inactive or data loss | Convert only when `ceph osd ok-to-stop` passes; one failure domain at a time |
| Zapping the wrong device | Low | Loss of a healthy OSD | Confirm the device with `mount` and `ceph osd metadata` before zap |
| Per-OSD copy on an encrypted OSD | Low | Cannot create the new OSD | The per-OSD copy method does not work with dm-crypt (section 9, Strategy C) |
| Data movement saturates clients | High | Latency | Stagger hosts; use `norebalance` during the stop-and-create step |
| Conversion takes weeks on a large cluster | High | Mixed OSD types for a long time | Plan the window; each step is restartable |

## 8. Pre-operation health checks

```bash
OSD_ID=REPLACE_WITH_OSD_ID              # one FileStore OSD, used by the checks below
ceph health detail | grep -i filestore
ceph osd count-metadata osd_objectstore
ceph osd metadata $OSD_ID | grep osd_objectstore
ceph -s
ceph osd ok-to-stop $OSD_ID
```

`ceph osd count-metadata osd_objectstore` gives the number of OSDs per object store. The metadata command shows the store
of one OSD.

## 9. Procedure

Choose one strategy:

- **Strategy A, mark out and replace (simplest).** One OSD at a time. Each OSD's data is copied twice over the network.
- **Strategy B, whole host.** Needs an empty host or enough free space to empty one host. Each byte crosses the network once.
- **Strategy C, per-OSD copy.** Needs a spare device on every host. Tooling is user-contributed and not supported. Not for
  encrypted OSDs.

### Strategy A — mark out, drain, replace, repeat

#### Step A1 — Drain one OSD

```bash
ID=12
ceph osd out $ID
while ! ceph osd safe-to-destroy $ID; do sleep 60; done
```

#### Step A2 — Stop the OSD (cephadm)

```bash
cephadm unit --fsid REPLACE_WITH_CLUSTER_FSID --name osd.$ID stop
```

Package-based: `systemctl kill ceph-osd@$ID`.

#### Step A3 — Find the device and unmount (package-based or host view)

```bash
mount | grep /var/lib/ceph/osd/ceph-$ID
umount /var/lib/ceph/osd/ceph-$ID
```

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph osd safe-to-destroy $ID` succeeded: no PG depends on this OSD.
> - [ ] The OSD is `down` and `out`, and its device is the one found in Step A3.
> - [ ] `ceph osd metadata $ID | grep osd_objectstore` shows `filestore`.
> - [ ] Data-loss consequence accepted: zap erases the old FileStore data on that device. After destroy, the OSD
>       ID's old data cannot be recovered.

#### Step A4 — Zap, destroy the ID, and create the BlueStore OSD with the same ID

```bash
DEV=/dev/sdb
ceph-volume lvm zap $DEV
ceph osd destroy $ID --yes-i-really-mean-it
ceph-volume lvm create --bluestore --data $DEV --osd-id $ID
```

Repeat for the next OSD. Do not start the next one until `ceph -s` shows `active+clean` again.

### Strategy B — whole host

#### Step B1 — Prepare an empty host

With a new host, add it as a CRUSH bucket outside the root, and install the Ceph packages on it:

```bash
NEWHOST=ceph-osd-new-01
ceph osd crush add-bucket $NEWHOST host
```

With an existing host that has room to empty, unlink it from the root instead:

```bash
OLDHOST=ceph-osd-01
ceph osd crush unlink $OLDHOST default
```

Use the immediate ancestor of the host (`default` or a rack name) in the `unlink` command.

#### Step B2 — Provision BlueStore on the new host and swap

```bash
ceph-volume lvm create --bluestore --data /dev/sdb       # on the new host, for each device
ceph osd crush swap-bucket $NEWHOST $OLDHOST
```

`swap-bucket` moves the old host's data to the new host's OSDs. The swap starts data migration; it does not change the
data copies.

#### Step B3 — Wait, stop, purge, wipe

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph osd safe-to-destroy $(ceph osd ls-tree $OLDHOST)` succeeds for every OSD on the old host.
> - [ ] Every old OSD on `$OLDHOST` is confirmed FileStore, and its device list is recorded.
> - [ ] Data-loss consequence accepted: purge removes the OSD IDs and CRUSH positions, and zap erases the devices.

```bash
while ! ceph osd safe-to-destroy $(ceph osd ls-tree $OLDHOST); do sleep 60; done
for osd in $(ceph osd ls-tree $OLDHOST); do
  ceph osd purge $osd --yes-i-really-mean-it
done
DEV=REPLACE_WITH_OLD_DEVICE_PATH        # set per old device, e.g. /dev/sdb, and repeat for each device
ceph-volume lvm zap $DEV
```

The old host is now empty. Use it as the next new host.

### Strategy C — per-OSD copy (unsupported)

The FileStore data is copied with `ceph-objectstore-tool` onto a BlueStore OSD staged on a spare device. The steps are
not in the supported tooling: `ceph-volume` does not allocate a new BlueStore OSD without an OSD ID, and the procedure
is in a user-contributed script. Use it only in a lab, and only after the owner has accepted that it is unsupported.

## 10. Expected output

Illustrative output after Strategy A for one OSD:

Illustrative output of ceph osd count-metadata osd_objectstore:

```text
"bluestore": 118
```

The `filestore` count should reach zero before the upgrade to Reef or later.

## 11. Validation

```bash
ceph osd count-metadata osd_objectstore      # no filestore left
ceph health detail | grep -c OSD_FILESTORE   # 0
ceph -s                                      # active+clean
ceph versions
```

## 12. Rollback

- Before Step A4: restart the old OSD (`cephadm unit --fsid REPLACE_WITH_CLUSTER_FSID --name osd.$ID start`, or `systemctl start ceph-osd@$ID`) if its data
  is still intact. Strategy A has no way to put the old data back after zap.
- After the zap: the old FileStore OSD is gone. The cluster rebuilds the copies from the other replicas; see
  [degraded recovery](../../runbooks/degraded-recovery.md) if it cannot.
- Strategy B: `ceph osd crush link $OLDHOST default` restores the host's place in the hierarchy before purge.

## 13. Escalation

Any PG goes inactive or `incomplete` during a conversion, the drain does not finish, or `OSD_FILESTORE` remains after
every FileStore OSD is gone. Stop and go to [inactive PGs](../../runbooks/inactive-pgs.md) and the storage owner.

## 14. Post-operation checks

- Remove the `OSD_FILESTORE` mute, if one was set: `ceph health unmute OSD_FILESTORE`.
- Re-check `ceph osd count-metadata osd_objectstore` at the end of the window.
- Update the inventory and the upgrade plan: the cluster can now move to Reef or later.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/bluestore-migration/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/releases/reef/>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/>
