---
title: "Accidental pool deletion"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Accidental pool deletion

## Impact and data-loss risk

**There is no undelete.** `ceph osd pool rm` removes the pool from the OSD map, and the OSDs start to erase its PGs as soon as
they see the new map. There is no trash and no grace period, and no command brings the pool back. Everything in it is gone:
images, snapshots, trash and file systems. RBD snapshots do not help, because they live in the same pool.

Restoring an old monitor backup does not bring it back either. The OSDs have already acted on the newer map.

The only copies that may still hold data are the PGs on OSDs that were **down** when the pool was deleted. Those OSDs have
not seen the deletion yet.

> **STOP — CONFIRM** before any step that touches the OSDs of a deleted pool:
>
> - [ ] The pool ID and the time of the deletion are written down.
> - [ ] Every OSD that was down at that time is still offline. Nobody has started it.
> - [ ] The data owner and the incident commander know about the loss, and agree to the salvage attempt.

## Decision tree

```mermaid
flowchart TD
  A[Pool deleted] --> B[Record the time and the pool ID]
  B --> C{RBD mirror, multisite or CephFS mirror}
  C -- yes --> D[Isolate the replica, then fail over]
  C -- no --> E{Backup outside this cluster}
  E -- yes --> F[Recreate the pool and restore]
  E -- no --> G{Any OSD down since before the deletion}
  G -- yes --> H[Keep it offline and export its PGs of the old pool ID]
  G -- no --> I[Accept the loss]
```

## Diagnosis

Find out who deleted the pool, when, and what the pool was:

```bash
ceph osd pool ls detail
ceph log last 1000 info audit | grep "osd pool rm"
ceph osd dump | head -5
ceph pg stat
```

`Lab output (19.2.3)`: the audit line for the deletion:

```text
entity='client.admin' cmd=[{"prefix": "osd pool rm", "pool": "unf", "pool2": "unf", "yes_i_really_really_mean_it": true}]: dispatch
```

The pool ID is in `ceph osd dump` and `ceph osd pool ls detail`, for a pool that still exists. After the deletion, keep the ID
from the notes made at the time.

## Remediation

### Step 1 — Isolate the copies

If the pool was mirrored, make sure the deletion does not travel further. Stop `rbd-mirror` and promote the secondary images.
The steps are in [disaster recovery planning](disaster-recovery-planning.md), strategies 1 and 2 for RBD.

### Step 2 — Restore from a backup

Recreate the pool with the same name, rule, `size` and `pg_num`, enable the application on it, and restore. The new pool has a
**new ID**. Clients that store the pool ID need remapping. ceph-csi volume handles contain the pool ID, for example.

### Step 3 — Salvage from OSDs that were down

OSDs that were down when the pool was deleted have not seen the deletion. They still hold their PGs. **Do not start them.** Once
they join the cluster they erase the PGs of the deleted pool within seconds. Keep them offline, export each PG of the old pool ID
from the stopped OSD, and import the objects into a new pool.

Find the PGs of the old pool ID on the stopped OSD, then export one PG:

```bash
OLD_POOL_ID=11
OSD_ID=2
mkdir -p /root/export
cephadm shell --name osd.$OSD_ID -- ceph-objectstore-tool \
  --data-path /var/lib/ceph/osd/ceph-$OSD_ID --op list-pgs | grep "^$OLD_POOL_ID\."
cephadm shell --name osd.$OSD_ID --mount /root/export:/export -- ceph-objectstore-tool \
  --data-path /var/lib/ceph/osd/ceph-$OSD_ID --pgid 11.0 --op export --file /export/pg-11.0.export
```

Import the export into a pool that exists. The import reads the file from standard input, as the 21.2.2 `rados` manual page
shows, and it writes only to the pool named by `-p`:

```bash
rados -p restored import --dry-run < /root/export/pg-11.0.export
rados -p restored import < /root/export/pg-11.0.export
```

`Lab output (19.2.3)`: the export and the import of one PG, with a test object read back afterwards. The lab used a
pool named `gone2` and a file named `gone.exp`:

```text
pgs of deleted pool still on stopped osd.2:  4
Export successful
$ rados -p gone2 import gone.exp
Importing from pgid 11.0
Write #11:18137794:::a:head#
$ rados -p gone2 get a -
hello
after start:
0
```

This is salvage, not an undelete. It returns only the PGs this OSD held, in the state they had when the OSD stopped. It works
for replicated pools. Erasure-coded shards are not replicated objects, and this procedure is not verified for them.

> **UNVERIFIED** — the `--dry-run` form of `rados import` on 19.2.3 and 21.2.2 was not run in the lab. The 21.2.2 manual lists it.

### Step 4 — Cut power to the OSD hosts (last resort)

If the pool was deleted seconds ago and the data is critical, cutting power to all OSD hosts stops the erasing. It causes a
full outage. PGs that are not yet erased could then be exported as in step 3.

> **UNVERIFIED** — step 4 was not tested and is not an upstream procedure. Do not count on it in a recovery plan.

## Prevention

Set two locks. Both must be open before a pool can be deleted:

```bash
ceph config set mon mon_allow_pool_delete false
ceph osd pool set rbd nodelete true
```

`Lab output (19.2.3)`: the refusal when the monitor option is off:

```text
Error EPERM: pool deletion is disabled; you must first set the mon_allow_pool_delete config option to true before you can destroy a pool
```

In the lab, a line `mon_allow_pool_delete = false` in the local `ceph.conf` of the monitors took precedence over
`ceph config set mon mon_allow_pool_delete true`, and the deletion stayed impossible. Use the configuration file for the
strongest lock.

Also keep the `client.admin` key off application servers, and keep a backup outside the cluster.

## Validation

Mount or read the restored data with the application. Compare object counts with the last known `ceph df detail`.

## Escalation

Tell the data owner and management at once. Every hour spent hoping for a backup that does not exist is an hour lost
from the restore.

## Official references

- [Pools](https://docs.ceph.com/en/umbrella/rados/operations/pools/)
- [Monitor Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/)
- [ceph-objectstore-tool](https://docs.ceph.com/en/umbrella/man/8/ceph-objectstore-tool/)
