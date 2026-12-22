---
title: "Remove a CephFS file system"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Remove a CephFS file system

> **CRITICAL** — permanently deletes a file system, its snapshots and its subvolumes.

## 1. Purpose

Delete a CephFS file system, its MDS daemons and its pools, in an order that leaves a way back until the last step.

## 2. Scope

One whole file system. To delete one share, remove its subvolume instead; see
[subvolumes and quotas](../../storage/cephfs/subvolumes-quotas.md).

## 3. Applicable versions

All. `ceph fs fail` needs `--yes-i-really-mean-it` when the active MDS has the warning `MDS_TRIM` or `MDS_CACHE_OVERSIZED`.

## 4. Deployment method

Any. `ceph fs volume rm` needs the MGR `volumes` module; it also removes the MDS service through the orchestrator.

## 5. Prerequisites

- A restore from backup was tested, or the data owner has signed the deletion.
- Snapshot schedules, mirroring, NFS exports, Samba shares and Kubernetes PVs on this file system are gone.

## 6. Required privileges

`client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wrong file system | Low | Permanent loss | Compare name, FSCID and pool IDs with the change record; wait between fail and delete |
| Clients still mounted | High if only announced | Processes hang in uninterruptible I/O; hosts may need a reboot | Unmount first; check sessions |
| Pool shared with another file system or application | Low | Collateral loss | Check `ceph osd pool ls detail` and applications |
| Deletion load | Medium | Latency while PGs are removed | Do it in a quiet period |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
FS=scratch
ceph fs ls
ceph fs status "$FS"
ceph fs get "$FS" | grep -E 'fs_name|data_pools|metadata_pool'
ceph osd pool ls detail | grep -i cephfs
ceph tell "mds.$FS:0" session ls | grep -E '"(hostname|root|mount_point)"'
ceph fs subvolume ls "$FS"
ceph fs subvolumegroup ls "$FS"
ceph auth ls 2>/dev/null | grep -B4 "fsname=$FS" | grep '^client'
ceph nfs cluster ls
```

`ceph auth ls` prints secret keys. The last `grep` keeps only the names; do not paste the full output anywhere.

## 9. Procedure

### Step 1 — Move clients away

Copy data that is still needed, unmount every client, remove the `/etc/fstab` entries, and wait until the session list is empty:

```bash
FS=scratch
ceph fs set "$FS" refuse_client_session true
ceph tell "mds.$FS:0" session ls
```

### Step 2 — Take it offline and wait

```bash
FS=scratch
ceph fs set "$FS" down true
ceph fs status "$FS"
```

`down true` flushes the journal and stops the ranks cleanly. `ceph fs fail` is faster but skips the flush. Leave the
file system down for an agreed time, for example a week. Anyone who still needs it will report it, and everything up to
here can be undone. (The CephFS manual spells the flag of step 1 `refuse_client_sessions`; the command accepts only
`refuse_client_session`.)

### Step 3 — Delete the file system

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] File system name, FSCID and pool names match the change record.
> - [ ] No client session existed before step 2, and nobody complained during the waiting time.
> - [ ] A restore was tested, or the data owner signed for the loss.
> - [ ] The metadata and data pools are used by this file system only.

```bash
FS=scratch
ceph fs fail "$FS"
ceph fs dump > "fsmap-before-$FS.txt"
ceph fs rm "$FS" --yes-i-really-mean-it
```

This removes only the entry in the FSMap. The pools still hold everything.

### Step 4 — Delete the pools

Pool deletion is blocked by default. Open the gate, delete, close it:

```bash
META=cephfs.scratch.meta
DATA=cephfs.scratch.data
ceph config set mon mon_allow_pool_delete true
ceph osd pool rm "$DATA" "$DATA" --yes-i-really-really-mean-it
ceph osd pool rm "$META" "$META" --yes-i-really-really-mean-it
ceph config rm mon mon_allow_pool_delete
```

If the pool is still refused, see [the pool deletion gates](remove-rbd-pool.md#the-three-gates).

### Alternative to steps 3 and 4 — in one command

`ceph fs volume rm` deletes the file system, both pools and the MDS service at once, with no waiting time. It also needs
`mon_allow_pool_delete`. Use it for test file systems.

```bash
FS=scratch
ceph fs volume rm "$FS" --yes-i-really-mean-it
```

### Step 5 — Clean up

```bash
FS=scratch
ceph orch rm "mds.$FS"
ceph auth rm "client.$FS-user"
ceph osd crush rule ls
ceph osd erasure-code-profile ls
```

Remove CRUSH rules and erasure-code profiles only if no other pool uses them. If the `snap_schedule` module was used
for this file system, disable and enable that module, or fail over the MGR; it keeps references to the deleted pools.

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

`HEALTH_ERR` between `fs fail` and `fs rm` is expected. `ceph fs volume rm` answers
`metadata pool: cephfs.lab.meta data pool: ['cephfs.lab.data'] removed`.

## 11. Validation

```bash
ceph fs ls
ceph osd pool ls
ceph orch ls mds
ceph config show mon.ceph-mon-01 mon_allow_pool_delete
ceph df
```

The pools are gone, the gate is back to `false`, and free space grows over the next minutes to hours.

## 12. Rollback

| After | Way back |
|---|---|
| Step 1 | `ceph fs set FS refuse_client_session false` |
| Step 2 | `ceph fs set FS down false` |
| Step 3 | The pools are intact. Recreating the file system on them is expert recovery: see [CephFS recovery](../../storage/cephfs/recovery.md). Do **not** run `ceph fs new` without the recovery options |
| Step 4 | None. Restore from backup |

## 13. Escalation

If the wrong file system was failed, set it joinable again (`ceph fs set FS joinable true`). If the wrong one was
removed, stop, do not touch the pools, and go to [CephFS unavailable](../../runbooks/cephfs-unavailable.md). Wrong pool
deleted: [accidental pool deletion](../../runbooks/accidental-pool-deletion.md).

## 14. Post-operation checks

Remove StorageClasses, monitoring rules, backup jobs and client `fstab` entries. Check client hosts for hung mounts.

## 15. Official references

- [CephFS administration](https://docs.ceph.com/en/umbrella/cephfs/administration/)
- [FS volumes and subvolumes](https://docs.ceph.com/en/umbrella/cephfs/fs-volumes/)
- [Pools](https://docs.ceph.com/en/umbrella/rados/operations/pools/)
