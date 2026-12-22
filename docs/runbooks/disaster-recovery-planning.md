---
title: "Disaster recovery planning: backups, mirroring, RPO and RTO"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (monitor backups: Umbrella 21.2.x only)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Disaster recovery planning: backups, mirroring, RPO and RTO

> **CAUTION** — the commands here create snapshots, schedules and peer relationships, and some of them (promote, force
> promote) change which copy is writable. Planning and test restores are safe; promotion during a real incident is a
> decision for the incident commander.

## Impact and data-loss risk

Ceph replicates or erasure-codes data inside one cluster. That protects against disk and host failure. It does not
protect against deletion, ransomware, operator error, a bad upgrade or the loss of the whole site. Disaster recovery means
a second copy, held somewhere else, that you have restored at least once.

Two numbers drive the design:

- **RPO** (recovery point objective): how much data, measured in time, you accept losing. A 1-hour RPO means a copy at
  least every hour.
- **RTO** (recovery time objective): how long the service may be down. It sets how much of the restore is prepared in
  advance (a warm standby) and how much is a restore from backup.

Write both down per service and per pool before you choose a method.

## Decision tree

```mermaid
flowchart TD
  A[Service needs DR] --> B{Which service}
  B -- RBD images --> C{RPO under one hour}
  C -- yes --> D[Snapshot-based mirroring to a second cluster]
  C -- no --> E[Periodic export-diff to a backup target]
  B -- CephFS --> F[CephFS snapshot mirroring to a peer filesystem]
  F --> G[Also back up the data with an offsite tool]
  B -- RGW buckets --> H{Need the second site to serve reads and writes}
  H -- yes --> I[Multisite zone in a zonegroup]
  H -- no --> J[Bucket replication or periodic copy with an S3 client]
  D --> K[Test restore quarterly]
  E --> K
  G --> K
  I --> K
  J --> K
```

## Diagnosis

Review what exists before you add anything:

```bash
ceph health detail
ceph orch ls --export
ceph config dump | head -n 50
rbd mirror pool status POOL_NAME
```

Replace `POOL_NAME` with a pool that uses RBD mirroring. The `rbd mirror pool status` command reports whether mirroring is
enabled for a pool; see the RBD mirroring page for its exact output at this release.


Write down, for each service: the RPO, the RTO, the owner, the backup method and the last successful test restore.

## Remediation

### Strategy 1 — RBD images: incremental export

For a copy that is not a live mirror, take a snapshot and send only the changes since the last copy with `export-diff`:

```bash
POOL=rbd-app
IMAGE=db-volume
SNAP_NEW=backup-2026-12-23
SNAP_OLD=backup-2026-12-22
rbd snap create $POOL/$IMAGE@$SNAP_NEW
rbd export-diff --from-snap $SNAP_OLD $POOL/$IMAGE@$SNAP_NEW /backups/$IMAGE-$SNAP_NEW.diff
```

The first copy is a full export (`rbd export`), and each later one is a diff from the previous snapshot. Keep the snapshot
chain intact: removing an earlier snapshot breaks the next diff. Restore by importing the full image and then applying
the diffs in order with `rbd import-diff`:

```bash
rbd import-diff /backups/$IMAGE-$SNAP_NEW.diff $POOL/$IMAGE-restored
```

### Strategy 2 — RBD images: snapshot-based mirroring

For a short RPO, mirror to a second cluster. Create peers with a bootstrap token, enable mirroring for the pool, and
schedule mirror snapshots:

```bash
rbd mirror pool peer bootstrap create --site-name site-a rbd-app > /root/peer-token
rbd mirror snapshot schedule add --pool rbd-app 1h
```

On the second cluster, import the token with `rbd mirror pool peer bootstrap import`. The token is a secret: store it
in the secret store, not in a shell history or a ticket.

Promotion of the second site is a planned or incident action (`rbd mirror image promote`, or `rbd mirror pool promote`).
Demote the first site before you promote the second in a planned move. See [RBD mirroring](../storage/rbd/mirroring.md).

### Strategy 3 — CephFS snapshot mirroring

Enable mirroring on the filesystem and add the peer:

```bash
FS_NAME=cephfs
ceph fs snapshot mirror enable $FS_NAME
ceph fs snapshot mirror peer_add $FS_NAME client.mirror_remote@remote_ceph remote_fs
ceph fs snapshot mirror daemon status
```

CephFS mirroring copies snapshots, not live state. Schedule snapshots for the directories you need, and treat the mirror as
a copy with the snapshot's RPO.

### Strategy 4 — RGW multisite

A second zone in the same zonegroup replicates buckets and users. Check sync with `radosgw-admin sync status` on each
zone. Zone creation and failover are in the multisite page; they are not repeated here.

### What to save outside the cluster

Save these on a schedule, to storage that is not in the same failure domain:

```bash
ceph osd getmap -o osdmap.bin
ceph mon getmap -o monmap.bin
ceph osd getcrushmap -o crushmap.bin
ceph config dump > config-dump.txt
ceph orch ls --export > orch-specs.yaml
```

Save the CephX keys and caps through the secret store or the key owner's process; do not write them to a plain file.
`ceph auth export` writes keys, so its output needs the same protection as a secret.

Umbrella 21.2.x adds monitor backups (`mon_backup_path`, `mon_backup_interval`), which keep RocksDB snapshots of the
monitor store on each monitor host. They are not a replacement for an offsite copy. Their options are in
[mon store recovery](mon-store-recovery.md).

## Validation

Test a restore, not just the backup. Once a quarter, for each service:

1. Restore one image or one bucket or one directory into a scratch pool or cluster.
2. Compare checksums or object counts with the source.
3. Time the restore and compare it with the RTO.
4. Record the result and the date. A backup with no test restore is not a backup you can rely on.

## Escalation

- A test restore fails, or takes longer than the RTO.
- The RPO is not met because a mirror or diff job has been failing.
- A decision to promote the second site is needed: the incident commander decides, with the owner of each service.

## Official references

- <https://docs.ceph.com/en/umbrella/rbd/rbd-snapshot/>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/>
- <https://docs.ceph.com/en/umbrella/cephfs/cephfs-mirroring/>
- <https://docs.ceph.com/en/umbrella/radosgw/multisite/>
- <https://docs.ceph.com/en/umbrella/man/8/rbd/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/>
