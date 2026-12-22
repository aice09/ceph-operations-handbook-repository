---
title: "Cheatsheet: RBD images, snapshots, mirroring and client caps"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Cheatsheet: RBD images, snapshots, mirroring and client caps

> **CAUTION** — image creation, snapshots, mirroring and mapping change state. `rbd rm`, `rbd snap rollback`,
> `rbd encryption format` and forced mirror promotion can destroy or overwrite data. They are CRITICAL and live in
> [danger commands](danger-commands.md). None of them is in the tables below.

Pool for RBD must carry the `rbd` application tag first (`ceph osd pool application enable <pool> rbd`), and
`rbd pool init <pool>` sets it up. Background: [RBD images](../storage/rbd/images.md),
[snapshots and clones](../storage/rbd/snapshots-and-clones.md), [mirroring](../storage/rbd/mirroring.md).

Commands use `POOL/IMAGE` image specs. Set the variables once:

```bash
POOL=rbd-prod
IMG=$POOL/vm-disk-01
```

## Images

| Command | What it does | Class |
|---|---|---|
| `rbd ls [pool]` | Lists images. | SAFE |
| `rbd info "$IMG"` | Size, features, object size, parent. | SAFE |
| `rbd du "$IMG"` | Provisioned and used space. Can be slow on large images. | SAFE |
| `rbd status "$IMG"` | Watchers: which clients have the image open. Check before maintenance. | SAFE |
| `rbd create "$IMG" --size <size>` | Creates an image. Size accepts units such as `10G`. | CAUTION |
| `rbd resize "$IMG" --size <size>` | Grows an image. Shrinking needs `--allow-shrink` and is CRITICAL for filesystems on the image. | CAUTION |
| `rbd feature enable "$IMG" <feature>...` | Enables features (for example `exclusive-lock`, `object-map`, `fast-diff`). | CAUTION |
| `rbd feature disable "$IMG" <feature>...` | Disables features. Dependent features (such as `fast-diff`) must go with them. | CAUTION |
| `rbd flatten "$IMG"` | Copies parent data into a clone. Heavy I/O; the image stops depending on its parent. | CAUTION |
| `rbd sparsify "$IMG"` | Reclaims zeroed blocks. | CAUTION |
| `rbd mv <src> <dst>` | Renames an image. Update clients that name it. | CAUTION |
| `rbd cp <src> <dst>` / `rbd deep cp <src> <dst>` | Copies an image (deep copy includes snapshots). | CAUTION |
| `rbd export "$IMG" <path>` | Writes the image to a file (`-` for stdout). Read only on the cluster side. | SAFE |
| `rbd import <path> "$IMG"` | Creates an image from a file. Fails if the image already exists. | CAUTION |
| `rbd diff "$IMG"` | Lists allocated extents. Use with `export-diff` for incremental backups. | SAFE |
| `rbd export-diff [--from-snap S] "$IMG@E" <path>` | Incremental export between snapshots. | SAFE |
| `rbd bench --io-type <read\|write\|readwrite\|rw> "$IMG"` | Synthetic I/O against an image. See [benchmarking](../monitoring/benchmarking.md). | CAUTION |

`rbd bench --io-type write` writes to the image and destroys whatever is on it. Use a throwaway image only.

```bash
rbd ls -l vms
rbd info vms/disk1
rbd status vms/disk1
```

Lab output (19.2.3), `rbd info` and `rbd status`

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

`flags: object map invalid` needs `rbd object-map rebuild`. Run the rebuild only with no clients on the image.

## Snapshots and clones

| Command | What it does | Class |
|---|---|---|
| `rbd snap create "$IMG@S"` | Point-in-time snapshot. Crash-consistent unless the guest flushes first. | CAUTION |
| `rbd snap ls "$IMG"` | Lists snapshots. | SAFE |
| `rbd snap protect "$IMG@S"` | Makes a snapshot clone-able. Required before `rbd clone`. | CAUTION |
| `rbd snap unprotect "$IMG@S"` | Allows deletion. Fails while clones exist. | CAUTION |
| `rbd snap rename "$IMG@S" "$IMG@T"` | Renames a snapshot. | CAUTION |
| `rbd snap limit set "$IMG" --limit <n>` | Caps the snapshot count on an image. | CAUTION |
| `rbd clone "$IMG@S" <pool>/<child>` | Creates a copy-on-write child of a protected snapshot. | CAUTION |
| `rbd children "$IMG@S"` | Clones of one snapshot. | SAFE |
| `rbd snap rm "$IMG@S"` | Removes a snapshot. Data of the snapshot is lost for good. | CRITICAL (see danger commands) |
| `rbd snap rollback "$IMG@S"` | Replaces the image contents with the snapshot. | CRITICAL (see danger commands) |

```bash
rbd snap protect vms/disk1@before-update
rbd clone vms/disk1@before-update vms/disk1-test
rbd children vms/disk1@before-update
rbd snap ls vms/disk1
```

Lab output (19.2.3), `rbd children` and `rbd snap ls`

