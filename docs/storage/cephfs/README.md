---
title: "CephFS file storage"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# CephFS file storage

CephFS is a POSIX-style file system on RADOS. Metadata runs on MDS daemons; data sits in one or more RADOS pools.

| Page | Covers |
|---|---|
| [Create a file system](create-filesystem.md) | Pools, `ceph fs volume create`, `ceph fs new`, EC data pools |
| [Mount clients](mount-clients.md) | Kernel `mount.ceph` device string (new and old syntax), `ceph-fuse`, fstab |
| [Subvolumes](subvolumes.md) | Volumes, subvolume groups, subvolumes, clones, pinning |
| [Snapshots](snapshots.md) | `.snap` directories, `snap-schedule`, cephfs-mirror |
| [Quotas and layouts](quotas-and-layouts.md) | Quota xattrs, file and directory layouts |
| [Checks, scrub and recovery](checks-and-recovery.md) | Forward scrub, damage list, lost data PGs, standby checks |

Related: [pools and CRUSH](../pools-and-crush.md), [erasure coding](../erasure-coding.md) (EC data pools for CephFS),
[CephFS cheatsheet](../../cheatsheets/cephfs.md), [MDS runbook](../../runbooks/cephfs-mds-issues.md),
[CephFS on Kubernetes](../../kubernetes/ceph-csi/install-cephfs.md).

Upstream: <https://docs.ceph.com/en/umbrella/cephfs/>
