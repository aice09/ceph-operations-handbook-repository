---
title: "Benchmarking RADOS, RBD and RGW on a test pool"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (rados and rbd flags from the 21.2.2 man pages and rbd tool sources)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Benchmarking RADOS, RBD and RGW on a test pool

> **STOP — CONFIRM** — `rados cleanup`, `rbd rm` and pool creation change or delete data. Get the owner's approval for the test pool name and run before you start.

> **CAUTION** — benchmarks write, and cleanup deletes, objects. Run them only against a dedicated test pool that holds
> no data you need. Never run them on a production pool, a pool with quotas or protection flags set for production,
> or a pool that backs live images or buckets. Benchmarks also consume I/O that production clients need, so run them
> in an agreed window and watch [alerts](alerts.md) while they run.

## Before you start

1. Create a test pool with a name that says so, for example `REPLACE_WITH_TEST_POOL`. Do not reuse an existing pool.
2. Check that the pool is empty and that no production client uses it:

```bash
ceph osd pool create REPLACE_WITH_TEST_POOL
ceph osd pool application enable REPLACE_WITH_TEST_POOL rados
rados -p REPLACE_WITH_TEST_POOL ls | head
```

3. Confirm the cluster is healthy before the run: `ceph -s` and `ceph health detail` should show no recovery in progress.
   A benchmark during recovery measures recovery, not your hardware.
4. Record the cluster state, the client host, the run name and the start time. You will need them to compare runs.

**STOP — CONFIRM** — before you create a pool, confirm with the owner that the name and placement are approved. Pool
deletion needs `mon_allow_pool_delete` and is covered in [danger commands](../cheatsheets/danger-commands.md).

## OSD bench (one device)

`ceph tell osd.N bench` writes a fixed amount of data to one OSD, so you can compare devices of the same model. It writes to
the OSD's store, so run it only on an OSD that you can afford to load, or before the OSD holds data.

```bash
OSD_ID=0
ceph tell "osd.$OSD_ID" bench 104857600 4194304
```

Lab output (19.2.3), 100 MiB in 4 MiB blocks

```json
{
    "bytes_written": 104857600,
    "blocksize": 4194304,
    "elapsed_sec": 0.166205029,
    "bytes_per_sec": 630893064.01191986,
    "iops": 150.41662788675305
}
```

Compare all OSDs of the same model. The absolute value matters less than the one that differs.

The scheduler uses a capacity value that each OSD measures at its first start. A wrong value limits the OSD for good:

```bash
ceph config dump | grep osd_mclock_max_capacity_iops
ceph config show osd.0 osd_mclock_max_capacity_iops_hdd
```

## RADOS write, sequential read and random read

`rados bench <seconds> <mode>` writes or reads objects. The man page documents `write`, `seq` and `rand` modes. Use
`--no-cleanup` on the write run so the read runs have objects to read. `--run-name` labels a run so you can clean it up
later. The default number of parallel writes is 16 (man page).

```bash
rados bench -p REPLACE_WITH_TEST_POOL 60 write --no-cleanup --run-name REPLACE_WITH_RUN_NAME
rados bench -p REPLACE_WITH_TEST_POOL 60 seq --run-name REPLACE_WITH_RUN_NAME
rados bench -p REPLACE_WITH_TEST_POOL 60 rand --run-name REPLACE_WITH_RUN_NAME
```

Then remove the bench objects. Cleanup removes objects by run name or prefix:

```bash
rados -p REPLACE_WITH_TEST_POOL cleanup --run-name REPLACE_WITH_RUN_NAME
```

**CAUTION** — `rados cleanup` deletes objects that match the run name or prefix. Check the pool name and run name
twice before you press Enter. Never run it against a pool that holds other data, even with a matching prefix.

The `-b` (object size) and `-t` (concurrent operations) flags also exist in the `rados bench` man page; check the
exact spelling with `rados bench --help` on your release before you script a sweep.

**UNVERIFIED** — the exact default object size and the defaults for `-b` and `-t` on Umbrella 21.2.x. The man page
states the parallel-write default; confirm the rest on your release.

## RBD block benchmark

`rbd bench` exercises an image. Use a test image in the test pool only. The flags `--io-type`, `--io-size`,
`--io-threads`, `--io-total` and `--io-pattern` exist in the rbd tool sources in the 21.2.2 tree.

```bash
rbd create REPLACE_WITH_TEST_POOL/bench-image --size 10G
rbd bench --io-type write --io-size 4K --io-threads 16 --io-total 1G --io-pattern rand REPLACE_WITH_TEST_POOL/bench-image
rbd bench --io-type read --io-size 4K --io-threads 16 --io-total 1G --io-pattern rand REPLACE_WITH_TEST_POOL/bench-image
rbd rm REPLACE_WITH_TEST_POOL/bench-image
```

**CAUTION** — `rbd rm` deletes the test image and its data. Confirm the image name is the test image before you run it.
See [danger commands](../cheatsheets/danger-commands.md) for the RBD removal rules and the trash commands.

Read the `--io-type` values from `rbd bench --help` on your release: the sources list `read`, `write`, `readwrite`
and `rw`. Use `rw` only if you have checked the option spelling.

## fio with the rbd engine

**UNVERIFIED** — fio's `ioengine=rbd` job options. The 21.2.2 documentation in this snapshot does not document a fio
job file for RBD, so this handbook does not give a job file. If you use fio, take the job options from the fio
documentation for your fio version, point them at the test image only, and check the engine name with
`fio --enghelp` on the client host.

## RGW object benchmark

Use an S3 client or `s3bench`-style tool against a test bucket, not a production bucket. This handbook does not
include a verified RGW benchmark tool. Create a test user and bucket with the [RGW cheatsheet](../cheatsheets/rgw.md),
and delete the test bucket and user afterwards.

**CAUTION** — `radosgw-admin bucket rm --purge-objects` and `radosgw-admin user rm --purge-data` delete data. Use
them only on the test bucket and user you created.

## Recording results

For each run, keep:

- Cluster version (`ceph version`), OSD count and device types, and the test pool's replication or EC profile.
- Command line, run name, duration, object size, thread count.
- Average and p99 latency, throughput, and the OSD latency metrics in [metrics guide](metrics-guide.md) for the same window.
- The cleanup command you ran and its result.

## Related

- [Performance tuning](performance-tuning.md) for the options to compare after a change.
- [Capacity planning](capacity-planning.md) for test-pool sizing.
- [Danger commands](../cheatsheets/danger-commands.md) for the rules on deletes.