```text
vms/clone1
SNAPID  NAME  SIZE   PROTECTED  TIMESTAMP
     3  s1    1 GiB  yes        Tue Dec 22 18:09:23 2026
```

## Trash

Trash is the safer delete. Moving an image to trash keeps its data until it is purged.

| Command | What it does | Class |
|---|---|---|
| `rbd trash mv "$IMG"` | Moves an image to the trash. Clients lose it at once. | CAUTION |
| `rbd trash ls [pool]` | Lists trashed images with their IDs. | SAFE |
| `rbd trash restore <pool>/<id>` | Brings a trashed image back. | CAUTION |
| `rbd trash purge` | Deletes every trashed image that is not protected. | CRITICAL (see danger commands) |

```bash
rbd trash mv vms/clone1
rbd trash ls vms
IMAGE_ID=1342d18322f5
rbd trash restore -p vms "$IMAGE_ID"
```

Lab output (19.2.3), captured with the trash commands above

```text
Watchers: none
1342d18322f5 clone1
```

## Mapping, locks and watchers

| Command | What it does | Class |
|---|---|---|
| `rbd device map "$IMG"` | Maps an image to a local block device through the kernel client. | CAUTION |
| `rbd device unmap "$IMG"` (or the device path) | Unmaps it. Unmount the filesystem first. | CAUTION |
| `rbd device list` | Lists mapped devices on this host. | SAFE |
| `rbd lock ls "$IMG"` | Lists advisory locks (client IDs and addresses). | SAFE |
| `rbd lock rm "$IMG" <lock-id> <locker>` | Breaks a lock. Only after the holder is confirmed dead; a live client can corrupt the image. | CAUTION |
| `rbd watch "$IMG"` | Prints notifications on an image. | SAFE |

## Mirroring

| Command | What it does | Class |
|---|---|---|
| `rbd mirror pool info <pool>` | Peers and mirror mode. | SAFE |
| `rbd mirror pool status <pool>` | Per-image sync state summary. | SAFE |
| `rbd mirror image status "$IMG"` | Sync state of one image. | SAFE |
| `rbd mirror pool enable <pool> <mode>` | Enables mirroring on a pool (`image` or `pool` mode). | CAUTION |
| `rbd mirror pool peer add <pool> <peer-spec>` | Adds a remote peer. | CAUTION |
| `rbd mirror image enable "$IMG" <mode>` | Enables mirroring for one image. | CAUTION |
| `rbd mirror image demote "$IMG"` | Makes the local copy non-primary. | CAUTION |
| `rbd mirror image promote "$IMG"` | Makes the local copy primary. Forced promotion with split data is CRITICAL. | CAUTION |
| `rbd mirror snapshot schedule add <spec> <interval>` | Schedules mirror snapshots for snapshot-based mirroring. | CAUTION |

Interpret `rbd mirror image status` before promoting. Promotion of an image whose remote copy is still primary
creates two primaries; see the [mirroring SOP](../storage/rbd/mirroring.md).

## Client capabilities

Use cap profiles. Do not give RBD clients `allow *`. The profiles are defined in
[user management](https://docs.ceph.com/en/umbrella/rados/operations/user-management/#authorization-capabilities).

| Profile | Where it applies | What it allows |
|---|---|---|
| `profile rbd` | mon, osd, mgr | Read-write access to RBD images in the named pool. The mon form includes blocklisting. |
| `profile rbd-read-only` | osd, mgr | Read-only access to RBD images. |
| `profile rbd-mirror` | mon | Mirroring daemon permissions and mirror config-key secrets. |
| `profile bootstrap-rbd` | mon | Creates RBD users during deployment. |

```bash
ceph auth get-or-create client.rbd-app \
  mon 'profile rbd' \
  osd 'profile rbd pool=rbd-prod' \
  mgr 'profile rbd pool=rbd-prod' \
  -o /etc/ceph/ceph.client.rbd-app.keyring
```

A read-only consumer, from the upstream QEMU example:

```bash
ceph auth get-or-create client.qemu \
  mon 'profile rbd' \
  osd 'profile rbd pool=vms, profile rbd-read-only pool=images'
```

`get-or-create` prints the key. Store it with the keyring file, not in shell history. See
[CephX users and caps](../security/cephx-users-and-caps.md).

## Encryption

`rbd encryption format` writes a LUKS header. Data written before the format becomes unreadable. It is CRITICAL and is
covered in [danger commands](danger-commands.md) and in [RBD client-side encryption](../security/encryption-at-rest.md).

## Related

- [Pools and CRUSH](pools-crush.md), [CephFS](cephfs.md), [config and auth](config-and-auth.md).
- Kubernetes RBD volumes: [ceph-csi RBD install](../kubernetes/ceph-csi/install-rbd.md).
- Upstream: [rbd command reference](https://docs.ceph.com/en/umbrella/man/8/rbd/),
  [RBD commands](https://docs.ceph.com/en/umbrella/rbd/rados-rbd-cmds/).
