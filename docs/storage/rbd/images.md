---
title: "RBD images: create, features, resize and map"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RBD images: create, features, resize and map

> **CRITICAL** — shrinking an image discards data beyond the new size. `rbd resize` refuses to shrink unless
> `--allow-shrink` is given. Mapping an image on a second host without exclusive locking can corrupt a filesystem.

## Applicable versions

All three series. The feature names below come from the `rbd` man page in the 21.2.2 source. Default features come from
the `rbd_default_features` option.

## Image features

| Feature | Meaning | Bit |
|---|---|---|
| `layering` | Clones (copy-on-write from a snapshot) | 1 |
| `striping` | Striping v2 | 2 |
| `exclusive-lock` | One client writes at a time | 4 |
| `object-map` | Tracks which objects exist (needs `exclusive-lock`) | 8 |
| `fast-diff` | Fast diff calculations (needs `object-map`) | 16 |
| `deep-flatten` | Flatten works on snapshots | 32 |
| `journaling` | Journal for journal-based mirroring (needs `exclusive-lock`) | 64 |
| `data-pool` | Data on an erasure-coded pool | 128 |

The default is `layering,exclusive-lock,object-map,fast-diff,deep-flatten` (`rbd_default_features`). Journaling is not
on by default; add it when the image will be mirrored in journal mode.

## Create

```bash
POOL=rbd-fast
IMAGE=vol-app01
ceph osd pool application enable $POOL rbd     # only if the pool is new
rbd create --size 100G $POOL/$IMAGE
rbd create --size 100G --image-feature exclusive-lock --image-feature journaling $POOL/$IMAGE-journal
rbd create --size 100G --data-pool ec-data $POOL/$IMAGE-ec
```

`--size` takes an M, G or T suffix. An image on an erasure-coded data pool keeps its header in the replicated pool
given before it, as in the third line.

## Inspect and change features

```bash
rbd info $POOL/$IMAGE
rbd feature enable $POOL/$IMAGE-journal journaling
rbd feature disable $POOL/$IMAGE object-map
```

Captured with `rbd info rbd-prod/vm-01` on a 2 GiB image:

Lab output (19.2.3):

```text
rbd image 'vm-01':
        size 2 GiB in 512 objects
        order 22 (4 MiB objects)
        snapshot_count: 0
        format: 2
        features: layering, exclusive-lock, object-map, fast-diff, deep-flatten
        op_features:
        flags:
```

`rbd feature enable` on `journaling` requires `exclusive-lock` to be on first. Disabling `object-map` or `fast-diff`
makes `rbd du` and `rbd diff` slower until the feature is re-enabled and `rbd object-map rebuild` has run.

## Resize

Growing is safe while the image is mapped; the filesystem on top must then be grown too.

```bash
rbd resize --size 200G $POOL/$IMAGE
```

Shrinking needs an explicit flag and loses data above the new size.

Without `--allow-shrink`, the resize is refused, and the image is not changed. Captured output for `rbd resize --size 80G $POOL/$IMAGE`:

```bash
rbd resize --size 80G $POOL/$IMAGE
```

Lab output (19.2.3):

```text
rbd: shrinking an image is only allowed with the --allow-shrink flag
```

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The filesystem or application on the image has been shrunk below the new size, and its check passed.
> - [ ] No data above the new size is needed; a backup or export was taken ([trash, export and import](trash-export-import.md)).
> - [ ] The owner has approved the shrink in the change request.

```bash
rbd resize --size 80G $POOL/$IMAGE --allow-shrink
```

> **Shrink** — shrinking is not reversible. Test the procedure on a copy with `rbd export` and `rbd import` first.

## Map on a client (kernel)

```bash
rbd device map $POOL/$IMAGE
rbd device list
rbd device unmap $POOL/$IMAGE
```

Mapping is done from the client, with a keyring for a CephX user that has `profile rbd` on the pool
([user management](../../security/cephx-users-and-caps.md)). Keep one writer per image unless you use a cluster
filesystem or an application that manages its own locking. The kernel client needs a kernel that supports the enabled
features: unsupported features make the map fail rather than silently degrade.

## Default features for new images

```bash
ceph config get client rbd_default_features
ceph config set global rbd_default_features 125
```

`125` is 1+4+8+16+32+64, that is `layering`, `exclusive-lock`, `object-map`, `fast-diff`, `deep-flatten` and `journaling`.
Set it only after confirming that every client that will open the image supports journaling. A client that does not
support a feature cannot open the image.

## Decision tree

```mermaid
flowchart TD
    A[New image] --> B{Will it be mirrored in journal mode}
    B -->|Yes| C[Add journaling and exclusive-lock]
    B -->|No| D{Mirror in snapshot mode or none}
    C --> E[Create image]
    D --> E
    E --> F{Data on EC pool}
    F -->|Yes| G[Add data-pool option]
    F -->|No| H[Done]
```

## Official references

- <https://docs.ceph.com/en/umbrella/rbd/rados-rbd-cmds/>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-config-ref/>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-exclusive-locks/>
- <https://docs.ceph.com/en/umbrella/man/8/rbd/>
