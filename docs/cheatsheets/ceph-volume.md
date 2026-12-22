---
title: "Cheatsheet: ceph-volume and BlueStore tools on OSD hosts"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against the 21.2.2 ceph-volume and bluestore-tool docs)"
deployment: "package-based (ceph-volume) and cephadm (ceph orch)"
verified: "2026-12-23"
---

# Cheatsheet: ceph-volume and BlueStore tools on OSD hosts

> **CRITICAL** — several commands on this page take a disk, zap it or move the DB of a running OSD. Read the
> [danger commands](danger-commands.md) page first. Read-only commands are marked SAFE.

`ceph-volume` runs as root on an OSD host. In a cephadm cluster, put `sudo cephadm ceph-volume --` in front, and use it
mainly for reading. Let [`ceph orch`](cephadm-orch.md) create and remove OSDs: an OSD created by hand is not known to cephadm.
Upstream: [ceph-volume](https://docs.ceph.com/en/umbrella/ceph-volume/) and the
[ceph-volume manual page](https://docs.ceph.com/en/umbrella/man/8/ceph-volume/).

> **UNVERIFIED** — the examples were not run on a lab disk in this handbook. The commands and options come from the
> 21.2.2 documentation. Check `ceph-volume <subcommand> --help` on your release before you use them.

## Which disk belongs to which OSD?

| Command | What it does | Class |
|---|---|---|
| `ceph-volume inventory` | All disks, with whether each one is available. | SAFE |
| `ceph-volume inventory /dev/sdX` | One disk in detail. | SAFE |
| `ceph-volume lvm list` | OSDs created on LVM, with their devices and OSD FSID. Does not show raw OSDs. | SAFE |
| `ceph-volume lvm list /dev/sdX` | The OSD on one disk. | SAFE |
| `ceph-volume raw list` | OSDs on raw devices. | SAFE |

```bash
sudo ceph-volume inventory
sudo ceph-volume lvm list
sudo ceph-volume raw list
```

Compare the OSD FSID in this output with `ceph osd metadata ID` before you touch a disk.

## Create an OSD (package-based clusters)

> **STOP — CONFIRM**
> These commands take the disk. Use `/dev/disk/by-id/` paths, because `/dev/sdX` can change after a reboot. Confirm the
> serial number of the disk and that no OSD uses it.

| Command | What it does | Class |
|---|---|---|
| `ceph-volume lvm batch --report DEVICES` | Shows the plan for the devices, without changing anything. | SAFE |
| `ceph-volume lvm batch DEVICES --db-devices DEVICE` | Creates several OSDs, with the DB on a faster device. Uses the whole disks. | CRITICAL |
| `ceph-volume lvm create --data DEVICE` | Prepares and starts one OSD. | CRITICAL |
| `ceph-volume lvm prepare --data DEVICE`, then `ceph-volume lvm activate` | The two steps that `create` runs. | CRITICAL |
| `… --dmcrypt` | Encrypts the OSD. The key is kept in the monitors. Without them the disk cannot be read. | CRITICAL |
| `… --dmcrypt --with-tpm` | Encrypts the OSD and enrolls the key in a TPM2 token (Squid and later). | CRITICAL |

```bash
DATA=/dev/disk/by-id/REPLACE_WITH_NEW_DISK
DB_LV=ceph-db/osd-12-db
sudo ceph-volume lvm batch --report "$DATA"
sudo ceph-volume lvm create --data "$DATA" --block.db "$DB_LV" --crush-device-class hdd
```

The `--report` form changes nothing. Run it first and check that it proposes the disk you expect.

## Start OSDs after a reboot or a host reinstallation

| Command | What it does | Class |
|---|---|---|
| `sudo ceph-volume lvm activate --all` | Starts all LVM OSDs found on the host. | CAUTION |
| `sudo ceph-volume lvm activate ID OSD_FSID` | Starts one LVM OSD. | CAUTION |
| `ceph cephadm osd activate HOST` | Runs the activation for a host through cephadm, for example after an OS reinstallation. Run it from an admin host. | CAUTION |

```bash
sudo ceph-volume lvm activate --all
```

The data is on the disks, not on the system disk. A reinstalled host does not mean lost OSDs. Do not zap them.

## Move or add the DB and WAL

OSDs that use a separate DB or WAL device need that device to be stopped first. These commands change the OSD layout.

| Command | What it does | Class |
|---|---|---|
| `ceph-volume lvm new-db --osd-id N --osd-fsid F --target VG/LV` | Adds a DB device to an OSD. | CRITICAL |
| `ceph-volume lvm migrate --osd-id N --osd-fsid F --from data --target VG/LV` | Moves BlueFS data from the slow device to the target DB device. | CRITICAL |
| `ceph-volume lvm new-wal --osd-id N --osd-fsid F --target VG/LV` | Adds a WAL device. | CRITICAL |

```bash
OSD_ID=12
OSD_FSID=REPLACE_WITH_OSD_FSID
ceph osd ok-to-stop "$OSD_ID" && sudo systemctl stop "ceph-osd@$OSD_ID"
sudo ceph-volume lvm new-db --osd-id "$OSD_ID" --osd-fsid "$OSD_FSID" --target ceph-db/osd-12-db
sudo ceph-volume lvm migrate --osd-id "$OSD_ID" --osd-fsid "$OSD_FSID" --from data --target ceph-db/osd-12-db
sudo systemctl start "ceph-osd@$OSD_ID"
```

After this the OSD needs the DB device. If that device fails, the OSD is lost. Check the layout with
`ceph-volume lvm list` afterwards.

## Erase

> **STOP — CONFIRM**
> `zap` cannot be undone. Before you zap, `ceph osd safe-to-destroy` must have said yes for this OSD, the OSD must be
> destroyed or purged, and the serial number of the disk must be the expected one.

| Command | What it does | Class |
|---|---|---|
| `ceph-volume lvm zap DEVICE` | Clears the data on the device. | CRITICAL |
| `ceph-volume lvm zap DEVICE --destroy` | Also removes the logical volumes and volume groups on it. | CRITICAL |
| `ceph-volume lvm zap --osd-id N --destroy` | Clears all devices of one OSD, found by their tags. Safer than naming a device. | CRITICAL |

```bash
OSD_ID=12
sudo ceph-volume lvm list
sudo ceph-volume lvm zap --osd-id "$OSD_ID" --destroy
```

A shared DB device holds the DB of several OSDs. Zapping it by device name hits all of them. Zap by `--osd-id` instead.

## Offline look at BlueStore

`ceph-bluestore-tool` reads an OSD's device or data directory. Some commands need the OSD stopped.

| Command | What it does | Class |
|---|---|---|
| `ceph-bluestore-tool show-label --dev DEVICE` | Label of the device: OSD FSID, size and `whoami`. | SAFE |
| `ceph-bluestore-tool bluefs-bdev-sizes --path DIR` | Sizes of the BlueFS devices (DB and WAL). | SAFE |
| `ceph-bluestore-tool bluefs-stats --path DIR` | Space use of BlueFS. | SAFE |
| `ceph-bluestore-tool fsck --path DIR` | Consistency check of an OSD. Needs the OSD stopped. | CAUTION |
| `ceph-bluestore-tool repair --path DIR` | Repairs metadata errors. Needs the OSD stopped. | CRITICAL |

```bash
sudo ceph-bluestore-tool show-label --dev /dev/ceph-1f0c/osd-block-77ab
```

Run `repair` only after a written decision. If the other copies of the data are good, recreating the OSD is usually safer.

## Related

- [Replace a disk](../sop/osd/replace-failed-disk.md) and [recreate an OSD](../sop/osd/recreate-osd.md).
- [BlueStore DB and WAL](../sop/osd/bluestore-db-wal.md) for the planning side of a separate DB device.
- [Danger commands](danger-commands.md).
