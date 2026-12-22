---
title: "Disaster recovery planning"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Disaster recovery planning

## Impact and data-loss risk

Three copies protect against broken disks and hosts. They do not protect against fire, a deleted pool, ransomware, a software bug or a stolen
admin key. For those you need a second copy that the cluster cannot reach.

| Event | Protects | Does not protect |
|---|---|---|
| Disk or host failure | Replication, EC | |
| Site loss | Stretch cluster, mirroring, multisite, off-site backup | Snapshots in the same cluster |
| Deletion by mistake | Snapshots, trash, versioning, backup | Replication; mirroring that copies the deletion |
| Pool deletion | Backup, mirror in another cluster | Snapshots, trash, monitor backup |
| Stolen admin key | Offline or immutable backup | Everything reachable with that key |
| All monitors lost | Monitor backup, partly the OSDs | |

Mirroring is not backup. Use both.

## Decision tree

```mermaid
flowchart TD
  A[Primary site down] --> B{Back before the RTO ends?}
  B -- yes --> C[Repair, cluster-outage]
  B -- no --> D{Is the primary really stopped?}
  D -- unknown --> E[Fence it: power, network, client access]
  E --> F
  D -- yes --> F{Replica fresh enough for the RPO?}
  F -- yes --> G[Promote the secondary]
  F -- no --> H[Business decision: lose data or wait]
  G --> I[Switch clients, run on site B]
  I --> J[Failback: resync, demote, promote]
```

## Diagnosis

### Set RPO and RTO per service

RPO is how much recent data you may lose. RTO is how long the service may be down. Ask the owner, then choose:

| RPO | Block | File | Object |
|---|---|---|---|
| 0 | Stretch cluster | Stretch cluster | Stretch cluster |
| Seconds | RBD mirroring, journal | — | RGW multisite (asynchronous) |
| Minutes to hours | RBD mirroring, snapshots | CephFS snapshot mirroring | RGW multisite |
| A day | `rbd export-diff` or backup software | Backup software from snapshots | Bucket copy to another system |

All mirroring in Ceph is asynchronous. The real RPO is the schedule **plus** the transfer time. RTO includes detecting, deciding, fencing,
promoting and moving clients; only a drill gives you the number.

### Is the replica usable right now?

```bash
rbd mirror pool status rbd --verbose
ceph fs snapshot mirror daemon status
radosgw-admin sync status
```

Alert on these, not only on cluster health. A mirror that stopped weeks ago is the most common surprise.

## Remediation

### Block storage

Set up snapshot-based mirroring ([details](../storage/rbd/mirroring.md)):

```bash
rbd mirror pool enable --site-name site-a rbd image
rbd mirror pool peer bootstrap create --site-name site-a rbd > /root/peer-token
rbd mirror image enable rbd/vol snapshot
rbd mirror snapshot schedule add --pool rbd 1h
```

On site B, after moving the token securely (it contains a key):

```bash
rbd mirror pool enable --site-name site-b rbd image
rbd mirror pool peer bootstrap import --site-name site-b rbd /root/peer-token
```

Enabling, bootstrap creation, scheduling, demote and forced promote were run on one lab cluster. Replication between two sites was not.

**Planned failover:** stop clients, `rbd mirror pool demote rbd` on A, wait until B is in sync, `rbd mirror pool promote rbd` on B.

**Disaster failover** loses everything since the last completed mirror snapshot:

> **STOP — CONFIRM**
>
> - [ ] Site A is fenced: no client there can write.
> - [ ] The time of the last synchronised snapshot is known, and the owner accepts that RPO.
> - [ ] Someone with authority declared the disaster.

```bash
rbd mirror pool promote --force rbd
```

**Failback:** both sides now claim to be primary (split-brain). Demote A and discard its changes: `rbd mirror image demote rbd/vol`, then
`rbd mirror image resync rbd/vol` on A. When it is in sync, do a planned failover back. `resync` deletes the local image and copies it
again: check twice that you are on the outdated side.

### File storage

Mirror directories with snapshots. The daemon runs on the **source** side:

```bash
ceph orch apply cephfs-mirror
ceph mgr module enable mirroring
ceph fs snapshot mirror enable cephfs
ceph fs snapshot mirror peer_bootstrap import cephfs "$(cat /root/cephfs-peer-token)"
ceph fs snapshot mirror add cephfs /projects
```

The token comes from `ceph fs snapshot mirror peer_bootstrap create` on the target. Only directories with a
[snapshot schedule](../storage/cephfs/snapshots.md) produce new recovery points.

There is **no promote command**. For a failover: stop the mirror, choose the last complete snapshot in `.snap` on the target, and restore the live
tree from it, because the live tree may contain a half-finished transfer. Then mount clients there. Failback means setting up mirroring in the other
direction.

### Object storage

[Multisite](../storage/rgw/multisite.md) replicates buckets and users between zones. If the master zone is lost, on the secondary:

```bash
radosgw-admin zone modify --rgw-zone=site-b --master --default
radosgw-admin period update --commit
ceph orch restart rgw.site-b
```

