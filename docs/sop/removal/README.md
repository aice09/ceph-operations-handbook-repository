---
title: "Removal and decommissioning"
doc_type: index
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Removal and decommissioning

"Remove" means at least eight different things in Ceph. Pick the right one first: some only move work around, some
delete the last copy of data.

## What each operation really does

| Operation | Typical command | Data on disk | Cluster maps and keys | Reversible? | SOP |
|---|---|---|---|---|---|
| Stop a daemon | `ceph orch daemon stop` | Kept | Kept | Yes, start it | [lifecycle](../lifecycle/README.md) |
| Remove one **daemon** | `ceph orch daemon rm` | MON, OSD and Prometheus data is moved to `/var/lib/ceph/FSID/removed/`; other daemon data is deleted | Key deleted (not for MONs); MON leaves the monmap; an OSD stays in the OSD map | Usually. cephadm **redeploys** it if the service spec still wants it | [mon](remove-mon.md), [mgr](remove-mgr.md), [mds](remove-mds.md), [rgw](remove-rgw.md) |
| Remove a **service** | `ceph orch rm` | As above, for every daemon of the service | Spec deleted. For an OSD service, only the spec goes; its OSDs keep running | Yes, re-apply a saved spec | [service](remove-cephadm-service.md) |
| Remove a **host** | `ceph orch host drain`, then `ceph orch host rm` | OSD devices kept unless you ask for a zap | OSDs purged after they are empty | Yes, add the host back; OSDs start empty | [host](remove-host.md) |
| Remove an **OSD** | `ceph orch osd rm` | Kept on the device, but no longer usable by the cluster | OSD purged (or `destroyed` with `--replace`) | Before the purge only | [OSD](remove-osd.md) |
| **Destroy an OSD device** | `--zap`, `ceph orch device zap`, `ceph-volume lvm zap --destroy` | **Erased** | Unchanged by the zap itself | **No** | [OSD](remove-osd.md) |
| Delete logical data | `ceph osd pool rm`, `ceph fs volume rm` | **Deleted from every OSD** | Pool, file system or zone gone | **No** | [CephFS](remove-cephfs.md), [RBD pool](remove-rbd-pool.md), [RGW zone](remove-rgw-zone.md) |
| **Uninstall** software | package manager, `cephadm rm-repo` | Kept | Unchanged | Yes, reinstall | [host](uninstall-host.md), [package-based](remove-legacy-ceph.md) |
| **Destroy the cluster** | `cephadm rm-cluster --force --zap-osds` on every host | **Erased** | MON databases deleted | **No** | [decommission](decommission-cluster.md) |

`cephadm rm-cluster` acts only on the host where you run it. Without `--zap-osds` it leaves the OSD devices alone, but
it still deletes `/var/lib/ceph/FSID`, including the MON database of that host. Once all MON databases are gone, intact
OSD devices need an expert recovery.

## Which procedure

```mermaid
flowchart TD
  A[What must disappear?] --> B{Client data?}
  B -->|Yes, some| C{Which kind?}
  C -->|CephFS| C1[remove-cephfs]
  C -->|RBD| C2[remove-rbd-pool]
  C -->|S3 or Swift site| C3[remove-rgw-zone]
  B -->|Yes, everything| D[decommission-cluster]
  B -->|No| E{Hardware or software?}
  E -->|A disk| F{Will a new disk take its place?}
  F -->|Yes| F1[osd/replace-disk]
  F -->|No| F2[remove-osd]
  E -->|A whole server| G{Is it online?}
  G -->|Yes| G1[remove-host: drain, then rm]
  G -->|No, and never will be| G2[remove-host: offline removal]
  G1 --> H[uninstall-host]
  E -->|One daemon| I{Managed by cephadm?}
  I -->|Yes, shrink or move| J[Change the placement]
  I -->|No| K[mon, mgr, mds or rgw page]
  E -->|A whole service| L[remove-cephadm-service]
```

## Pre-removal gate

Every SOP here depends on this gate. `HEALTH_OK` is one line of it, never the whole of it. In our lab a cluster
reported `HEALTH_OK` while four placement groups were still `active+undersized+remapped`:

Lab output (19.2.3):

```text
    health: HEALTH_OK
...
    pgs:     163 active+clean
             4   active+undersized+remapped
             2   active+clean+scrubbing
```

1. **Impact.** Name what stops working, for whom, and for how long.
2. **Dependencies.** List pools, file systems, buckets, CephX users, Kubernetes StorageClasses, mirror peers and
   monitoring that point at the thing.
3. **Clients.** They have been moved and are *observed* to be gone, not just told to go.
4. **Availability and redundancy.** All PGs are `active+clean`, and `ok-to-stop` or `safe-to-destroy` passes for the
   exact daemons concerned.
5. **Capacity.** The remaining OSDs of each device class and failure domain can hold the data below `nearfull_ratio`.
6. **Backup.** For data removal, a restore has been tested. A replica, snapshot or mirror in the same blast radius
   does not count.
7. **Nothing else is running**: no upgrade, no other maintenance, no host in maintenance mode.

```bash
ceph health detail
ceph pg stat
ceph osd df tree
ceph osd dump | grep -E '^flags|ratio'
ceph orch upgrade status
ceph orch host ls
```

## Confirmation flags are not safety checks

- `ceph osd purge` and `ceph osd destroy` check `safe-to-destroy` **unless** you pass `--yes-i-really-mean-it` (or
  `--force`). The flag switches the check off. Run them without the flag first; see [remove-osd](remove-osd.md#why-the-flag-is-dangerous).
- If the OSD is already safe to destroy, neither command asks anything. They act at once.
- `ceph osd pool rm` needs `mon_allow_pool_delete`, the name twice and `--yes-i-really-really-mean-it`. It does not
  check whether anyone still uses an RBD or RGW pool.

## Related

- [Accidental OSD removal](../../runbooks/accidental-osd-removal.md) and
  [accidental pool deletion](../../runbooks/accidental-pool-deletion.md)
- [Lifecycle: stop and start without removing](../lifecycle/README.md)
