---
title: "Storage services"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Storage services

RADOS stores objects in pools. RBD, CephFS and RGW are three interfaces on top of it. A fault in RADOS affects all three; a fault in one interface does not affect the others.

| Need | Use | Pages |
|---|---|---|
| A disk for a VM, database or host | RBD | [Images](rbd/images.md), [snapshots and clones](rbd/snapshots-clones.md), [mirroring](rbd/mirroring.md), [trash, export, import](rbd/trash-export-import.md), [encryption](rbd/encryption.md) |
| A POSIX file system for many hosts | CephFS | [File systems and MDS](cephfs/filesystems.md), [clients](cephfs/clients.md), [subvolumes and quotas](cephfs/subvolumes-quotas.md), [snapshots](cephfs/snapshots.md), [recovery](cephfs/recovery.md) |
| Objects over HTTP (S3) | RGW | [Users and buckets](rgw/users-buckets.md), [policy, versioning, lifecycle](rgw/policies-versioning-lifecycle.md), [object lock](rgw/object-lock.md), [multisite](rgw/multisite.md), [S3 testing](rgw/s3-testing.md) |
| The layer below | RADOS | [Pools](rados/pools.md), [placement groups](rados/placement-groups.md), [CRUSH](rados/crush.md), [erasure coding](rados/erasure-coding.md) |

## Decide the pool layout first

| Workload | Redundancy | Device class | Note |
|---|---|---|---|
| RBD for VMs and databases | Replicated, size 3, min_size 2 | SSD or NVMe | Lowest latency |
| RBD for archive or backup | EC data pool plus a replicated pool for metadata | HDD or SSD | [EC with RBD](rados/erasure-coding.md#use-with-rbd-cephfs-and-rgw) |
| CephFS metadata | Replicated, size 3 | SSD or NVMe | Losing it loses the file system |
| CephFS data | Replicated first data pool; EC as an additional pool | Any | [Layouts](cephfs/filesystems.md#add-a-data-pool) |
| RGW index | Replicated, size 3 | SSD or NVMe | omap, so not on classic EC pools |
| RGW data | EC, k=4 m=2 or wider | HDD or SSD | |

## What was tested

Output labelled `Lab output (19.2.3)` comes from a three-OSD, one-host Squid lab. The lab has no RBD or NBD kernel module, no second cluster and no orchestrator. Pages mark what this leaves unverified.

## Related pages

- Removal: [RBD pool](../sop/removal/remove-rbd-pool.md), [CephFS](../sop/removal/remove-cephfs.md), [RGW zone](../sop/removal/remove-rgw-zone.md)
- Access: [CephX users](../security/cephx-users.md), [RGW credentials](../security/rgw-credentials.md)
- Automation: [APIs](../api/README.md)
