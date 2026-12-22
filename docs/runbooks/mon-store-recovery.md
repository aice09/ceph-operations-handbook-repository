---
title: "Monitor store recovery (corruption, backups, rebuild from OSDs, monmap)"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (monitor backups: Umbrella 21.2.x only)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Monitor store recovery (corruption, backups, rebuild from OSDs, monmap)

> **STOP — CONFIRM**
>
> Every step on this page changes the monitor store or the monmap. Do not run a restore, rebuild, `--inject-monmap`,
> `monmaptool --rm` or `--extract-monmap` write until every line is true and a second operator has agreed:
>
> - [ ] The monitor's store directory is copied aside, and the copy is verified. Nothing is overwritten without a copy.
> - [ ] No other route is available: quorum cannot be restored by starting monitors (see [mon quorum loss](mon-quorum-loss.md)).
> - [ ] The cluster's keys are known. A restore or rebuild can change or lose CephX keys and auth caps, and the keys
>       of OSDs and daemons must be checked after.
> - [ ] The owners accept the consequence for each option below: changes made after the backup, the rebuilt cluster
>       map, or a monmap with monitors removed.
> - [ ] Each action is logged with a timestamp, the operator and the file paths used.

> **CRITICAL** — a restore discards everything written to the monitor store after the backup was taken. A rebuild from
> OSD copies cannot recover every key. A monmap edit with monitors removed can split the cluster.

## Impact and data-loss risk

The monitor store holds the cluster maps, auth records and the monmap. If every monitor store is lost or corrupt,
the cluster cannot form quorum and cannot change state. OSD data is not automatically lost, but without the maps the
cluster cannot place or serve it. The steps here are a last resort, and each one has a cost:

| Option | What it does | Consequence |
|---|---|---|
| Restore a Umbrella monitor backup | Restores the store from the backup version | Changes made after the backup are lost (auth, pools, CRUSH and so on). OSDs reconcile with the restored map. |
| Rebuild from OSDs | Collects each OSD's copy of the cluster map and rebuilds the store | Some keyrings are not recovered. MDS keyrings and any keyring added outside `ceph auth add` must be restored by hand. |
| Edit the monmap | Extracts, removes monitors, and injects a new monmap | The cluster forgets the removed monitors. Their old stores no longer match the map. |

## Decision tree

```mermaid
flowchart TD
  A[Monitor store corrupt or lost] --> B{Quorum can be restored by starting monitors}
  B -- yes --> C[Replace the monitor. See mon quorum loss]
  B -- no --> D{Umbrella backups exist for each monitor}
  D -- yes --> E[Restore each monitor from its own backup]
  D -- no --> F{Healthy OSDs with data}
  F -- yes --> G[Rebuild the store from OSD copies]
  F -- no --> H[Escalate. Restore the cluster from DR copies]
  E --> I{A majority can start}
  I -- yes --> V[Validation]
  I -- no --> J[Reduce the monmap to the surviving monitor]
  J --> V
  G --> K[Restore the keyring caps and the keys]
  K --> V
  C --> V
  H --> V
```

## Diagnosis

Confirm the failure from the monitor's log, on its host:

```bash
cephadm logs --name mon.ceph-mon-01
```

Illustrative output (log lines shaped after the troubleshooting guide):

```text
Corruption: error in middle of record
Corruption: 1 missing files; e.g.: /var/lib/ceph/mon/mon.foo/store.db/1234567.ldb
```

Check which monitors are healthy and what each one knows. See [mon quorum loss](mon-quorum-loss.md) for the commands.
Record the monitor IDs and their store paths.

## Remediation

### R1 — Restore from an Umbrella monitor backup (Umbrella only)

Monitor backups are a feature of Umbrella 21.2.x. The 21.2.2 documentation and options define them. They are not
documented for Squid 19.2.x or Tentacle 20.2.x in this source tree. The release notes describe them as "new optional
RocksDB backup/restore mechanism".

Options (from the monitor option table in 21.2.2):

- `mon_backup_path`: default `/var/backups/ceph/mon/$cluster-$id`.
- `mon_backup_interval`: default `0` (disabled); the value is in seconds.
- `mon_backup_cleanup_interval`: default `0` (disabled).
- `mon_backup_keep_last`: default `6`; `mon_backup_keep_hourly`: default `5`; `mon_backup_keep_daily`: default `7`.
- `mon_backup_min_avail`: default `10` (percent of the filesystem that must be free to take a backup).

List the available backup versions on the monitor (run inside the monitor container with `cephadm shell --name mon.<id>`,
or with `ceph-common` installed):

```bash
MON_ID=ceph-mon-01
ceph-mon -i $MON_ID --list-backups /path/to/backups
```

Illustrative output:

```text
ID:     Time:                           Size:
1       Sun May 18 03:00:01 2026         4 MiB
2       Sun May 18 04:00:02 2026         12 KiB
```

Use the `ID` column as the backup version. A plain directory listing of the backup path is not usable for restore.

Restore, with the monitor stopped:

```bash
MON_ID=ceph-mon-01
BACKUP_VERSION=2
CEPH_FSID=REPLACE_WITH_CLUSTER_FSID     # from cephadm ls on this host
cephadm unit --fsid $CEPH_FSID --name mon.$MON_ID stop
ceph-mon -i $MON_ID --restore-backup /path/to/backups --backup-version $BACKUP_VERSION --yes-i-really-mean-it
```

