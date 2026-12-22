---
title: "Ceph CSI"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Ceph CSI

ceph-csi is the driver that turns a PersistentVolumeClaim into an RBD image or a CephFS subvolume and attaches it to pods. These pages describe ceph-csi v3.18.2.

## Reading order

| Step | Page | What it answers |
|---|---|---|
| 1 | [Architecture](architecture.md) | Which component does what, and in which order |
| 2 | [Compatibility](compatibility.md) | Whether your Kubernetes, Ceph and node kernels fit together |
| 3 | [Rook, operator or upstream](rook-vs-upstream.md) | Which deployment method to use |
| 4 | [External cluster configuration](external-cluster.md) | Pool, users, ConfigMap, Secrets |
| 5 | [Helm](install-helm.md) or [manifests](install-manifests.md) | Installing the drivers |
| 6 | [RBD](rbd.md) and [CephFS](cephfs.md) | StorageClasses, claims, daily use |
| 7 | [Snapshots, clones, expansion](snapshots-clones-expansion.md) | Copying and growing volumes |
| 8 | [Workloads](workloads.md) | PostgreSQL, StatefulSet, shared apps, ML, backup and restore |
| 9 | [Security](security.md) | Least privilege, rotation, encryption |
| 10 | [Operations](operations.md) | Upgrades, monitoring, node drain, removal |
| 11 | [Troubleshooting](troubleshooting.md) | From symptom to cause |
| 12 | [Advanced](advanced.md) | Group snapshots, mirroring, topology, tuning |

Read [what was and was not verified](../README.md#how-this-section-was-checked) before you rely on a manifest.

## Names used in every example

| Item | Value |
|---|---|
| Namespaces | `ceph-csi-rbd`, `ceph-csi-cephfs`; applications in `storage-demo` |
| Driver names | `rbd.csi.ceph.com`, `cephfs.csi.ceph.com` |
| `clusterID` | the Ceph fsid, written `REPLACE_WITH_FSID` in manifests |
| RBD pool, CephX user, Secret | `kubernetes`, `client.csi-rbd`, `csi-rbd-secret` |
| CephFS, subvolume group, user, Secret | `cephfs`, `csi`, `client.csi-cephfs`, `csi-cephfs-secret` |
| StorageClasses | `csi-rbd-sc`, `csi-rbd-retain`, `csi-cephfs-sc` |

Commands that start with `ceph`, `rbd` or `rados` run on a Ceph admin host. Commands that start with `kubectl` run where you administer Kubernetes.

## Official references

- [ceph-csi v3.18.2 README](https://github.com/ceph/ceph-csi/blob/v3.18.2/README.md)
- [Ceph CSI documentation](https://docs.ceph.com/en/latest/csi/)
