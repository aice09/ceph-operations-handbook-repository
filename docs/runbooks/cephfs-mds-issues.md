---
title: "CephFS and MDS issues (MDS_SLOW_REQUEST, MDS_ALL_DOWN, FS_DEGRADED, MDS_DAMAGE)"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# CephFS and MDS issues (MDS_SLOW_REQUEST, MDS_ALL_DOWN, FS_DEGRADED, MDS_DAMAGE)

> **STOP — CONFIRM**
>
> Filesystem reset, journal reset, `fs rm`, `fs fail` with the confirmation flag, and the metadata repair tools change the
> metadata of the filesystem. Do not run them until every line is true and a second operator has agreed:
>
> - [ ] The metadata pool is backed up by a method the owner has tested, and the backup is verified by a restore test.
> - [ ] The damage is confirmed from `ceph health detail` and the MDS log, not from a client error alone.
> - [ ] Every step that is not destructive has been tried: MDS restart, the roadblock settings, and the standby replay.
> - [ ] The owners of the filesystem accept the consequence stated for each command below.
> - [ ] The disaster recovery documentation for experts is open and read; the steps are not repeated from memory.

> **CRITICAL** — a journal reset or filesystem reset discards journal entries and can leave files and directories
> inconsistent. Damage repair can make a damaged tree look healthy while it is not.

## Impact and data-loss risk

CephFS clients see hangs, `EIO` or stale handles while an MDS is slow, replaying or down. A `damaged` rank stops the
filesystem for the affected subtree. Metadata damage comes from RADOS data loss (for example, lost PGs in the metadata
pool) or from software faults. Data-pool damage loses file contents in the affected objects and does not repair metadata.

## Decision tree

```mermaid
flowchart TD
  A[MDS or FS health code] --> B{MDS_SLOW_REQUEST or MDS_TRIM only}
  B -- yes --> C[Load or journal trim. Work through the non-destructive steps]
  B -- no --> D{MDS_ALL_DOWN or FS_DEGRADED}
  D -- yes --> E{MDS in replay or reconnect}
  E -- yes --> F[Apply recovery roadblock settings and wait]
  E -- no --> G[Restart the MDS daemon]
  D -- no --> H{MDS_DAMAGE or damaged rank}
  H -- yes --> I[Confirm damage. Use the experts procedure with gates]
  H -- no --> J[Check clients and cache size]
  F --> V[Validation]
  G --> V
  C --> V
  J --> V
  I --> V
```

## Diagnosis

```bash
ceph health detail
ceph fs dump
ceph mds stat
ceph orch ps --daemon-type mds
```

`Lab output (19.2.3)`: `ceph health detail` on a file system with its only MDS gone:

```text
HEALTH_ERR 1 filesystem is degraded; 1 filesystem is offline
[ERR] MDS_ALL_DOWN: 1 filesystem is offline
    fs cephfs is offline because no MDS is active for it.
```

Show the MDS operations in flight on a daemon (run on its host, or through `cephadm shell`):

```bash
MDS_NAME=cephfs.ceph-mds-01.abcdef
cephadm shell --name mds.$MDS_NAME -- ceph daemon mds.$MDS_NAME dump_ops_in_flight
```

Read the MDS log:

```bash
cephadm logs --name mds.$MDS_NAME
```

Health codes and their meaning are listed in the CephFS health messages reference. In brief:

- `MDS_SLOW_REQUEST`, `MDS_SLOW_METADATA_IO`: metadata operations are slow.
- `MDS_TRIM`, `MDS_CACHE_OVERSIZED`: the MDS journal or cache is behind its limit.
- `MDS_ALL_DOWN`, `MDS_UP_LESS_THAN_MAX`, `FS_DEGRADED`: ranks are not active.
- `MDS_DAMAGE`, or `mds rank(s) ... are damaged`: metadata damage on a rank.
- `MDS_CLIENTS_LAGGY`, `MDS_HEALTH_CLIENT_LATE_RELEASE`: clients are not releasing capabilities.

`MDS_INSUFFICIENT_STANDBY` means the file system asks for more standby MDS daemons than are running. The count is set
with `standby_count_wanted`. Setting it to 1 is a configuration change, and it raises the warning at once when no standby exists:

