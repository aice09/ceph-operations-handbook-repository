---
title: "CephFS quotas and file layouts"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# CephFS quotas and file layouts

> **CAUTION** — a file layout is fixed when a file is created. Changing a directory's layout affects only files created
> afterwards; existing files keep their pool. Quotas are enforced by the client, so a client that is not enforcing
> them can briefly exceed a limit.

## Applicable versions

All three series. Quotas and layouts are extended attributes, set with `setfattr` from any mounted client that has the
right capabilities. The `ceph.quota` attribute and `ceph.dir.layout` attribute names are the same in all three series.

## Quotas

CephFS has two quota attributes on a directory: `ceph.quota.max_bytes` and `ceph.quota.max_files`.

```bash
setfattr -n ceph.quota.max_bytes -v 100000000 /mnt/app01/projects      # 100 MB
setfattr -n ceph.quota.max_files -v 10000 /mnt/app01/projects
setfattr -n ceph.quota.max_bytes -v 5Gi /mnt/app01/projects            # human units
getfattr -n ceph.quota.max_bytes /mnt/app01/projects
```

Set a value to `0` to remove the limit:

```bash
setfattr -n ceph.quota.max_bytes -v 0 /mnt/app01/projects
```

Setting a quota needs the `p` flag in the client's capabilities, in addition to `rw`. Kernel clients support quotas from
Linux 4.17. Quotas on subvolumes and subvolume groups are set with `ceph fs subvolume resize` and
`ceph fs subvolumegroup resize` (see [subvolumes](subvolumes.md)).

> **Quotas are cooperative and imprecise** — the client stops writers when a limit is reached, and it does so a short
> time after the limit. An adversarial client is not stopped. Do not rely on quotas to protect a shared file system
> from untrusted clients.

## File and directory layouts

A layout decides the pool and striping for new files. The defaults come from the file system's default data pool.

```bash
getfattr -n ceph.file.layout /mnt/app01/projects/report.csv
getfattr -n ceph.dir.layout.pool /mnt/app01/projects
```

Illustrative output:

```text
ceph.file.layout="stripe_unit=4194304 stripe_count=1 object_size=4194304 pool=cephfs_data"
```

Directories accept layout attributes for new children. Attach the pool to the file system first, so that it is a data pool of the file system. The layout names the pool by name or ID:

```bash
ceph fs add_data_pool cephfs cephfs_ec
setfattr -n ceph.dir.layout.pool -v cephfs_ec /mnt/app01/archive
```

Files already present stay on their old pool. A copy into the directory creates new files on the new pool:

```bash
cp -a /mnt/app01/archive-old/. /mnt/app01/archive/
```

Remove old files only after you have checked the new copy with `ceph df` and by reading back checksums.

### Layout rules

| Rule | Detail |
|---|---|
| Pool | Must be a data pool of the file system (`ceph fs add_data_pool`). Metadata pools are not allowed. |
| EC pools | Need `allow_ec_overwrites`. Read [erasure coding](../erasure-coding.md) before using `allow_ec_optimizations`. |
| Stripe settings | `stripe_unit`, `stripe_count` and `object_size` are set at creation time for a file. The directory attribute `ceph.dir.layout` applies to new files only. |
| Default data pool | Keep it replicated. Do not move it to EC for performance; use a layout on a subtree instead. |

## Decision tree

```mermaid
flowchart TD
    A[Limit or place files] --> B{Problem is space per tree}
    B -->|Yes| C[Set ceph.quota on the directory]
    B -->|No| D{Problem is pool placement}
    D -->|Yes| E[Attach data pool, set dir layout, copy new files]
    D -->|No| F[No change]
```

## Official references

- <https://docs.ceph.com/en/umbrella/cephfs/quota/>
- <https://docs.ceph.com/en/umbrella/cephfs/file-layouts/>
