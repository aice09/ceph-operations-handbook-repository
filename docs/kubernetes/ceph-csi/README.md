---
title: "ceph-csi index"
doc_type: index
classification: SAFE
applies_to: "ceph-csi v3.18.2; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi index

Upstream ceph-csi v3.18.2 for RBD and CephFS. Start with [architecture](architecture.md) and
[compatibility](compatibility.md) before installing.

| Page | Read it when |
|---|---|
| [architecture.md](architecture.md) | You need to know what runs where and which object holds what. |
| [compatibility.md](compatibility.md) | You are choosing Kubernetes, Ceph or kernel versions. |
| [rook-vs-upstream.md](rook-vs-upstream.md) | The cluster is managed by Rook, or you are deciding. |
| [ceph-preparation.md](ceph-preparation.md) | Before the first install: pools, subvolume group, CephX users. |
| [install-rbd.md](install-rbd.md) | Installing the RBD driver with Helm. |
| [install-cephfs.md](install-cephfs.md) | Installing the CephFS driver with Helm. |
| [install-manifests.md](install-manifests.md) | Installing the drivers from the upstream manifests instead of Helm. |
| [external-cluster.md](external-cluster.md) | Connecting Kubernetes to a Ceph cluster it does not run. |
| [advanced.md](advanced.md) | Group snapshots, csi-addons, topology, QoS, mirroring and other optional features. |
| [operations.md](operations.md) | Daily checks, monitoring, node maintenance, reclaiming space. |
| [storageclasses.md](storageclasses.md) | Writing or auditing StorageClass parameters. |
| [snapshots-and-clones.md](snapshots-and-clones.md) | Snapshots, restores and clones. |
| [volume-expansion.md](volume-expansion.md) | Growing a PVC. |
| [encryption.md](encryption.md) | Encrypted volumes and KMS choices. |
| [security.md](security.md) | Secrets, RBAC, pod security, CephX key migration. |
| [workloads.md](workloads.md) | StatefulSets, RWX shares, block devices. |
| [upgrades.md](upgrades.md) | Moving between ceph-csi releases. |
| [troubleshooting.md](troubleshooting.md) | Something is stuck or failing. |
| [removal.md](removal.md) | Uninstalling the driver or deleting volumes. |
