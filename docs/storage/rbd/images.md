---
title: "RBD images: create, map, resize, move"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RBD images

An RBD image is a virtual disk made of RADOS objects (4 MiB each by default). Space is allocated on write.

## Prepare a pool and a client

```bash
ceph osd pool create rbd-prod --bulk
rbd pool init rbd-prod
umask 077
ceph auth get-or-create client.app01 mon 'profile rbd' osd 'profile rbd pool=rbd-prod' mgr 'profile rbd pool=rbd-prod' -o ceph.client.app01.keyring
```

Copy the keyring to `/etc/ceph/` on the client over a secure channel. The capability `mon 'profile rbd'` also lets a client block a dead lock owner, which is needed for failover. If images use an EC data pool, add `profile rbd pool=<data pool>` to the `osd` capability.

`aes256k` keys need Linux 7.0 or a kernel with the backport for krbd. Check [CephX key migration](../../sop/upgrades/cephx-key-migration.md) before you create keys for kernel clients on a cluster that already uses the new type.

To separate tenants in one pool, use namespaces: `rbd namespace create rbd-prod/team-a`, and the capability `profile rbd pool=rbd-prod namespace=team-a`.

## Create an image

```bash
rbd create --size 100G rbd-prod/vm-01
rbd info rbd-prod/vm-01
rbd ls -l -p rbd-prod
```

```text
Lab output (19.2.3)
rbd image 'vm-01':
        size 2 GiB in 512 objects
        order 22 (4 MiB objects)
        snapshot_count: 0
        format: 2
        features: layering, exclusive-lock, object-map, fast-diff, deep-flatten
        op_features:
        flags:
```

### Create an image on an EC pool

