---
title: "Add OSDs"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Add OSDs

> **CAUTION** — creates OSDs and starts data movement onto them. Clients can see slower I/O while backfill runs.

## 1. Purpose

Add new disks to a cluster as BlueStore OSDs, either declaratively with an OSD service specification (cephadm) or
one device at a time (cephadm or package-based).

## 2. Scope

New OSDs on hosts that already run in the cluster. Replacing a failed disk is in
[replace a failed disk](replace-failed-disk.md), and re-creating an OSD ID is in [recreate an OSD](recreate-osd.md).
Adding whole hosts is in the [scale-out SOP](../lifecycle/scale-out.md).

## 3. Applicable versions

Squid 19.2.x, Tentacle 20.2.x and Umbrella 21.2.x. The `--crush-device-class` option of `ceph-volume lvm create` and the
OSD specification fields listed in section 9 are in the Umbrella 21.2.2 source. The spec fields were not diffed against
Squid 19.2.x and Tentacle 20.2.x.

> **UNVERIFIED** — whether every OSD specification field in section 9 exists in Squid 19.2.x and Tentacle 20.2.x. Check
> with `ceph orch apply -i spec.yml --dry-run` on a test cluster of each release.

## 4. Deployment method

cephadm (orchestrator) is the normal path. Package-based clusters use `ceph-volume` on each host (section 9, Path C).

## 5. Prerequisites

- Cluster health is understood. `HEALTH_OK` alone is not enough: check `ceph health detail`, `ceph osd df tree` and `ceph df`.
- The new device is empty: no partitions, LVM state, file system or BlueStore label. A device that does not meet these
  conditions is not offered to cephadm.
- Each new device is at least 5 GB and shows `Yes` in the `AVAILABLE` column of `ceph orch device ls`.
- The host has enough free space for the data the new OSD will take. Adding OSDs moves data onto them.
- The `ceph-osd` package is **not** installed on cephadm hosts. The orchestrator warns that conflicts can arise.

## 6. Required privileges

`client.admin` (or an equivalent orchestrator admin) from a `cephadm shell` on an admin host. Root on the OSD host for
Path C.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Backfill saturates the network and disks | High | Client latency | Add in small batches, or pause data movement with `norebalance` (section 9, Step 4) |
| A spec matches more drives than intended | Medium | Unexpected OSDs on a shared disk, such as a boot disk | Run `--dry-run` first; set `unmanaged: true` while you edit |
| Device name changes after a reboot | Medium | OSD bound to the wrong disk | Use a spec with filters, and check the device by serial number |
| OSD goes `full` during backfill | Low | Writes block | Check `ceph osd df` before and after; see [nearfull and full](../../runbooks/nearfull-full.md) |
| An OSD is created on a disk that holds another cluster's data | Low | Data loss on the other cluster | Add only devices verified with `ceph orch device ls` |

## 8. Pre-operation health checks

```bash
ceph -s
ceph health detail
ceph osd df tree
ceph df
ceph orch device ls --wide --refresh
```

Save the current `ceph osd df tree` output. Stop if any PG is not `active+clean` and the cause is not known: adding OSDs
during recovery makes recovery longer.

## 9. Procedure

### Step 1 — Find the devices

```bash
HOST=ceph-osd-01
ceph orch device ls --hostname=$HOST --wide --refresh
```

Read the `REJECT REASONS` column for every device that is not available. Do not force a device the orchestrator rejects:
the reason is usually a partition table, a file system or an old OSD label.

Illustrative output:

```text
HOST        PATH      TYPE  DEVICE ID                 SIZE   AVAILABLE  REFRESHED  REJECT REASONS
ceph-osd-01 /dev/sdb  hdd   EXAMPLE_HDD_0001          10.9T  Yes        4m ago
ceph-osd-01 /dev/sdc  hdd   EXAMPLE_HDD_0002          10.9T  No         4m ago     Has a FileSystem
```

### Step 2 — Choose a path

- **Path A, declarative (recommended for many disks).** A service specification. cephadm creates OSDs on every matching
  device and keeps doing so when new matching disks appear.
- **Path B, one device.** `ceph orch daemon add osd`. The OSD is placed in the `osd.default` service, not in a spec.
- **Path C, package-based.** `ceph-volume` on the host. Use it only when the cluster does not use cephadm.

### Step 3A — Write and preview a specification

Write this YAML to `/root/osd-spec-hdd.yml` (with your editor or the Write tool; do not generate it inside a shell
heredoc). Always set `service_id`, as the orchestrator warns.

```yaml
service_type: osd
service_id: hdd_with_nvme_db
placement:
  host_pattern: 'ceph-osd-*'
spec:
  data_devices:
    rotational: 1
  db_devices:
    rotational: 0
  db_slots: 4
  filter_logic: AND
```

Preview, then apply when the dry run shows your intent:

```bash
SPEC=/root/osd-spec-hdd.yml
ceph orch apply -i $SPEC --dry-run
ceph orch apply -i $SPEC
ceph orch ls osd --format yaml        # check the stored spec
```

Illustrative output of the dry run:

