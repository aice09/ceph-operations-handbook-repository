---
title: "Danger commands: destructive Ceph commands, their impact and safer alternatives"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Danger commands: destructive Ceph commands, their impact and safer alternatives

> **CRITICAL** — every command on this page can delete data, remove redundancy, take a filesystem or pool offline, or lock
> clients out. Most have no undo. Read the impact column and the alternative before typing anything.

> **STOP — CONFIRM**
>
> Do not run any command on this page until every line is true and a second operator has agreed:
>
> - [ ] The object, OSD, pool, image, bucket or key is identified by ID, and the ID was checked against the current state.
> - [ ] A backup or snapshot exists for the data, or the data is confirmed to be disposable in writing.
> - [ ] `ceph health detail`, `ceph osd ok-to-stop`, and the PG state were checked; `HEALTH_OK` alone does not count.
> - [ ] The safer alternative was tried first and why it is not enough is written in the change record.
> - [ ] Rollback is known: which command reverses it, or that no reversal exists.
> - [ ] The change window, the client owners and the escalation contact are named.

Classes used here: CRITICAL means data loss or total outage is possible. CAUTION means the command is recoverable but
can still hurt clients. Commands that only change placement or policy are in the cheatsheets, not here.

## 1. OSDs

| Command | Impact | Safer alternative | Class |
|---|---|---|---|
| `ceph osd lost <id> --yes-i-really-mean-it` | Marks an OSD permanently lost. PGs whose only copies were on it become incomplete or lost; the cluster stops waiting for it. The command help states "THIS DESTROYS DATA IF NO MORE REPLICAS EXIST". | Check `ceph pg dump_stuck` and `ceph osd ok-to-stop`. Bring the disk or host back. Restore from backup if the OSD is gone. | CRITICAL |
| `ceph osd purge <id> --force` | Manager command. Purges all OSD data from the monitors, including the ID and the CRUSH position (command help). | `ceph osd safe-to-destroy <id>` first. Use `ceph orch osd rm <id> --replace` to keep the ID for the replacement disk. | CRITICAL |
| `ceph osd destroy <id> --force` | Keeps the ID for reuse but removes the cephx keys, config-key data and lockbox keys, "rendering data permanently unreadable" (command help). | `ceph orch osd rm <id> --replace --no-destroy` if the key must survive, or leave the OSD out and recover. | CRITICAL |
| `ceph osd rm <id>` | Monitor command flagged **DEPRECATED** in the 21.2.2 table. Removes the OSD from the map. | `ceph osd purge` after `destroy`, or `ceph orch osd rm`. | CRITICAL |
| `ceph osd purge-actual <id>` | Hidden command: combines destroy, rm and CRUSH rm. | The same as `purge`. Do not use it directly. | CRITICAL |
| `ceph osd force-create-pg <pgid> --yes-i-really-mean-it` | Creates an empty PG in place of one that has lost data. Every object in that PG that was not elsewhere is gone. | Recover the OSDs that hold the PG. Restore the affected objects from backup. | CRITICAL |
| `ceph pg <pgid> mark_unfound_lost revert\|delete` | `delete` forgets unfound objects. `revert` rolls each back to an older version. Both discard the newest writes that exist only on the missing OSD. | Bring the OSDs that may hold the object back online and let recovery run. See [unfound objects](../runbooks/unfound-objects.md). | CRITICAL |

Evidence required before `mark_unfound_lost` or `force-create-pg`: `ceph pg <pgid> query` lists every OSD that might hold
the objects, each one has been probed and is confirmed unrecoverable, and the loss is written down with the object list.
The [unfound objects runbook](../runbooks/unfound-objects.md) and the [OSD removal SOP](../sop/removal/remove-osd.md)
are the reference procedures.

`osd purge-actual` is a hidden monitor command that combines destroy, rm and CRUSH removal. It is not a safer form of
`purge`; do not use it directly.

## 2. Object store tools (run with the OSD stopped)

These tools bypass the cluster. Nothing in Ceph checks them.

| Command | Impact | Safer alternative | Class |
|---|---|---|---|
| `ceph-objectstore-tool --data-path <osd-path> --pgid <pgid> <object> remove` | Removes one object copy from one OSD's store. If it is the only copy, the object is gone. | Export first with `--op export` to a file kept off the OSD. Let recovery repair from replicas. | CRITICAL |
| `ceph-volume lvm zap <device> --destroy` | Wipes the LVM volumes and data on a device. | Remove the OSD through the orchestrator first. Confirm the device holds no OSD with `ceph-volume lvm list`. | CRITICAL |

## 3. Pools and redundancy

