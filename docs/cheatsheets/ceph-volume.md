---
title: "ceph-volume cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# ceph-volume cheatsheet

`ceph-volume` runs as root on an OSD host. In a cephadm cluster, put `sudo cephadm ceph-volume --` in front, and use it for reading only: let [`ceph orch`](ceph-orch.md#osds-and-devices) create and remove OSDs, or cephadm does not know about them.

> **UNVERIFIED** — The lab OSDs use files, so nothing here was run on a real disk. All commands and options were checked with `ceph-volume … --help` (19.2.3). Outputs are illustrative.

## Which disk belongs to which OSD?

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph-volume inventory` | All disks: available or rejected, with the reason | SAFE | root | all | |
| `ceph-volume inventory /dev/sdX` | One disk in detail | SAFE | root | all | |
| `ceph-volume lvm list` | OSDs on LVM, with devices and OSD FSID | SAFE | root | all | Does not show raw OSDs |
| `ceph-volume lvm list /dev/sdX` | OSD of one disk | SAFE | root | all | |
| `ceph-volume raw list` | OSDs on raw devices | SAFE | root | all | |

```bash
sudo ceph-volume inventory
sudo ceph-volume lvm list
sudo ceph-volume lvm list --format json | python3 -c '
import json, sys
for osd, vols in json.load(sys.stdin).items():
    for v in vols:
        print("osd." + osd, v["type"], v["lv_path"], ",".join(v["devices"]))'
```

Illustrative output

```text
osd.3 block /dev/ceph-1f0c/osd-block-77ab /dev/sdc
osd.3 db /dev/ceph-db/osd-3-db /dev/nvme0n1
```

`No valid Ceph lvm devices found` on an OSD host means that the OSDs are raw, the disks are missing, or you are in a container without `/dev`.

| Reject reason in `inventory` | Meaning |
|---|---|
| `Has a FileSystem`, `Has BlueStore device label` | The disk was used before. Erase it only if you know what it was |
| `LVM detected`, `locked` | In use by LVM or another process |
| `Insufficient space (<5GB)` | Too small |

## Create an OSD (package-based clusters)

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph-volume lvm batch --report DEVICES` | Shows the plan | SAFE | root | all | |
| `ceph-volume lvm batch DEVICES --db-devices NVME` | Many OSDs, with the DB on a fast device | CRITICAL | root | all | Uses the whole disks |
| `ceph-volume lvm create --data DEVICE` | One OSD, prepared and started | CRITICAL | root | all | |
| `ceph-volume lvm prepare`, `activate` | The two steps of `create` | CRITICAL, CAUTION | root | all | |
| `… --dmcrypt` | Encrypted. Add `--with-tpm` to use the TPM | CRITICAL | root | all | The key is in the monitors. Without them the disk is unreadable |
| `… --osd-id N` | Uses the ID of a destroyed OSD again | CRITICAL | root | all | Only after `ceph osd destroy N` |

> **STOP — CONFIRM**
> These commands take the disk. Use `/dev/disk/by-id/`, because `/dev/sdX` can change after a reboot.

```bash
DATA=/dev/disk/by-id/REPLACE_WITH_NEW_DISK
DB_LV=ceph-db/osd-12-db
sudo ceph-volume lvm batch --report "$DATA"
sudo ceph-volume lvm create --data "$DATA" --block.db "$DB_LV" --crush-device-class hdd
```

## Start OSDs after a reboot or a host reinstallation

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph-volume lvm activate --all` | Starts all LVM OSDs found on the host | CAUTION | root | all | |
| `ceph-volume lvm activate ID OSD_FSID` | One OSD | CAUTION | root | all | |
| `ceph-volume activate --all` | LVM and raw | CAUTION | root | all | |
| `ceph cephadm osd activate HOST` | The same with cephadm, after an OS reinstallation | CAUTION | mgr rw | all | Run it from any admin host |

```bash
sudo ceph-volume lvm activate --all
```

The data is on the disks, not on the system disk. A reinstalled host does not mean lost OSDs. Do not zap them.

## Move the DB

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph-volume lvm new-db --osd-id N --osd-fsid F --target VG/LV` | Adds a DB device | CRITICAL | root | all | OSD must be stopped |
| `ceph-volume lvm migrate --osd-id N --osd-fsid F --from data --target VG/LV` | Moves DB data that spilled to the slow device | CRITICAL | root | all | OSD must be stopped |
| `ceph-volume lvm new-wal` | Adds a WAL device | CRITICAL | root | all | Not useful if a DB device exists: it holds the WAL |

```bash
OSD_ID=12
OSD_FSID=REPLACE_WITH_OSD_FSID
ceph osd ok-to-stop "$OSD_ID" && sudo systemctl stop "ceph-osd@$OSD_ID"
sudo ceph-volume lvm new-db --osd-id "$OSD_ID" --osd-fsid "$OSD_FSID" --target ceph-db/osd-12-db
sudo ceph-volume lvm migrate --osd-id "$OSD_ID" --osd-fsid "$OSD_FSID" --from data --target ceph-db/osd-12-db
sudo systemctl start "ceph-osd@$OSD_ID"
```

After this the OSD needs both devices. If the DB device fails, the OSD is lost.

## Erase

> **STOP — CONFIRM**
> `zap` cannot be undone. Conditions: `ceph osd safe-to-destroy` said yes **before** the OSD was stopped, the OSD is destroyed or purged, and the serial number of the disk is the expected one.

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph-volume lvm zap DEVICE` | Clears data, keeps LVs | CRITICAL | root | all | |
| `ceph-volume lvm zap DEVICE --destroy` | Also removes LVs and VGs | CRITICAL | root | all | With a shared DB device this hits **all** OSDs on it. Zap only the one LV |
| `ceph-volume lvm zap --osd-id N --destroy` | All devices of this OSD | CRITICAL | root | all | Safer: finds block, DB and WAL by tag |

```bash
OSD_ID=12
sudo ceph-volume lvm list
sudo ceph-volume lvm zap --osd-id "$OSD_ID" --destroy
```

## Offline look at BlueStore

`ceph-bluestore-tool` works on a **stopped** OSD.

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph-bluestore-tool show-label --dev DEVICE` | OSD FSID, size, `whoami` | SAFE | root | all | Works also while the OSD runs |
| `ceph-bluestore-tool fsck --path DIR` | Consistency check. `--deep yes` reads all data | CAUTION | root | all | Can take hours |
| `ceph-bluestore-tool bluefs-bdev-sizes --path DIR` | Space of DB and WAL | SAFE | root | all | |
| `ceph-bluestore-tool bluefs-stats --path DIR` | Space use of BlueFS | SAFE | root | 20+ | |
| `ceph-bluestore-tool repair --path DIR` | Repairs metadata errors | CRITICAL | root | all | If the other copies are good, recreate the OSD instead |

```bash
sudo ceph-bluestore-tool show-label --dev /dev/ceph-1f0c/osd-block-77ab
```

## Related pages

- [Replace a disk](../sop/osd/replace-disk.md), [Recreate an OSD](../sop/osd/recreate-osd.md)
- <https://docs.ceph.com/en/umbrella/ceph-volume/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph-volume/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph-bluestore-tool/>
