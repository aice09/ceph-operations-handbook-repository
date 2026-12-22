---
title: "Remove a CephFS file system"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Remove a CephFS file system

> **CRITICAL** — removing a file system takes its MDS ranks down and disables the file system for every client at once.
> The file system's data and metadata pools are not deleted by `ceph fs rm`; they stay until removed separately, and
> removing them deletes the data for good.

## 1. Purpose

Retire a CephFS file system that no client uses any more, and free its MDS daemons.

## 2. Scope

This page removes the file system entry (`ceph fs rm`) and, in a separate step, its pools. It does not:

- remove a single subvolume or snapshot used by a live workload: use the CephFS subvolume commands in
  [subvolumes](../../storage/cephfs/subvolumes.md) and [snapshots](../../storage/cephfs/snapshots.md);
- delete the pools themselves in detail: [remove a pool](remove-pool.md) covers that, including the
  `mon_allow_pool_delete` guard.

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/mon/MonCommands.h` (`fs fail` and `fs rm`, each with an optional
`--yes-i-really-mean-it`; `fs set`, `fs rm_data_pool`), `doc/cephfs/administration.rst` (`ceph fs fail` before deletion).

`ceph fs volume rm` (which also removes pools) appears in `doc/cephfs/fs-volumes.rst` only. It is not checked against
source here.

> **UNVERIFIED** — the `ceph fs volume rm` behaviour in Squid 19.2.x and Tentacle 20.2.x, and whether it needs the pool
> delete guard. Check the release notes and `ceph fs volume rm --help` on the target cluster before using it.

## 4. Deployment method

Any. The MDS daemons are managed by cephadm or by systemd, but the file system commands are the same.

## 5. Prerequisites

- Every client has unmounted the file system and has confirmed it. Clients that keep a mount hold the MDS session open.
- The owners of the workloads that used it have approved the removal in writing.
- A backup of the data exists, or the data was copied and verified elsewhere.
- Subvolumes, snapshots and quotas are inventoried, so that nothing is left behind unknown.
- The data pool and metadata pool names are recorded before the file system is removed. After `fs rm` the names are harder to
  find.

## 6. Required privileges

`client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A client still mounts the file system | High | Hung I/O on that client | Unmount everywhere; check session list before step 2 |
| Wrong file system name | Low | Loss of an unrelated file system | Read `ceph fs ls` and type the name from the output |
| Snapshots or subvolumes not removed | Medium | Data kept, not recoverable through the file system | Inventory them in step 1 |
| Pools deleted with the file system remains data | Low | Data loss | Keep the pools until the data owner signs off |
| The file system is needed for a restore | Low | Slow restore | Keep a backup and its procedure in the change record |

## 8. Pre-operation health checks

```bash
FS_NAME=scratchfs
ceph fs ls
ceph fs dump | grep -E "fs_name|metadata_pool|data_pools"
ceph fs subvolumegroup ls "$FS_NAME"
ceph -s
```

`fs subvolumegroup ls` takes the volume name, which is the file system name for the volumes interface; if it reports an
error, there are no subvolume groups to inventory. No command here proves that no client is mounted. The owner must
confirm that in writing.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The file system name was read from `ceph fs ls` and is the one in the change record.
> - [ ] Every client unmounted the file system, and the owners confirmed it in writing.
> - [ ] The metadata and data pool names are recorded in the change record.
> - [ ] Subvolumes and snapshots were inventoried; the owner accepts their loss or has a copy.
> - [ ] A backup is confirmed and restorable.
> - [ ] `ceph -s` is clean for the cluster and the MDS daemons are healthy.
> - [ ] The rollback is understood: there is no supported rollback once `fs rm` has run (step 12).

### Step 1 — Bring the file system down

```bash
FS_NAME=scratchfs
ceph fs fail "$FS_NAME"
```

`fs fail` sets the joinable flag off and brings all MDS ranks down. The `--yes-i-really-mean-it` flag is optional here; the
monitor asks for it only when an MDS is active and has a `MDS_TRIM` or `MDS_CACHE_OVERSIZED` warning. If it asks, stop
and read the warning first.

### Step 2 — Remove the file system

