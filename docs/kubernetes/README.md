---
title: "Kubernetes storage and object buckets"
doc_type: index
classification: SAFE
applies_to: "ceph-csi v3.18.2; Rook v1.21.5; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "Kubernetes"
verified: "2026-12-23"
---

# Kubernetes storage and object buckets

This section covers how Kubernetes workloads get Ceph storage and buckets: the upstream ceph-csi drivers, the
Rook-managed equivalents, and the COSI object-bucket interface. Every version named here was checked against the
source tags listed in each page's front matter. Nothing was run against a live cluster.

```mermaid
flowchart TD
  A[Who manages the Ceph cluster?] --> B{Rook?}
  B -- yes --> C[Use the CSI drivers Rook deploys through ceph-csi-operator]
  B -- no --> D[Use upstream ceph-csi with the Helm charts]
  C --> E[Block: RBD StorageClass]
  C --> F[Files: CephFS StorageClass]
  C --> G[Buckets: COSI]
  D --> E
  D --> F
```

## Pages

### ceph-csi (upstream drivers)

- [Architecture](ceph-csi/architecture.md): controller and node plugins, sidecars, the config and secret objects.
- [Compatibility](ceph-csi/compatibility.md): Kubernetes, Ceph and kernel requirements for v3.18.2.
- [Rook or upstream](ceph-csi/rook-vs-upstream.md): which driver to run and why you must not run both.
- [Ceph-side preparation](ceph-csi/ceph-preparation.md): pools, the subvolume group, CephX users with the caps from
  the ceph-csi documentation.
- [Install RBD](ceph-csi/install-rbd.md) and [Install CephFS](ceph-csi/install-cephfs.md): Helm installs.
- [StorageClasses](ceph-csi/storageclasses.md): every parameter the drivers read.
- [Snapshots and clones](ceph-csi/snapshots-and-clones.md) and [Volume expansion](ceph-csi/volume-expansion.md).
- [Encryption](ceph-csi/encryption.md): LUKS2 for RBD, fscrypt for CephFS, and KMS choices.
- [Security](ceph-csi/security.md): secrets, RBAC, pod security and CephX key migration.
- [Workloads](ceph-csi/workloads.md): StatefulSets, RWX CephFS and block mode.
- [Upgrades](ceph-csi/upgrades.md): chart order, CRDs and the snapshot controller.
- [Troubleshooting](ceph-csi/troubleshooting.md): stuck PVCs, stale mounts and `rbd map` errors.
- [Removal](ceph-csi/removal.md): reclaim policies and deletion of data.

### COSI (object buckets)

- [Ceph COSI driver](cosi/ceph-cosi-driver.md): the Rook-hosted driver and the COSI controller.
- [Bucket claims](cosi/bucket-claims.md): BucketClass, BucketClaim and BucketAccess.
- [Object storage for Kubernetes](object-storage-s3-cosi.md): S3 users and keys, Rook ObjectBucketClaims and COSI compared.

## Examples

Manifests and Helm values referenced by these pages live in [examples/kubernetes](../../examples/kubernetes/README.md).

## Official references

- ceph-csi: <https://github.com/ceph/ceph-csi/tree/v3.18.2>
- Rook: <https://github.com/rook/rook/tree/v1.21.5/Documentation>
- Container Object Storage Interface: <https://github.com/kubernetes-sigs/container-object-storage-interface/tree/v0.2.2>
- external-snapshotter: <https://github.com/kubernetes-csi/external-snapshotter/tree/v8.7.1>
