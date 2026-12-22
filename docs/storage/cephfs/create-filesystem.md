---
title: "Create a CephFS file system"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (condensed placement form of ceph fs volume create: Tentacle and later)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Create a CephFS file system

> **CAUTION** — the default data pool cannot be changed after the file system is created. Choose it deliberately.
> Creating a file system does not move data, but it starts MDS daemons and claims standby capacity.

## Applicable versions

- `ceph fs volume create` is the recommended path. It creates pools and the file system together and, on Tentacle and
  later, can also place MDS daemons with a placement argument.
- `ceph fs new` takes existing pools. It is the form used when pools are created by hand.
- The metadata pool must be replicated. Erasure coding is refused for metadata because metadata uses OMAP.

## Plan the pools

Upstream recommends at least 3 replicas for the metadata pool, on SSD or NVMe OSDs in a dedicated device class. The
default data pool holds a backtrace object for every file, so it should be replicated, even when extra data pools are
erasure-coded and attached later with file layouts.

```bash
ceph osd pool create cephfs_metadata 64 64 replicated ssd-host-rule
ceph osd pool create cephfs_data 128 128 replicated ssd-host-rule
```

`ssd-host-rule` is a placeholder for a CRUSH rule you created in [pools and CRUSH](../pools-and-crush.md).

## Create with ceph fs volume create

```bash
FS=cephfs
ceph fs volume create $FS --meta-pool cephfs_metadata --data-pool cephfs_data
ceph fs volume ls
ceph fs status $FS
```

Without `--meta-pool` and `--data-pool`, the command creates new pools named after the volume. Placement of MDS daemons
with a label or count is passed as the optional `[placement]` argument, for example `"2 host1 host2"`.

Illustrative output:

```text
[
  {
    "name": "cephfs"
  }
]
```

> **Note** — a volume created with `fs volume create` is also the unit used by subvolumes and by the CSI driver. Name
> volumes for what they are used for, and do not share one volume between unrelated tenants without quotas.

## Create with ceph fs new

```bash
ceph fs new cephfs cephfs_metadata cephfs_data
ceph fs ls
ceph mds stat
```

`ceph fs new` also accepts extra settings in one step:

```bash
ceph fs new cephfs cephfs_metadata cephfs_data set max_mds 2 allow_standby_replay true
```

Each file system needs MDS daemons assigned to its ranks. Without standby MDS capacity, the file system stays in
`down` or `degraded`; see [MDS issues](../../runbooks/cephfs-mds-issues.md).

## Erasure-coded data pools

An EC pool can be the default data pool only with `--force`, which upstream discourages. A better pattern is a
replicated default data pool plus an EC pool added as a secondary data pool, directed by a file layout:

```bash
ceph osd pool create cephfs_ec erasure ec-k4m2-rack
ceph osd pool set cephfs_ec allow_ec_overwrites true
ceph fs add_data_pool cephfs cephfs_ec
```

Optimizations (`allow_ec_optimizations`) are one-way; read [erasure coding](../erasure-coding.md) first. The layout is
set in [quotas and layouts](quotas-and-layouts.md).

Verified in `src/mon/MonCommands.h` (`fs add_data_pool`) and in the file-layouts page (`ceph fs add_data_pool cephfs cephfs_data_ssd`).

## Flags to know

```bash
ceph fs set $FS allow_new_snaps true       # needed on file systems that predate snapshots
ceph fs get $FS
```

Snapshots are on by default on new file systems. Changing other `fs set` flags can affect every client; check the
[administration page](https://docs.ceph.com/en/umbrella/cephfs/administration/) for each flag first.

## Official references

- <https://docs.ceph.com/en/umbrella/cephfs/createfs/>
- <https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/>
- <https://docs.ceph.com/en/umbrella/cephfs/administration/>