```bash
FS_NAME=scratchfs
ceph fs rm "$FS_NAME" --yes-i-really-mean-it
```

The monitor description of `fs rm` is "disable the named filesystem" (`src/mon/MonCommands.h`). The data and metadata
pools remain, and so does the data in them.

### Step 3 — Confirm the entry is gone

```bash
ceph fs ls
ceph osd pool ls detail
```

The file system is absent. Its pools are still listed.

### Step 4 — Remove the pools (separate change)

Each pool goes through [remove a pool](remove-pool.md), with its own STOP block, its own approval and the
`mon_allow_pool_delete` guard set and reset for that change only.

### Step 5 — Stop the MDS daemons if they stay idle

cephadm managed MDS daemons of the file system are removed with the service. See
[remove a manager or service](remove-manager-or-service.md). Package-based MDS daemons are stopped with
systemd. The unit name pattern is not confirmed in the checked documentation.

> **UNVERIFIED** — the package-based `ceph-mds@` unit name. Check `systemctl list-units "ceph-*"` on the host.

## 10. Expected output

Lab output (19.2.3). Every gate refuses until its condition is met:

```text
$ ceph fs rm lab --yes-i-really-mean-it
Error EINVAL: all MDS daemons must be inactive/failed before removing filesystem. See `ceph fs fail`.
$ ceph osd pool rm cephfs.lab.data cephfs.lab.data --yes-i-really-really-mean-it
Error EBUSY: pool 'cephfs.lab.data' is in use by CephFS
$ ceph fs fail lab
lab marked not joinable; MDS cannot join the cluster. All MDS ranks marked failed.
$ ceph health detail
HEALTH_ERR 1 filesystem is degraded; 1 filesystem is offline
[WRN] FS_DEGRADED: 1 filesystem is degraded
    fs lab is degraded
[ERR] MDS_ALL_DOWN: 1 filesystem is offline
    fs lab is offline because no MDS is active for it.
$ ceph fs rm lab --yes-i-really-mean-it
$ ceph fs ls
No filesystems enabled
$ ceph osd pool rm cephfs.lab.data cephfs.lab.data --yes-i-really-really-mean-it
pool 'cephfs.lab.data' removed
```

```text
Illustrative output of ceph osd pool ls detail after the removal
pool 4 'scratchfs_data' replicated size 3 min_size 2 crush_rule 0 object_hash rjenkins pg_num 32 ...
pool 5 'scratchfs_metadata' replicated size 3 min_size 2 crush_rule 0 object_hash rjenkins pg_num 16 ...
```

The pools are shown because they still exist. Their removal is step 4.

## 11. Validation

```bash
ceph fs ls
ceph orch ps --daemon_type mds
ceph -s
```

The removed file system is absent from `ceph fs ls`. No MDS daemon is left active for it. `ceph -s` contains no `FS_*`
or `MDS_*` warning for it.

## 12. Rollback

- **Immediately after `fs fail`, before `fs rm`:** `ceph fs set "$FS_NAME" joinable true` allows standby MDS daemons to
  take ranks again. `joinable` is a value of `fs set` in `src/mon/MonCommands.h`.
- **After `fs rm`:** there is no supported rollback. Creating a new file system on the old pools with `fs new`
  is a disaster-recovery procedure, including `--recover` (see `doc/cephfs/createfs.rst`). It does not restore
  snapshots, subvolumes or client state, and must be planned with the data owner.
- **After the pools are removed:** no rollback. Restore from backup.

## 13. Escalation

- A client hangs after `fs fail`: stop the rest of the procedure, do not run `fs rm`, and bring the file system back with
  the step 1 rollback.
- MDS ranks do not stop: see [CephFS MDS issues](../../runbooks/cephfs-mds-issues.md).
- Data owner disagrees with the removal after the fact: restore from backup and stop.

## 14. Post-operation checks

- Remove the client mount entries from `/etc/fstab` and from Kubernetes manifests that referenced the file system.
- Update the inventory and [pool-inventory.sh](../../../scripts/pool-inventory.sh) output.
- Run [cluster-health.sh](../../../scripts/cluster-health.sh).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephfs/administration/#taking-the-cluster-down-rapidly-for-deletion-or-disaster-recovery>
- <https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph/>