If the zone was read-only, add `--read-only=false`. Then point DNS to site B.

Failback: on the recovered zone pull the realm from the current master (`radosgw-admin realm pull --url=... --access-key=... --secret=...`), make it master
again with the same commands, and restart its gateways. Let the sync finish first.

Deletions replicate too. Versioning or object lock is the protection against those.

### Back up the cluster's own state

These files are small. Without them a rebuild takes days longer. Store them encrypted, outside the cluster.

```bash
umask 077
D=/root/ceph-state-$(date +%F)
mkdir -p $D
ceph mon getmap -o $D/monmap
ceph osd getmap -o $D/osdmap
ceph osd getcrushmap -o $D/crushmap
ceph osd pool ls detail -f json > $D/pools.json
ceph osd tree -f json > $D/osd-tree.json
ceph fs dump -f json > $D/fsmap.json
ceph config dump -f json > $D/config.json
ceph config generate-minimal-conf > $D/ceph.conf
ceph orch ls --export > $D/services.yaml
ceph orch host ls -f json > $D/hosts.json
ceph auth export -o $D/keyring.all
ceph config-key dump > $D/config-key.json
```

> `keyring.all` and `config-key.json` contain **every key of the cluster**, the SSH key of cephadm and the dm-crypt keys. Whoever has them owns the
> data. Encrypt them before they leave the host, for example with `gpg --encrypt`.

These commands were run in the lab, except for the two `ceph orch` lines and the final layout of the directory.

What each file is good for:

| File | Needed when |
|---|---|
| `keyring.all` | [Monitor rebuild](mon-quorum-loss.md#no-monitor-survives): the only source of client keys |
| `config-key.json` | Encrypted OSDs, cephadm state |
| `fsmap.json` | Recreating CephFS with the right pools and ID |
| `config.json`, `services.yaml` | Restoring settings and services |
| `crushmap` | Undoing a bad CRUSH change |
| `monmap` | Reference when editing; monitor addresses |

### Monitor backup (Umbrella and later)

Umbrella 21.2 can back up the complete monitor store. 19.2 and 20.2 cannot. It is off by default:

```bash
ceph config set mon mon_backup_path '/var/backups/ceph/mon/$cluster-$id'
ceph config set mon mon_backup_interval 3600
ceph config set mon mon_backup_cleanup_interval 86400
```

| Option | Default | Note |
|---|---|---|
| `mon_backup_interval` | 0 (off) | Seconds |
| `mon_backup_cleanup_interval` | 0 (off) | Without it, backups pile up until the disk is full |
| `mon_backup_keep_last`, `_hourly`, `_daily` | 6, 5, 7 | Retention |
| `mon_backup_min_avail` | 10 % | No backup below this free space |

By hand, on the monitor host:

```bash
MON=ceph-mon-01
cephadm shell --name mon.$MON -- ceph daemon mon.$MON backup
```

- The backup covers what a rebuild from OSDs cannot: dm-crypt keys, cephadm state, configuration.
- It lies on the monitor's own disk. **Copy the whole directory off the host**; single versions share files.
- In a cephadm container the path must be on a mounted volume, or the backup disappears with the container.
- It contains the `mon.` key: treat it as a secret.
- Backups belong to one monitor and cannot be swapped.
- Alert when the metric `backup_last_success` is older than twice the interval.
- It does not bring back deleted pools.

> **UNVERIFIED** — described from the 21.2.2 documentation and option list. The lab release lacks the feature, and we could not check which path
> cephadm mounts for it.

Restore: [monitor quorum loss](mon-quorum-loss.md#no-monitor-survives-restore-an-umbrella-backup).

## Validation

A plan that was never tested is a wish. Schedule drills and measure RPO and RTO:

| Drill | How often | Passes when |
|---|---|---|
| Restore one RBD image, one directory, one bucket from backup | Monthly | Checksums match |
| Restore cluster state files to a lab, open them with `monmaptool --print` and `crushtool -d` | Quarterly | Readable and current |
| Rebuild monitors from OSDs on a test cluster | Twice a year | Team finishes with the runbook alone |
| Planned failover and failback of one service | Twice a year | RTO met, no data difference |
| Table-top: admin key stolen | Yearly | Everyone knows where the offline copy is |

Record for each drill: date, people, times, what was missing. Fix the runbook the same week.

## Escalation

Write down before the disaster: who may declare it, who may accept data loss, how to reach them without the systems that run on Ceph, and where
printed runbooks and offline keys are kept. If your password manager runs on this cluster, change that today.

## Official references

- [RBD Mirroring](https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/)
- [CephFS Snapshot Mirroring](https://docs.ceph.com/en/umbrella/cephfs/cephfs-mirroring/)
- [Multi-Site](https://docs.ceph.com/en/umbrella/radosgw/multisite/)
- [Monitor Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/)
- [Stretch Clusters](https://docs.ceph.com/en/umbrella/rados/operations/stretch-mode/)