The image header stays in the replicated pool. Data goes to the EC pool, which needs [overwrites enabled](../rados/erasure-coding.md#overwrites).

```bash
rbd create --size 1T --data-pool rbd-ec-data rbd-prod/archive-01
```

```text
Lab output (19.2.3)
rbd image 'vm-ec':
        size 1 GiB in 256 objects
        data_pool: ecpool
        block_name_prefix: rbd_data.10.1146a366ece5
        features: layering, exclusive-lock, object-map, fast-diff, deep-flatten, data-pool, operations
```

## Map on a host

| Client | Use for | Limits |
|---|---|---|
| krbd (kernel) | Bare-metal hosts, best performance | Features depend on the kernel. No encryption, no live migration, no journaling |
| rbd-nbd (user space) | Images with features krbd lacks, LUKS | A user-space process carries the I/O. If it dies, the device dies |
| librbd in QEMU | Virtual machines | No host mapping needed |

```bash
rbd device map rbd-prod/vm-01 --id app01
rbd device list
```

```bash
rbd device map -t nbd -o io-timeout=120 rbd-prod/vm-01 --id app01
rbd device list -t nbd
```

Then use the device like any disk:

```bash
DEV=/dev/rbd/rbd-prod/vm-01
blkid "$DEV"
mkfs.xfs "$DEV"
mkdir -p /mnt/vm-01
mount "$DEV" /mnt/vm-01
```

Run `mkfs` only on a new image. If `blkid` prints a file system, stop: the image holds data.

> **UNVERIFIED** — mapping was not run. The lab host has neither the `rbd` nor the `nbd` kernel module. The commands come from the `rbd(8)` and `rbd-nbd(8)` pages of 21.2.2.

If `rbd device map` reports unsupported features, check `dmesg`. Prefer a newer kernel. Otherwise disable the feature that the message names, for example `rbd feature disable rbd-prod/vm-01 object-map fast-diff`.

### Useful map options

| Option | Effect |
|---|---|
| `--read-only` | No writes from this mapping |
| `--exclusive` | Refuses to hand over the exclusive lock. Other clients cannot write |
| `-o ms_mode=secure` | Encrypts traffic (krbd, Linux 5.11 or later) |
| `-o abort_on_full` | Returns ENOSPC when the cluster is full or the pool is over quota. By default writes block |
| `-o noshare` | Separate client instance for this mapping |

`exclusive-lock` does **not** stop two hosts from mounting the same XFS or ext4 image. The lock moves between them and the file system is destroyed. Map with `--exclusive`, or make sure that only one host mounts the image.

### Map at boot

`rbdmap.service` reads `/etc/ceph/rbdmap`:

```text
rbd-prod/vm-01  id=app01,keyring=/etc/ceph/ceph.client.app01.keyring
```

In `/etc/fstab`, use `noauto` so that `rbdmap` does the mount after the device exists:

```text
/dev/rbd/rbd-prod/vm-01  /mnt/vm-01  xfs  noauto,noatime  0 0
```

```bash
systemctl enable --now rbdmap.service
```

## Unmap

```bash
umount /mnt/vm-01
rbd device unmap /dev/rbd/rbd-prod/vm-01
rbd status rbd-prod/vm-01
```

`rbd status` must show `Watchers: none`. If a watcher remains, a client still has the image open. Do not use `rbd device unmap -o force` unless you accept failed I/O.

## Resize

Grow the image first, then the file system. Both work online.

```bash
rbd resize --size 200G rbd-prod/vm-01
xfs_growfs /mnt/vm-01
```

For ext4, use `resize2fs` on the device.

Shrinking cuts off the end of the image and **destroys data** there. XFS cannot shrink. Ceph asks for a flag:

```text
Lab output (19.2.3)
rbd: shrinking an image is only allowed with the --allow-shrink flag
```

Make a new, smaller image and copy the files instead.

## Watch usage and performance

```bash
rbd du -p rbd-prod
rbd pool stats rbd-prod
rbd perf image iotop --pool rbd-prod
rbd perf image iostat --pool rbd-prod
```

`rbd du` is fast only with `fast-diff`. Without it, the command reads every object. The two `perf` commands need the mgr module `rbd_support`, which is always on.

```bash
rbd bench --io-type write --io-size 4K --io-threads 16 --io-total 256M --io-pattern rand rbd-prod/bench-01
```

`rbd bench --io-type write` overwrites the image. Use an image made for the test.

## QoS and features

```bash
rbd config image set rbd-prod/vm-01 rbd_qos_iops_limit 2000
rbd config image list rbd-prod/vm-01 | grep qos
rbd feature enable rbd-prod/vm-01 fast-diff
rbd object-map rebuild rbd-prod/vm-01
```

QoS limits apply to librbd clients (QEMU, rbd-nbd). krbd ignores them. If `rbd info` shows `flags: object map invalid, fast diff invalid`, run the rebuild.

## Move an image to another pool

Live migration keeps the image usable by librbd clients. krbd does not support it.

```bash
rbd status rbd-prod/vm-01
rbd migration prepare rbd-prod/vm-01 rbd-prod/vm-01-ec --data-pool rbd-ec-data
rbd status rbd-prod/vm-01-ec
rbd migration execute rbd-prod/vm-01-ec
rbd migration commit rbd-prod/vm-01-ec
```

1. Stop all clients of the image. `prepare` fails while the image is open.
2. After `prepare`, start the clients on the **new** name.
3. `execute` copies the blocks in the background.
4. `commit` removes the source. Before that, `rbd migration abort rbd-prod/vm-01-ec` returns to the source.

This was run in the lab from a replicated image to one with an EC data pool.

## Delete

Use the trash, not a direct delete. See [Trash](trash-export-import.md#trash).

## Official references

- [Basic block device commands](https://docs.ceph.com/en/umbrella/rbd/rados-rbd-cmds/)
- [Kernel module operations](https://docs.ceph.com/en/umbrella/rbd/rbd-ko/)
- [rbd(8)](https://docs.ceph.com/en/umbrella/man/8/rbd/), [rbd-nbd(8)](https://docs.ceph.com/en/umbrella/man/8/rbd-nbd/), [rbdmap(8)](https://docs.ceph.com/en/umbrella/man/8/rbdmap/)
- [Live migration](https://docs.ceph.com/en/umbrella/rbd/rbd-live-migration/)
