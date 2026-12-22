---
title: "ceph-csi compatibility"
doc_type: reference
classification: SAFE
applies_to: "ceph-csi v3.18.2; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi compatibility

This page lists what v3.18.2 is tested against and what each feature needs. The compatibility tables are copied from
the v3.18.2 `README.md`. The kernel and Ceph client floors come from the handbook's
[release support matrix](../../releases/release-support-matrix.md#kernel-clients).

## Supported window

ceph-csi supports the latest minor release and the one before it: "N.(x-1)". For this page that means v3.17.x and
v3.18.x. Upgrade paths are in [upgrades.md](upgrades.md). The upgrade guide recommends reaching v3.18 only from v3.17.

## Kubernetes

| ceph-csi | Kubernetes versions tested |
|---|---|
| v3.18.2 | v1.34, v1.35, v1.36 |
| v3.18.1 | v1.34, v1.35, v1.36 |
| v3.18.0 | v1.34, v1.35, v1.36 |
| v3.17.1 | v1.34, v1.35, v1.36 |
| v3.17.0 | v1.33, v1.34, v1.35 |

Feature-level Kubernetes floors for v3.18.2 (from the README support matrix):

| Feature | Status (RBD) | Kubernetes minimum |
|---|---|---|
| Dynamic RWO block or file volumes | GA | 1.14 |
| Dynamic RWX block volumes | GA | 1.14 |
| RWOP volumes | Alpha | 1.22 |
| Snapshot create, delete and restore | GA | 1.17 |
| Clone from another volume | GA | 1.16 |
| Expand volume | Beta | 1.15 |
| Volume metrics | GA | 1.15 |
| RBD-NBD QoS by VolumeAttributesClass | Alpha, from ceph-csi 3.17.0 | 1.34 |

CephFS volume group snapshot is Alpha (ceph-csi 3.11.0 and later, Ceph Squid 19.0.0 or later, Kubernetes 1.31 or later).

The RBD deploy doc still says "Requires Kubernetes 1.14+", and the snapshot and expansion docs still mention the
`VolumeSnapshotDataSource` and `ExpandCSIVolumes` feature gates and `v1alpha1` examples. Those lines are historical.
Treat the tested versions table as the support statement, and use the GA APIs on Kubernetes 1.34 and later.

## Snapshot controller

ceph-csi needs the snapshot CRDs and the snapshot controller from external-snapshotter. The external-snapshotter v8.7.1
README lists Kubernetes 1.20 as the minimum (head of the branch). Match the sidecar, controller and CRD versions; see
[upgrades.md](snapshots-and-clones.md#snapshot-controller-and-crds).

## Ceph

| Need | Minimum | Source |
|---|---|---|
| RBD and CephFS basic provisioning | Pacific (16.2.0) | ceph-csi README feature table |
| CephFS volume group snapshot | Squid (19.0.0) | README |
| The series this handbook supports | Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x | [release support matrix](../../releases/release-support-matrix.md) |

Pacific is the per-feature floor in the upstream table, not a supported target. Run a series that is still maintained
(the [release support matrix](../../releases/release-support-matrix.md) lists them). Squid's target EOL has passed.

## Container image and host CPU

The v3.18.2 image is built from `build.env` with `BASE_IMAGE=quay.io/rockylinux/rockylinux:10` and
`CEPH_VERSION=tentacle` (Ceph client packages from the Tentacle repository). The README says the base moved to Rocky
Linux 10 at v3.17 and that `-rocky9` tags exist for older x86-64-v2 CPUs.

- UNVERIFIED: the exact Ceph client patch level inside the v3.18.2 image. The sources pin the repository, not the
  package version. Check it with `rbd --version` inside a plugin container on a test node before relying on `aes256k`.

## Kernel clients and `aes256k`

Kernel-mapped RBD (krbd) and the CephFS kernel mounter both run in the host kernel. The CephX key that the driver uses
is only as capable as the host kernel and the client library.

| Requirement | Value | Source |
|---|---|---|
| Kernel that accepts `aes256k` keys | Linux 7.0, or a distribution backport (RHEL/Rocky/Alma 9.8 `5.14.0-687.4.1.el9_8`; 10.2 `6.12.0-211.5.1.el10_2`; CentOS Stream 9 `5.14.0-691.el9`; CentOS Stream 10 `6.12.0-216.el10`) | [release support matrix](../../releases/release-support-matrix.md#kernel-clients) |
| `mount.ceph` and `rbd device map` client package | `ceph-common` 19.2.6 or later, or 20.2.4 or later | same |
| CSI `keyType` in Rook | `aes` until all nodes run kernel 7.0 or later | Rook `cephx-key-rotation.md` |

The rule for CSI keys is: keep `aes` until every node that maps or mounts volumes supports `aes256k`, then rotate.
[security.md](security.md#7-cephx-key-migration-aes-to-aes256k) has the steps.

## Mounter and client features

| Feature | Requirement | Source |
|---|---|---|
| RBD `rbd-nbd` mounter | `rbd-nbd` and `nbd` modules on the node | `mounter` in the RBD StorageClass table |
| CephFS kernel mounter below 4.17 | Forces FUSE; not supported when the kernel lacks quota support | CephFS deploy doc |
| CephFS fscrypt encryption | fscrypt in the Linux kernel and Ceph | CephFS deploy doc |
| RBD read affinity (`read_from_replica=localize`) | Chart comment: recommended on kernel 5.8 or newer | `charts/ceph-csi-rbd/values.yaml` |

## Deprecated items

- `--setmetadata` on the driver is deprecated ("will be removed in a future release"). It is still `true` in the chart
  defaults. Deprecated since the flag table in `docs/rbd/deploy.md` (no release is named there; UNVERIFIED which release).

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/README.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/kubernetes-csi/external-snapshotter/tree/v8.7.1>