| Command | Impact | Safer alternative | Class |
|---|---|---|---|
| `ceph osd pool rm <pool> <pool> --yes-i-really-really-mean-it` | Deletes the pool and all its objects, snapshots and images. The command needs `mon_allow_pool_delete` set to true first, and the pool name twice. | Set `ceph osd pool set <pool> nodelete 1` on pools that must survive. Rename the pool to quarantine it, take a backup, and wait before deleting. | CRITICAL |
| `ceph osd pool force-remove-snap <pool>` | Forces removal of pool snapshots in a snapid range. Data held only by those snapshots is lost. | `ceph osd pool rmsnap <pool> <snap>` for one named snapshot. | CRITICAL |
| `ceph osd pool set <pool> size 1` | Keeps one copy. One disk failure loses the data. | Keep `size 3` (or the EC profile) and `min_size 2`. Make backups instead of reducing redundancy. | CRITICAL |
| `ceph osd pool set <pool> min_size 1` | Lets writes proceed with a single copy. Data written during degradation can be lost if that copy fails. | Restore the degraded OSDs. For `size 3`, keep `min_size 2` unless the risk is accepted in writing. | CRITICAL |
| `ceph osd erasure-code-profile set <name> ... --force` on an in-use profile | Changes a profile that other pools or rules may depend on. Pools created afterwards get the new values. | Create a new profile with a new name. | CAUTION |

Pool deletion is rejected unless `mon_allow_pool_delete` is true. Keep that option false; the option description says it
controls whether monitors allow pools to be removed.

## 4. CephFS

| Command | Impact | Safer alternative | Class |
|---|---|---|---|
| `ceph fs rm <fs> --yes-i-really-mean-it` | Destroys the filesystem's entry in the FSMap. Clients cannot mount it. The upstream help says the metadata and data pools are untouched. | `ceph fs fail <fs>` or `ceph fs set <fs> joinable false` during a pause. Record the pool names before any removal. | CRITICAL |
| `ceph fs reset <fs> --yes-i-really-mean-it` | Disaster recovery only: resets the filesystem to a single-MDS map. Journal state is discarded. Metadata can be lost or inconsistent. | Follow the [CephFS disaster recovery guide](https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/) with a copy of the journal. | CRITICAL |
| `ceph fs fail <fs> --yes-i-really-mean-it` | Brings the filesystem down and all of its ranks (command help). Mounted clients lose access. | Schedule a client unmount window. `ceph fs set <fs> refuse_client_session true` blocks new sessions, but it does not end existing ones. | CRITICAL |
| `ceph fs subvolume rm <vol> <sub>` | Deletes a subvolume and its data. | Snapshot the subvolume and copy it out first. | CRITICAL |

## 5. RBD

| Command | Impact | Safer alternative | Class |
|---|---|---|---|
| `rbd rm <pool>/<image>` | Deletes the image and its data. Snapshots must be removed first. | `rbd trash mv <pool>/<image>`; purge only after the retention period. | CRITICAL |
| `rbd trash purge <pool>` | Deletes every trashed image that is not protected. | Restore the images you need first with `rbd trash restore`. | CRITICAL |
| `rbd snap rm <pool>/<image>@<snap>` | Deletes a snapshot and the data only it held. | Keep the snapshot, or `rbd snap rename` it to mark it. | CRITICAL |
| `rbd snap rollback <pool>/<image>@<snap>` | Replaces the current image contents with the snapshot. Writes after the snapshot are lost. | Clone the snapshot to a new image and test it. | CRITICAL |
| `rbd encryption format <image> <luks1\|luks2> <passphrase-file>` | Formats the image. Data written before the format becomes unreadable (man page). | Format an empty image, or copy the data to a new encrypted image. | CRITICAL |
| `rbd mirror image promote --force <image>` | Forces promotion of a non-primary image. If the old primary still accepts writes, both copies diverge. | Demote the old primary first and wait for sync. See the [mirroring SOP](../storage/rbd/mirroring.md). | CRITICAL |
| `rbd lock rm <image> <lock-id> <locker>` | Breaks a lock held by a client that may still be writing. Corruption is possible. | Stop the client, confirm it is dead with `rbd status`, then remove the lock. | CAUTION |

## 6. RADOS and RGW

