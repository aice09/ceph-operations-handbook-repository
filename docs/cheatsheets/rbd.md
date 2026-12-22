---
title: "rbd cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# rbd cheatsheet

Image names are `POOL/IMAGE`, `POOL/NAMESPACE/IMAGE` and `POOL/IMAGE@SNAP`. "rbd" in the privileges column means `mon 'profile rbd' osd 'profile rbd pool=P' mgr 'profile rbd pool=P'`. "rbd-ro" means `osd 'profile rbd-read-only pool=P'`.

## Look

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rbd ls -l POOL` | Images with size, parent, lock | SAFE | rbd-ro | all | Opens each image. Slow with thousands |
| `rbd info IMAGE` | Features, object size, prefix, parent | SAFE | rbd-ro | all | |
| `rbd du IMAGE` | Provisioned and used size | SAFE | rbd-ro | all | Fast only with the `fast-diff` feature |
| `rbd status IMAGE` | Clients that use the image (watchers) | SAFE | rbd-ro | all | No watcher does not prove that nobody needs it |
| `rbd lock ls IMAGE` | Exclusive lock | SAFE | rbd-ro | all | |
| `rbd showmapped`, `rbd device list` | Kernel mappings on this host | SAFE | root | all | |
| `rbd pool stats POOL` | Totals for the pool | SAFE | rbd-ro | all | |
| `rbd config image ls IMAGE` | Effective client settings | SAFE | rbd-ro | all | |

```bash
rbd ls -l vms
rbd info vms/disk1
rbd status vms/disk1
```

Lab output (19.2.3)

```text
rbd image 'disk1':
	size 1 GiB in 256 objects
	order 22 (4 MiB objects)
	snapshot_count: 0
	id: 106618b81272
	block_name_prefix: rbd_data.106618b81272
	format: 2
	features: layering, exclusive-lock, object-map, fast-diff, deep-flatten
	op_features:
	flags:
Watchers: none
```

`flags: object map invalid` needs `rbd object-map rebuild`.

## Create, resize, map

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rbd pool init POOL` | Prepares a new pool | CAUTION | rbd, mon rw | all | Once for each pool |
| `rbd create --size 100G IMAGE` | Thin image | CAUTION | rbd | all | Thin: watch the pool usage |
| `rbd resize --size 200G IMAGE` | Makes it larger | CAUTION | rbd | all | Grow the file system afterwards |
| `rbd resize --size 50G IMAGE --allow-shrink` | Makes it smaller | CRITICAL | rbd | all | **Cuts off data.** Shrink the file system first |
| `rbd device map IMAGE` | Kernel block device | CAUTION | rbd, root | all | The kernel must support all features of the image |
| `rbd device unmap DEV` | Removes it | CAUTION | root | all | Unmount first. `-o force` loses data in flight |
| `rbd feature disable IMAGE FEATURE` | Turns a feature off | CAUTION | rbd | all | |

```bash
IMAGE=vms/disk2
rbd create --size 10G "$IMAGE"
DEV=$(sudo rbd device map "$IMAGE" --id vmhost)
sudo mkfs.xfs "$DEV"
sudo rbd device unmap "$DEV"
rbd resize --size 20G "$IMAGE" --no-progress
rbd info "$IMAGE" | grep size
```

Mapping the same image on two hosts and mounting a normal file system on both destroys the file system.

## Snapshots and clones

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rbd snap create IMAGE@SNAP` | Snapshot | CAUTION | rbd | all | Crash-consistent only. Freeze the file system for more |
| `rbd snap ls IMAGE` | Lists them | SAFE | rbd-ro | all | |
| `rbd clone IMAGE@SNAP NEW` | Writable copy that shares data | CAUTION | rbd | all | With clone format 1, `rbd snap protect` is needed first |
| `rbd children IMAGE@SNAP` | Clones of a snapshot | SAFE | rbd-ro | all | |
| `rbd flatten CLONE` | Copies the shared data, ends the dependency | CAUTION | rbd | all | Uses the full space and I/O |
| `rbd snap rollback IMAGE@SNAP` | Returns the image to the snapshot | CRITICAL | rbd | all | Loses all later writes. Stop the client. A clone is safer |
| `rbd snap rm`, `rbd snap purge` | Deletes one, or all | CRITICAL | rbd | all | No undo |

```bash
rbd snap create vms/disk1@before-update --no-progress
rbd snap protect vms/disk1@before-update
rbd clone vms/disk1@before-update vms/disk1-test
rbd children vms/disk1@before-update
rbd snap ls vms/disk1
```

Lab output (19.2.3), with other names

```text
vms/clone1
SNAPID  NAME  SIZE   PROTECTED  TIMESTAMP
     3  s1    1 GiB  yes        Tue Dec 22 18:09:23 2026
