---
title: "rados cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# rados cheatsheet

`rados` works on raw objects. It does not know images, buckets or files. Writing to a pool that belongs to RBD, CephFS or RGW corrupts their data. Use it to read, and to write only in your own pools.

Options: `-p POOL`, `-N NAMESPACE` (default namespace if omitted), `--all` for all namespaces.

## Pools and usage

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rados lspools` | Pool names | SAFE | mon r | all | |
| `rados df` | Objects, copies, missing, I/O by pool | SAFE | mon r | all | |
| `rados -p POOL ls` | Object names | SAFE | osd r | all | Reads **all** PGs. Long and heavy on a big pool. Use `head` |
| `rados --pgid PGID ls` | Objects of one PG | SAFE | osd r | all | Better on big pools |
| `rados cppool A B` | Copies a pool | CRITICAL | osd rw | all | Does not copy snapshots. Not a way to migrate RBD, CephFS or RGW pools |
| `rados purge POOL --yes-i-really-really-mean-it` | Deletes all objects | CRITICAL | osd rw | all | No undo |

```bash
rados df
rados -p raw ls | head -5
```

Lab output (19.2.3), some columns removed

```text
POOL_NAME                     USED  OBJECTS  CLONES  COPIES  MISSING_ON_PRIMARY  UNFOUND  DEGRADED
raw                        5.5 GiB      474       0    1422                   0        0         0
vms                         84 KiB       15       0      45                   0        0         0
```

`MISSING_ON_PRIMARY` and `UNFOUND` must be 0.

## Objects

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rados -p POOL stat OBJ` | Size and time | SAFE | osd r | all | |
| `rados -p POOL get OBJ FILE` | Reads to a file | SAFE | osd r | all | |
| `rados -p POOL put OBJ FILE` | Writes the whole object | CRITICAL | osd w | all | Overwrites without a question |
| `rados -p POOL rm OBJ` | Deletes | CRITICAL | osd w | all | No undo |
| `rados -p POOL listxattr OBJ`, `listomapvals OBJ` | Attributes and omap | SAFE | osd r | all | |
| `rados -p POOL listwatchers OBJ` | Clients that watch an object | SAFE | osd r | all | Finds who holds an RBD header |

```bash
POOL=raw
OBJ=blob
dd if=/dev/urandom of=/tmp/blob bs=1000000 count=1 status=none
rados -p "$POOL" put "$OBJ" /tmp/blob
rados -p "$POOL" stat "$OBJ"
ceph osd map "$POOL" "$OBJ"
rados -p "$POOL" rm "$OBJ"
```

Lab output (19.2.3), from `stat`

```text
raw/blob mtime 2026-12-22T18:09:21.000000+0000, size 1000000
```

A put, a get and a comparison in a test pool is the quickest proof that RADOS works end to end.

## Inconsistent PGs

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rados list-inconsistent-pg POOL` | PGs with scrub errors | SAFE | admin | all | |
| `rados list-inconsistent-obj PGID` | Which object, which OSD, which error | SAFE | admin | all | Empty if the last scrub is too old. Start a deep scrub first |
| `rados list-inconsistent-snapset PGID` | Snapshot metadata errors | SAFE | admin | all | |

```bash
rados list-inconsistent-pg raw
PGID=8.1e
rados list-inconsistent-obj "$PGID" --format=json-pretty
```

Lab output (19.2.3), healthy pool

```text
[]
```

Read `errors` and `shards` before `ceph pg repair`. `read_error` on one shard means a bad disk, and repair copies from a good one. `data_digest_mismatch` with no majority needs a decision by a person.

## Benchmark

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `rados bench -p POOL SECONDS write --no-cleanup` | Write test | CAUTION | osd rw | all | Fills the pool and competes with clients |
| `rados bench -p POOL SECONDS rand` | Random read of the written objects | CAUTION | osd r | all | Mostly measures memory if the data is small |
| `rados -p POOL cleanup` | Removes benchmark objects | CAUTION | osd rw | all | An interrupted run leaves them behind |

```bash
rados bench -p bench 60 write -b 4096 -t 16 --no-cleanup
rados -p bench cleanup
```

Lab output (19.2.3)

```text
Removed 4940 objects
```

How to do it right: [Benchmarking](../monitoring/benchmarking.md).

## Errors

| Message | Cause |
|---|---|
| `(1) Operation not permitted` | No OSD capability for this pool or namespace |
| `(2) No such file or directory` | Object or pool does not exist |
| Hangs | No OSD capability at all, or the PG is inactive. Use `timeout 15 rados …` in scripts |

## Related pages

- <https://docs.ceph.com/en/umbrella/man/8/rados/>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/>
