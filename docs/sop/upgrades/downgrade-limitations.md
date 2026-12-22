---
title: "Downgrade limitations"
doc_type: guide
classification: SAFE
applies_to: "all Ceph releases"
deployment: "any"
verified: "2026-12-22"
---

# Downgrade limitations

**Ceph does not support downgrading.** Plan every upgrade as one-way.

## What is and is not possible

| Downgrade | Possible? | Detail |
|---|---|---|
| To an earlier **major** release | **No** | cephadm refuses. OSDs of the older release cannot boot once `require_osd_release` is raised, and that value cannot be lowered |
| From a stable to a candidate or development build | **No** | cephadm refuses |
| To an earlier **patch** of the same major release | Unsupported, not blocked | May work or fail, depending on what the patches changed. Your risk |
| Managers only, before any monitor was upgraded | Yes, as recovery | [Procedure](upgrade-failure-recovery.md#step-5--return-managers-to-the-old-image) |
| Client packages | Yes | Unless the client now has an `aes256k` key that the old version cannot read |

Lab output (19.2.3), trying to lower the floor:

```text
Error EPERM: require_osd_release cannot be lowered once it has been set
```

Why: monitors and daemons convert their stored data to the new format as they start, and older code cannot read it.
There is no reverse conversion, whether or not the final `require-osd-release` step was done.

These do **not** undo an upgrade: stopping it (`ceph orch upgrade stop`), reinstalling old packages, restoring the saved
CRUSH map or config, or restoring a VM snapshot of one monitor.

## What to do instead

| Situation | Strategy |
|---|---|
| A bug with a configuration workaround | Apply the workaround |
| A bug fixed in a later patch | Upgrade forward |
| A bug fixed upstream but not released | Build a custom image of **your** release with the fix, and upgrade to it |
| Clients break on stricter behaviour | Look for a compatibility option, for example `rgw_sigv4_insecure` (temporary, reopens the CVE) |
| Upgrade stopped half way, daemons healthy | Stay mixed for a short time, fix the cause, continue |
| New release unusable for you, data intact | Build a new cluster on the old release and move the data |
| Data damaged | Restore from backup into a cluster of any release you like |

## Moving data to another cluster

Both clusters must be reachable, with enough capacity for a second copy.

| Data | Method |
|---|---|
| RBD | [Mirroring](../../storage/rbd/mirroring.md) then promote, or [export/import](../../storage/rbd/trash-export-import.md) with `export-diff` for increments |
| CephFS | [Snapshot mirroring](../../storage/cephfs/snapshots.md), or `rsync` from a snapshot between two mounts |
| RGW | [Multisite](../../storage/rgw/multisite.md) sync then fail over, or an S3 copy tool |
| RADOS objects used directly | Application-specific |

Check that mirroring is supported between the two releases before relying on it.

## Before every major upgrade

- Agree in writing that rollback means **restore or rebuild**, and how long that takes.
- Have a tested backup outside the cluster. Replication and snapshots inside it do not count.
- Upgrade a staging cluster first, with real clients.
- Use the staged upgrade: the manager stage is the last point where stepping back is easy.

## Official references

- <https://docs.ceph.com/en/umbrella/cephadm/upgrade/#downgrading>
- <https://docs.ceph.com/en/umbrella/rados/operations/require-osd-release/>
- <https://docs.ceph.com/en/latest/releases/tentacle/>
