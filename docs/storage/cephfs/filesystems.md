---
title: "CephFS file systems and MDS"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm; notes for package-based"
verified: "2026-12-22"
---

# CephFS file systems and MDS

A CephFS file system has a metadata pool, one or more data pools, and MDS daemons. Clients read and write file data directly on the OSDs. The MDS handles names, permissions and locks. Without an active MDS, clients hang.

## Create

With cephadm, one command makes the pools, the file system and the MDS service:

```bash
ceph fs volume create cephfs --placement="2 ceph-mon-01 ceph-mon-02"
ceph fs ls
ceph fs status cephfs
ceph orch ps --daemon-type mds
```

```text
Lab output (19.2.3)
name: cephfs, metadata pool: cephfs.cephfs.meta, data pools: [cephfs.cephfs.data ]
```

Without an orchestrator, the command makes the pools and the file system, and prints `Volume created successfully (no MDS daemons created)`. Start the MDS daemons yourself.

To use your own pools (for example a metadata pool on NVMe), create them first:

```bash
ceph osd pool create fs2-meta --size 3
ceph osd pool create fs2-data --bulk
ceph osd pool set fs2-meta crush_rule nvme-host
ceph fs new fs2 fs2-meta fs2-data
```

Tentacle, Umbrella and Squid 19.2.8 can do this with `ceph fs volume create fs2 --meta-pool fs2-meta --data-pool fs2-data`. Squid 19.2.3 does not have these options.

- The metadata pool must be replicated and should be on SSD or NVMe.
- The **first** data pool should be replicated. It stores the backtrace of every file, even of files whose data is in another pool, and it cannot be removed later.

> **Do not leave a file system without an MDS.** In the lab, a second file system with no MDS made other `ceph fs subvolume` and clone commands hang, also for the healthy file system. They worked again after the empty file system was removed and the mgr was restarted.

## MDS daemons

| State | Meaning |
|---|---|
| `active` | Holds a rank and serves clients |
| `standby` | Takes any failed rank. Loads the metadata first |
| `standby-replay` | Follows the journal of one rank. Takes over faster, but only for that rank |

```bash
ceph fs set cephfs standby_count_wanted 1
ceph fs set cephfs allow_standby_replay true
ceph config set mds mds_cache_memory_limit 8589934592
```

Have at least one standby for each file system. `standby-replay` uses as much memory as the active MDS. The daemon can use about 1.5 times `mds_cache_memory_limit`, so leave room.

With several file systems, bind daemons to one of them with `ceph config set mds.NAME mds_join_fs cephfs`. This is a preference. To make it strict, use `ceph fs set cephfs refuse_standby_for_another_fs true`.

If an MDS is silent for 15 seconds (`mds_beacon_grace`), the monitors give its rank to a standby. Clients pause, then reconnect.

### More than one active MDS

```bash
ceph fs set cephfs max_mds 2
```

This helps only if several busy directory trees keep one MDS CPU at its limit. It does not make one directory faster. Pin directories so that the split is predictable:

```bash
setfattr -n ceph.dir.pin -v 1 /mnt/cephfs/projects
```

If there are not enough daemons, health shows `MDS_UP_LESS_THAN_MAX`. Reduce `max_mds` to 1 before an upgrade; cephadm does it for you.

## Add a data pool

An EC pool for large files, with [overwrites enabled](../rados/erasure-coding.md#overwrites):

```bash
ceph osd pool create cephfs-ec erasure ec42-hdd --bulk
ceph osd pool set cephfs-ec allow_ec_overwrites true
ceph fs add_data_pool cephfs cephfs-ec
setfattr -n ceph.dir.layout.pool -v cephfs-ec /mnt/cephfs/archive
getfattr -n ceph.dir.layout /mnt/cephfs/archive
```

A layout applies to **new files** only. In the lab, writing again to an existing file kept it in the old pool. To move files, copy them to a new name and rename. The client needs the `p` flag in its MDS capability to change a layout.

## Take a file system offline

`ceph fs fail cephfs` stops all ranks. All clients hang. Use it only when a runbook or the shutdown SOP says so. Bring it back with:

```bash
ceph fs set cephfs joinable true
ceph fs status cephfs
```

In the lab, the MDS was active again after a few seconds.

## Remove

`ceph fs volume rm` deletes the pools and all data. Follow [Remove CephFS](../../sop/removal/remove-cephfs.md).

## Official references

- [FS volumes and subvolumes](https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/)
- [Create a file system](https://docs.ceph.com/en/umbrella/cephfs/createfs/)
- [Standby daemons](https://docs.ceph.com/en/umbrella/cephfs/standby/), [Multiple active MDS](https://docs.ceph.com/en/umbrella/cephfs/multimds/)
- [File layouts](https://docs.ceph.com/en/umbrella/cephfs/file-layouts/)