If `--backup-version` is omitted, the latest is restored. The restore overwrites the monitor store. Run it as root from a
service shell, then `chown -R ceph:ceph <mon_data>` before the daemon starts, because the restored files are owned by root.

Backups are per monitor. Restore each monitor from **its own** backup, not from another monitor's. Start a majority; the
recovered monmap lists the original monitors, so the majority is needed to elect.

> **UNVERIFIED** — the `ceph tell mon.* backup` command that the release notes mention, and the exact behaviour of the
> `ceph-mon` backup flags on a live monitor. The flags `--list-backups` and `--restore-backup` are documented in the
> troubleshooting guide, but the `ceph-mon` man page and `ceph_mon.cc` are not in the extracted source tree.

### R2 — Rebuild the store from OSD copies

Use this when no backup exists and enough OSDs are intact. The procedure is in the troubleshooting guide ("Recovery Using OSDs").
Its steps, at a high level:

1. Stop the OSDs on each host, and collect each OSD's view of the cluster map with
   `ceph-objectstore-tool --op update-mon-db --mon-store-path`, with `--no-mon-config`.
2. Rebuild the monitor store from the collected maps with `ceph-monstore-tool <store> rebuild`, passing the admin keyring
   and the monitor IDs in address order.
3. Add the keyring capabilities for `mon.`, `client.admin` and each `mgr` key.
4. Move the rebuilt `store.db` into each monitor's data directory and fix ownership.

`Lab output (19.2.3)`: step 1 on the lab's OSDs, one line per OSD:

```text
osd.0   : 0 osdmaps trimmed, 268 osdmaps added.
osd.1   : 0 osdmaps trimmed, 2 osdmaps added.
```

Known limitations, from the same guide (`doc/rados/troubleshooting/troubleshooting-mon.rst`):

- The MDS keyrings and any keyrings added outside `ceph auth add` are missing. Restore them by hand.
- Pools that were being created are lost. Recreate them. `ceph osd force-create-pg` is only for a PG you have confirmed
  is empty.
- The MDS maps are lost. For CephFS, the recovery steps are in
  [recover a file system after mon store loss](https://docs.ceph.com/en/umbrella/cephfs/recover-fs-after-mon-store-loss/):
  `ceph fs new <fs_name> <metadata_pool> <data_pool> --force --recover`, then `ceph fs set <fs_name> joinable true`.
  The file system ID is not preserved, so check `ceph fs status` afterwards.

Check every daemon can authenticate afterwards.

The OSD tool is destructive if pointed at the wrong path or run on a running OSD. The OSD must be stopped.

### R3 — Reduce the monmap to the surviving monitor

If a majority cannot be started and the monmap lists monitors that will not return, the monmap must be changed so that the
surviving monitor can elect itself. The troubleshooting guide describes the steps:

```bash
SEED_ID=ceph-mon-01
ceph-mon -i $SEED_ID --extract-monmap /tmp/monmap
monmaptool /tmp/monmap --rm ceph-mon-02 --rm ceph-mon-03
ceph-mon -i $SEED_ID --inject-monmap /tmp/monmap
```

`Lab output (19.2.3)`: the same sequence on a one-monitor lab cluster, after the two other monitors were removed from the monmap:

```text
monmaptool: removing ghost
monmaptool: writing epoch 2 to /tmp/monmap (1 monitors)
$ ceph mon stat
e3: 1 mons at {lab1=[v2:127.0.0.1:3340/0,v1:127.0.0.1:6749/0]} removed_ranks: {1} ... leader 0 lab1, quorum 0 lab1
```

> **UNVERIFIED** — `--extract-monmap` and `--inject-monmap` on `ceph-mon` as used above. The lab run above used these flags
> on 19.2.3. The flags are not in the `ceph-mon` man page or the extracted 21.2.2 source tree. Confirm with
> `ceph-mon --help` on a test cluster before use on Umbrella.

Consequence: the removed monitors are no longer in the monmap. Re-add them later as new monitors, which sync from the
recovered seed. Do not start a removed monitor with its old store; the monmap and the old store then disagree.

### R4 — Replace a corrupt monitor when quorum survives

If a majority of monitors is healthy, do not use R1 to R3. Remove the corrupt monitor and add a new one. See
[remove a monitor](../sop/removal/remove-monitor.md) and [scale out](../sop/lifecycle/scale-out.md) for adding the new
one. The new monitor syncs from a healthy peer.

## Validation

```bash
ceph quorum_status
ceph mon stat
ceph -s
ceph auth ls | grep -E "client.admin|mgr\\.|mon\\."   # keys present
cephadm ls | grep -E '"name"'        # on each monitor host, as root; orch needs a working manager
```

Then check that every OSD, MDS and RGW daemon is `up` and authenticates. The cluster is restored when the monitors
report a quorum, the OSDs are `up`, and the auth list is complete. Keep the original store copy until the post-incident
review.

## Escalation

- No backup exists and OSD copies are incomplete.
- Any monitor with a rebuilt store refuses to join quorum.
- Keys that are missing after a rebuild, or an unexpected auth state.
- Any step that would remove a monitor from a cluster that still has a majority.

Escalate to the incident commander and the security owner. Plan the postmortem with the key owners.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-mons/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph-objectstore-tool/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph-monstore-tool/>
