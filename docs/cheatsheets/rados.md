---
title: "Cheatsheet: rados object commands, usage and benchmarks"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 man page; lab output from 19.2.3)"
deployment: "any"
verified: "2026-12-23"
---

# Cheatsheet: rados object commands, usage and benchmarks

> **CRITICAL** — `rados` works on raw objects. It does not know images, buckets or files. Writing to or deleting from a
> pool that belongs to RBD, CephFS or RGW corrupts their data. Use it to read, and to write only in a pool you own.
> `put`, `rm` and `cleanup` change data; the STOP blocks below say when to confirm first.

Options: `-p POOL`, `-N NAMESPACE` (default namespace if omitted), `--all` for all namespaces, `--pgid PGID` for one PG.
Upstream: [rados manual page](https://docs.ceph.com/en/umbrella/man/8/rados/).

## Pools and usage

| Command | What it does | Class |
|---|---|---|
| `rados lspools` | Pool names. | SAFE |
| `rados df` | Objects, copies, missing and degraded counts, and I/O by pool. | SAFE |
| `rados -p POOL ls` | Object names. Reads all PGs of the pool: long and heavy on a big pool. Pipe into `head`. | SAFE |
| `rados --pgid PGID ls` | Objects of one PG. Lighter than listing the whole pool. | SAFE |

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

| Command | What it does | Class |
|---|---|---|
| `rados -p POOL stat OBJ` | Size and modification time. | SAFE |
| `rados -p POOL get OBJ FILE` | Reads an object to a file. | SAFE |
| `rados -p POOL put OBJ FILE` | Writes the whole object. Overwrites without asking. | CRITICAL |
| `rados -p POOL rm OBJ` | Deletes an object. No undo. | CRITICAL |
| `rados -p POOL listxattr OBJ`, `listomapvals OBJ` | Extended attributes and omap keys. | SAFE |
| `rados -p POOL listwatchers OBJ` | Clients that watch an object. Finds who holds an RBD header. | SAFE |

> **STOP — CONFIRM**
> `put` and `rm` run here only on a test pool that you own, with a test object name. Name the pool and object, and get
> the owner's agreement, before you run them on any other pool.

```bash
POOL=REPLACE_WITH_TEST_POOL
OBJ=REPLACE_WITH_TEST_OBJECT
rados -p "$POOL" put "$OBJ" ./blob-test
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

| Command | What it does | Class |
|---|---|---|
| `rados list-inconsistent-pg POOL` | PGs with scrub errors. | SAFE |
| `rados list-inconsistent-obj PGID` | Which object, which OSD and which error. Empty if the last scrub is too old: start a deep scrub first. | SAFE |
| `rados list-inconsistent-snapset PGID` | Snapshot metadata errors. | SAFE |

```bash
rados list-inconsistent-pg raw
PGID=8.1e
rados list-inconsistent-obj "$PGID" --format=json-pretty
```

Lab output (19.2.3), healthy pool

```text
[]
```

Read `errors` and `shards` before `ceph pg repair`. A `read_error` on one shard points to a bad disk, and repair copies
from a good one. A `data_digest_mismatch` with no majority needs a decision by a person.

## Benchmark

| Command | What it does | Class |
|---|---|---|
| `rados bench -p POOL SECONDS write --no-cleanup` | Write test. Fills the pool and competes with clients. | CAUTION |
| `rados bench -p POOL SECONDS rand` | Random reads of objects the write test left behind. Mostly measures memory if the data is small. | CAUTION |
| `rados bench -p POOL SECONDS seq` | Sequential reads of the same objects. | CAUTION |
| `rados -p POOL cleanup` | Removes benchmark objects. An interrupted run leaves them behind. | CAUTION |

```bash
rados bench -p bench 60 write -b 4096 -t 16 --no-cleanup
rados -p bench cleanup
```

Lab output (19.2.3), from `cleanup`

```text
Removed 4940 objects
```

How to run a benchmark properly: [benchmarking](../monitoring/benchmarking.md).

## Errors

| Message | Cause |
|---|---|
| `(1) Operation not permitted` | No OSD capability for this pool or namespace. |
| `(2) No such file or directory` | The object or pool does not exist. |
| The command hangs | No OSD capability at all, or the PG is inactive. Use `timeout 15 rados …` in scripts. |

Capabilities for these errors: [CephX users and caps](../security/cephx-users-and-caps.md) and
[authentication troubleshooting](../security/auth-troubleshooting.md).

## Related

- [Danger commands](danger-commands.md) for `rados rm` and the other destructive forms.
- [Cluster status](cluster-status.md) for PG states and `ceph pg` commands.
- <https://docs.ceph.com/en/umbrella/man/8/rados/>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/>