```text
NAME                 HOST         DATA          DB            WAL
hdd_with_nvme_db     ceph-osd-01  /dev/sdb      /dev/nvme0n1  -
hdd_with_nvme_db     ceph-osd-01  /dev/sdc      /dev/nvme0n1  -
```

Fields documented for the OSD service specification (`DriveGroupSpec`, in `src/python-common/ceph/deployment/drive_group.py`):

- `data_devices`, `db_devices`, `wal_devices` with filters `all`, `rotational`, `size` (for example `'10T:40T'`), `model`,
  `vendor`, `paths` and `limit`.
- `db_slots` and `wal_slots` to slice a shared DB or WAL device; `block_db_size` and `block_wal_size` to fix their size.
- `encrypted`, `tpm2`, `osds_per_device`, `crush_device_class`, `objectstore`, `osd_id_claims`, `unmanaged`, `filter_logic`
  (`AND` or `OR`).

> **Declarative behaviour.** A spec that is not `unmanaged` keeps creating OSDs on any new matching drive, including a
> drive you wiped on purpose. Set `unmanaged: true` in the spec before maintenance on those disks.

### Step 3B — Add one device

```bash
ceph orch daemon add osd $HOST:/dev/sdb
```

Run it once per device, and wait for the previous OSD to come `up` before starting the next.

### Step 3C — Package-based add (ceph-volume on the host)

Run on the OSD host as root. `ceph-volume lvm create` runs `prepare` and `activate` in one call, and the OSD is `up` and
`in` at the end. For a gradual rollout, use `ceph-volume lvm prepare` first, then `ceph-volume lvm activate`.

```bash
DEV=/dev/sdb
ceph-volume lvm create --bluestore --data $DEV
ceph-volume lvm create --bluestore --data $DEV --crush-device-class hdd
```

Add `--dmcrypt` before `--data` if the OSD must be encrypted (the flag is required for encryption). Add
`--block.db <device>` to place RocksDB on a faster device. Sizing rules are in [BlueStore DB and WAL](bluestore-db-wal.md).

### Step 4 — Hold the data movement (optional)

To add many OSDs and start data movement later, pause it first and unset the flags when the batch is ready:

```bash
ceph osd set norebalance
# ... add the OSDs ...
ceph osd unset norebalance
```

`norebalance` stops rebalancing of misplaced data cluster-wide, so unset it as soon as the batch is ready. Flags are
covered in [OSD flags and weights](osd-flags-and-weights.md).

### Step 5 — Check the measured IOPS

Each new OSD measures its IOPS once, at first start, and uses the result for its mClock scheduler. Implausible results are
rejected and the default kept. Check the stored value:

```bash
ceph config dump | grep osd_mclock_max_capacity_iops
```

`Lab output (19.2.3)`: the message a new lab OSD printed at first start. The 21.2.2 source tree does not contain this message
text, so the wording is from 19.2.3; the rejection rule is from the mClock reference:

```text
OSD bench result of 21055.999357 IOPS is not within the threshold limit range of 50.000000 IOPS and 500.000000 IOPS
for osd.0. IOPS capacity is unchanged
```

> **UNVERIFIED** — the exact message text on Umbrella 21.2.2. Check `ceph log last` or the OSD log on a test cluster.

## 10. Expected output

Illustrative output of `ceph osd tree` after adding one OSD to `ceph-osd-01`:

```text
ID  CLASS  WEIGHT    TYPE NAME             STATUS  REWEIGHT  PRI-AFF
-1         43.65000  root default
-3         10.91250      host ceph-osd-01
 0    hdd   10.91250          osd.0           up   1.00000  1.00000
12    hdd   10.91250          osd.12          up   1.00000  1.00000
```

The new OSD takes the next free ID, unless a destroyed OSD ID is reused (see [recreate an OSD](recreate-osd.md)).

## 11. Validation

```bash
ceph osd tree | grep -w "osd.12"             # up, in
ceph orch ps --daemon-type osd               # running, with a memory limit
ceph -s                                       # recovery or backfill progressing
ceph osd df tree                              # the new OSD fills at a normal rate
```

Backfill finishes when `ceph -s` shows no `misplaced` or `degraded` objects.

## 12. Rollback

- Before data moves onto the OSD: stop the spec from creating more OSDs by setting `unmanaged: true` and re-applying it.
- To take an OSD back out, use the removal path in [remove an OSD](../removal/remove-osd.md). It drains the OSD first.
  Do not zap or destroy a device that holds data you want to keep.

## 13. Escalation

Backfill stalls with `OSD_NEARFULL`, `OSD_BACKFILLFULL` or `OSD_FULL`, a new OSD stays `down`, or the device shows as
available but cephadm does not create the OSD. Go to [nearfull and full](../../runbooks/nearfull-full.md) or
[OSD down](../../runbooks/osd-down.md), and involve the storage owner.

## 14. Post-operation checks

- Unset `norebalance` if you set it, and check `ceph osd dump | grep flags`.
- Check `ceph osd df tree` after backfill: the spread of `%USE` should narrow, not widen.
- Save the applied spec in the change record. The stored spec is what cephadm uses for future OSDs.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/>
- <https://docs.ceph.com/en/umbrella/ceph-volume/lvm/create/>
- <https://docs.ceph.com/en/umbrella/ceph-volume/lvm/prepare/>