```bash
ceph fs set cephfs standby_count_wanted 1
```

`Lab output (19.2.3)`: the warning after that change, on a file system with one MDS and no standby:

```text
[WRN] MDS_INSUFFICIENT_STANDBY: insufficient standby MDS daemons available
    have 0; want 1 more
```

## Remediation

### R1 — Slow requests and cache pressure (non-destructive)

Find the clients making the load in the `dump_ops_in_flight` output, and the client sessions on the MDS (see the
[MDS daemon commands](https://docs.ceph.com/en/umbrella/cephfs/mds-daemon-commands/) page for the session commands at this
release). Ask the owner of the heaviest client to reduce its load before changing the MDS.

### R2 — Recovery roadblocks (set during recovery, unset afterwards)

These settings reduce the chance that recovery starts again or stalls. Record the values before changing them, and undo
each one after the filesystem is `up:active`:

```bash
ceph config set mds mds_deny_all_reconnect true
ceph config set mds mds_heartbeat_grace 3600
ceph config set mds mds_oft_prefetch_dirfrags false
ceph fs set cephfs refuse_client_session true
```

Pause the asynchronous purge and clone threads of the volumes plugin while troubleshooting:

```bash
ceph config set mgr mgr/volumes/pause_purging true
ceph config set mgr mgr/volumes/pause_cloning true
```

Undo them with the same names set to `false`, or remove them with `ceph config rm`. Do not change `max_mds` to work
around a recovery problem; the guide warns that it can destabilise the cluster.

### R3 — Restart the MDS

Restart one standby or active MDS at a time, after the roadblock settings are in place:

```bash
ceph orch daemon restart mds.$MDS_NAME
ceph fs dump | grep -E "up:|failed|damaged"
```

### R4 — Damage on a rank (destructive; gated)

Metadata damage is repaired only by the experts procedure: export the journal first, then run the documented recovery
steps in order. The main destructive steps are:

- `cephfs-journal-tool journal reset`: discards the journal entries that the MDS has not yet applied.
- `ceph fs reset <fs> --yes-i-really-mean-it`: resets the filesystem map. Clients may need remounting.
- `ceph fs fail <fs> --yes-i-really-mean-it`: takes the filesystem offline.

> The journal reset flag is `--yes-i-really-really-mean-it` per the disaster-recovery experts page (Umbrella 21.2.2).

Before any of them, run the export and the first-damage check from the disaster recovery page:

```bash
cephfs-journal-tool journal export backup.bin
cephfs-journal-tool --rank=cephfs:0 journal inspect
```

`Lab output (19.2.3)`: `journal inspect` on a rank whose journal was damaged in replay:

```text
RANK  STATE   MDS
 0    replay   a
$ cephfs-journal-tool --rank=cephfs:0 journal inspect
Overall journal integrity: DAMAGED
Corrupt regions:
  0x401d63-ffffffffffffffff
```

The disaster recovery page for data-pool damage describes `cephfs-data-scan pg_files` to find the files in lost PGs. That
finds the damaged files; it does not repair them. Restore those files from backup and replace them, rather than overwriting
them in place.

### R5 — Data-pool damage

Lost data PGs in the data pool lose file contents, not metadata. Use `cephfs-data-scan pg_files` to list the affected
files, restore them from backup, and replace them with new inodes. Follow [inactive PGs](inactive-pgs.md) for the PG.

## Validation

```bash
ceph fs dump | grep -E "up:active|damaged"        # ranks active, none damaged
ceph health detail | grep -E "MDS_|FS_"            # nothing
```

Mount a test client, list a directory, write and read a small file. Then unset each roadblock setting from R2.

## Escalation

- Any `damaged` rank, or any step in R4 is considered.
- The metadata pool has lost PGs (see [inactive PGs](inactive-pgs.md) and [unfound objects](unfound-objects.md)).
- MDS does not reach `up:active` after the roadblock settings and a restart.

Escalate to the CephFS owner and the incident commander. The post-incident review must record every roadblock setting
changed and when it was reverted.

## Official references

- <https://docs.ceph.com/en/umbrella/cephfs/troubleshooting/>
- <https://docs.ceph.com/en/umbrella/cephfs/health-messages/>
- <https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/>
- <https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery-experts/>