```

## Delete, with a safety net

> **STOP — CONFIRM**
> `rbd rm` is final. Use the trash instead, and delete for good after your retention period.

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rbd trash mv IMAGE --expires-at DATE` | Hides the image. It can come back | CAUTION | rbd | all | Still uses space |
| `rbd trash ls POOL` | Content with IDs | SAFE | rbd-ro | all | |
| `rbd trash restore -p POOL ID` | Brings it back | CAUTION | rbd | all | |
| `rbd trash rm POOL/ID`, `trash purge` | Deletes for good | CRITICAL | rbd | all | No undo |
| `rbd rm IMAGE` | Deletes at once | CRITICAL | rbd | all | Refused while there are watchers or snapshots |

```bash
rbd status vms/clone1
rbd trash mv vms/clone1
rbd trash ls vms
IMAGE_ID=1342d18322f5
rbd trash restore -p vms "$IMAGE_ID"
```

Lab output (19.2.3)

```text
Watchers: none
1342d18322f5 clone1
```

## Export and import

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rbd export IMAGE@SNAP FILE` | Full copy | SAFE | rbd-ro | all | Export a snapshot, not the live image. Refuses an existing file |
| `rbd export-diff --from-snap A IMAGE@B FILE` | Only the changes | SAFE | rbd-ro | all | |
| `rbd import FILE IMAGE` | New image from a file | CAUTION | rbd | all | |
| `rbd import-diff FILE IMAGE` | Applies changes | CAUTION | rbd | all | The image needs the start snapshot |

```bash
rbd export vms/disk1@before-update - --no-progress | zstd > /backup/disk1.zst
rbd diff vms/disk1@before-update --format json | head -c 300
```

## Mirroring

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rbd mirror pool status POOL --verbose` | Health of all images | SAFE | rbd-ro | all | |
| `rbd mirror image status IMAGE` | One image | SAFE | rbd-ro | all | |
| `rbd mirror image enable IMAGE snapshot` | Starts mirroring | CAUTION | rbd | all | |
| `rbd mirror image demote`, `promote` | Planned failover | CRITICAL | rbd | all | Demote first, wait for sync, then promote |
| `rbd mirror image promote --force` | Failover without the primary | CRITICAL | rbd | all | Split brain. Needs `resync` on the old side later |

```bash
rbd mirror pool status vms --verbose
```

Details: [RBD mirroring](../storage/rbd/mirroring.md).

## Performance

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rbd perf image iostat POOL` | Busiest images, live | SAFE | rbd | all | Waits without output if there is no I/O |
| `rbd perf image iotop` | The same, interactive | SAFE | rbd | all | |
| `rbd bench --io-type write IMAGE` | Test | CAUTION | rbd | all | **Overwrites the content of the image** |

```bash
timeout 30 rbd perf image iostat vms
```

## Errors

| Message | Cause |
|---|---|
| `rbd: listing images failed: (1) Operation not permitted` | No capability for this pool or namespace |
| `rbd: image has watchers - not removing` | A client uses it. `rbd status` shows the address |
| `RBD image feature set mismatch` | The kernel is too old for a feature. Disable the feature or use `rbd-nbd` |

## Related pages

- [RBD images](../storage/rbd/images.md), [Snapshots and clones](../storage/rbd/snapshots-clones.md), [Trash, export, import](../storage/rbd/trash-export-import.md)
- <https://docs.ceph.com/en/umbrella/man/8/rbd/>