| Command | Impact | Safer alternative | Class |
|---|---|---|---|
| `rados -p <pool> rm <object>` | Deletes one RADOS object. | `rados -p <pool> get <object> <file>` as a backup first. | CRITICAL |
| `radosgw-admin bucket rm --bucket=<bucket> --purge-objects` | Deletes the bucket and every object in it. | `radosgw-admin bucket rm --bucket=<bucket>` (fails on a non-empty bucket) after the objects are copied out. | CRITICAL |
| `radosgw-admin user rm --uid=<uid> --purge-data` | Deletes the user and purges the user's data. | `radosgw-admin user suspend --uid=<uid>` and keep the data until the owner confirms. | CRITICAL |
| `radosgw-admin bilog trim` | Removes bucket index log entries. Multisite peers that have not read them must resync. Tentacle requires `--yes-i-really-mean-it` (release notes). | Check `radosgw-admin bucket sync status` on every peer first. | CRITICAL |
| `radosgw-admin realm rm` / `zonegroup delete` / `zone delete` / `period delete` | Removes multisite topology. Replication to and from that zone stops. The 21.2.2 command table spells the zone command `zone delete` (the 19.2.3 help listed `zone rm`). | Disable sync per bucket first. Follow [multisite](../storage/rgw/multisite.md). | CRITICAL |

## 7. Monitors, auth and secrets

| Command | Impact | Safer alternative | Class |
|---|---|---|---|
| `ceph mon rm <name>` | Removes a monitor. Quorum can be lost if too few remain. | `ceph mon ok-to-rm <name>` first; see [remove a monitor](../sop/removal/remove-monitor.md). | CRITICAL |
| `ceph auth rm <entity>` | Deletes the entity's key. Every client using it fails at the next reconnect. | `ceph auth get <entity>` saved to a file, then `ceph auth caps` to narrow access. | CAUTION |
| `ceph auth wipe-rotating-service-keys` | Removes the rotating service keys (command help: "wipe rotating keys"). Daemons that depend on them can fail to authenticate until new keys arrive. **UNVERIFIED** — the exact recovery timing is not stated in the sources. | Use the [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md). | CRITICAL |
| `ceph config-key rm <key>` | Deletes a secret. Removing an OSD LUKS passphrase or the cephadm SSH key stops that OSD or host from working. | `ceph config-key get` to a protected file first. | CRITICAL |
| `ceph config reset <num>` | Restores the whole central configuration from an earlier version. Settings made since are lost. | `ceph config log` to see what changes; set the individual values back. | CRITICAL |
| `ceph cephadm clear-key` | Removes the SSH key cephadm uses for every host. cephadm stops managing them. | `ceph cephadm generate-key` and deploy the new public key first. | CRITICAL |
| `ceph mgr module force disable <module>` | Disables an always-on module. Its function stops and some health checks break. | `ceph mgr module disable` for optional modules only. | CAUTION |

## 8. Orchestrator (cephadm)

| Command | Impact | Safer alternative | Class |
|---|---|---|---|
| `ceph orch rm <service>` | Removes a whole service and its daemons. Placement is lost. | `ceph orch set-unmanaged <service>` to stop management but keep daemons. | CRITICAL |
| `ceph orch device zap <host> <path> --force` | Wipes a device. OSD data on it is gone. | Remove the OSD first with `ceph orch osd rm`. | CRITICAL |
| `ceph orch osd rm <ids> --zap` | Removes the OSDs and zaps their devices. | `ceph orch osd rm <ids>` without `--zap`, then zap by hand after review. `--replace` keeps the ID. | CRITICAL |
| `ceph orch host drain <host> --zap-osd-devices` | Drains the host and zaps its OSD devices. | `ceph orch host drain <host>` alone, then verify the OSDs are gone. | CRITICAL |
| `ceph orch host rm <host> --force` (with `--offline` or `--rm-crush-entry`) | Removes the host from orchestration; with `--rm-crush-entry` it also removes it from CRUSH. Data on the host's OSDs must already be gone. | `ceph orch host ok-to-stop <host>` and drain first. See [remove a host](../sop/removal/remove-host.md). | CRITICAL |

## Commands in the cheatsheets that look dangerous but are CAUTION

Use these with the same care as any change that moves data. They are not in this table because they are recoverable.

- `ceph osd out`, `ceph osd crush reweight`, `ceph osd crush rm`: data moves.
- `ceph osd set noout`, `pause`, `full`: stop recovery or I/O.
- `ceph osd blocklist clear`: admits clients the cluster had fenced.
- `rbd resize --allow-shrink`: can cut a filesystem; check the filesystem first.

See [OSD and PG operations](osd-pg.md), [pools and CRUSH](pools-crush.md), [RBD](rbd.md), [CephFS](cephfs.md),
[RGW](rgw.md), [cephadm and orchestrator](cephadm-orch.md) and [config and auth](config-and-auth.md).

## Related

- [Removal SOPs](../sop/removal/README.md) and [OSD SOPs](../sop/osd/README.md) with their own gates.
- [Runbooks](../runbooks/README.md) for unfound objects, inactive PGs and total site loss.
- Upstream: [OSD operations](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/),
  [CephFS disaster recovery](https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/).
