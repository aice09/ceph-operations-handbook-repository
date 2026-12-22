---
title: "Accidental pool deletion"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Accidental pool deletion

## Impact and data-loss risk

**There is no undelete.** `ceph osd pool rm` removes the pool from the OSD map, and the OSDs begin at once to erase its PGs. There is no
trash, no grace period, and no command that brings it back. Everything in the pool is gone: images, snapshots, trash and file
systems. RBD snapshots do not help, because they live in the same pool.

Restoring an old monitor backup does not bring it back either: the OSDs have already acted on the newer map.

## Decision tree

```mermaid
flowchart TD
  A[Pool deleted] --> B[Record the time and the pool ID]
  B --> C{RBD mirror, multisite or CephFS mirror?}
  C -- yes --> D[Isolate the replica, then fail over]
  C -- no --> E{Backup outside this cluster?}
  E -- yes --> F[Recreate the pool, restore]
  E -- no --> G{Any OSD down since before the deletion?}
  G -- yes --> H[Keep it offline, export its PGs]
  G -- no --> I[Accept the loss]
```

## Diagnosis

Who, when and what:

```bash
ceph osd pool ls detail
ceph log last 1000 info audit | grep "osd pool rm"
ceph osd dump | head -5
ceph pg stat
```

`Lab output (19.2.3)`

```text
entity='client.admin' cmd=[{"prefix": "osd pool rm", "pool": "unf", "pool2": "unf", "yes_i_really_really_mean_it": true}]: dispatch
```

Ten seconds after the deletion in the lab, the stopped OSD no longer contained a single PG of the pool. On large pools the erasing takes
longer, but it cannot be paused with a flag.

## Remediation

1. **Isolate copies first.** If the pool is mirrored, make sure that the deletion does not travel: stop `rbd-mirror`, and promote the secondary
   images ([disaster recovery](disaster-recovery-planning.md#block-storage)).
2. **Restore from backup.** Recreate the pool with the same name, rule, `size` and `pg_num`, enable the application, and restore. The new
   pool has a **new ID**. Clients that store the ID (ceph-csi volume handles contain it) need remapping.
3. **Look for OSDs that were down when the pool was deleted.** They have not seen the deletion and still hold their PGs. This includes
   disks that failed or were pulled recently. **Do not start them**: they erase the PGs within seconds of joining. Keep them offline, export each PG
   of the old pool ID, and import the objects into a new pool:

```bash
OLD_POOL_ID=11
OSD_ID=2
cephadm shell --name osd.$OSD_ID -- ceph-objectstore-tool \
  --data-path /var/lib/ceph/osd/ceph-$OSD_ID --op list-pgs | grep "^$OLD_POOL_ID\."
cephadm shell --name osd.$OSD_ID --mount /root/export:/export -- ceph-objectstore-tool \
  --data-path /var/lib/ceph/osd/ceph-$OSD_ID --pgid 11.0 --op export --file /export/pg-11.0.export
rados -p restored import /root/export/pg-11.0.export
```

`Lab output (19.2.3)` — osd.2 was stopped before the pool was removed:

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

   This is salvage, not an undelete. It returns only the PGs that this OSD held, in the version from when it stopped, and only for replicated
   pools: `rados import` refuses erasure-coded shards.
4. **Deleted seconds ago and the data is priceless?** Cutting power to all OSD hosts stops the erasing, at the price of a full outage. PGs that are not yet
   erased could then be exported as in step 3.

> **UNVERIFIED** — step 4 was not tested and is not an upstream procedure. Do not count on it in a recovery plan.

### Prevention

Two locks. Both must be open to delete a pool:

```bash
ceph config set mon mon_allow_pool_delete false
ceph osd pool set rbd nodelete true
```

`Lab output (19.2.3)`

```text
Error EPERM: pool deletion is disabled; you must first set the mon_allow_pool_delete config option to true before you can destroy a pool
```

A line `mon_allow_pool_delete = false` in the local `ceph.conf` of the monitors is even stronger: in the lab it won over
`ceph config set mon mon_allow_pool_delete true`, and deletion stayed impossible.

Also: no `client.admin` key on application servers, and a backup outside the cluster.

> **STOP — CONFIRM** — before any intended pool deletion: the name was read aloud by a second person, `rados df` shows no client I/O
> on the pool, `rbd ls` and `ceph fs ls` do not refer to it, and a restore of its backup was tested.

## Validation

Mount or read the restored data with the application. Compare object counts with the last known `ceph df detail`.

## Escalation

Tell the data owner and management immediately. Every hour of hope without a backup is wasted.

## Official references

- [Pools](https://docs.ceph.com/en/umbrella/rados/operations/pools/)
- [Monitor Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/)
