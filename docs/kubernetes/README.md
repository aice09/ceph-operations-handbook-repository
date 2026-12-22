---
title: "Kubernetes storage with Ceph"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi, ceph-csi-operator, Rook"
verified: "2026-12-22"
---

# Kubernetes storage with Ceph

Ceph gives Kubernetes three kinds of storage. They use different software, and only the first two are CSI.

| Need | Ceph service | Kubernetes object | Provided by |
|---|---|---|---|
| A disk for one pod or one database | RBD | PersistentVolumeClaim, `ReadWriteOnce` or `ReadWriteOncePod` | [ceph-csi RBD driver](ceph-csi/rbd.md) |
| A file system shared by many pods | CephFS | PersistentVolumeClaim, `ReadWriteMany` | [ceph-csi CephFS driver](ceph-csi/cephfs.md) |
| Objects over HTTP (S3) | RGW | Secret + ConfigMap, or a bucket claim | [RGW users, Rook OBC or COSI](object-storage-s3-cosi.md), not CSI |

## Where to start

| Your situation | Read |
|---|---|
| New to ceph-csi | [Section index and reading order](ceph-csi/README.md) |
| Existing Ceph cluster, Kubernetes elsewhere | [External cluster](ceph-csi/external-cluster.md), then [Helm install](ceph-csi/install-helm.md) |
| Ceph should run inside Kubernetes | [Rook compared with upstream](ceph-csi/rook-vs-upstream.md) |
| A pod or PVC is stuck now | [Troubleshooting](ceph-csi/troubleshooting.md) |
| An application needs a bucket | [Object storage](object-storage-s3-cosi.md) |

## How this section was checked

There was no Kubernetes cluster. Read every page with this table in mind.

| Item | Check | Not checked |
|---|---|---|
| Manifests in [`examples/kubernetes`](../../examples/kubernetes/) | Validated with kubeconform 0.7.0 in strict mode against the Kubernetes 1.34.0 and 1.36.0 schemas, and against the CRDs of external-snapshotter 8.7.1, ceph-csi-operator 1.1.2, COSI 0.2.2 and Rook 1.21.5 | **Never applied to a cluster**; images were not started |
| Helm values | `helm lint` and `helm template` with the ceph-csi 3.18.2 charts; the output passes the same schema check | Installation, upgrade |
| CephX capabilities, pool and subvolume group preparation | Run on a disposable Ceph 19.2.3 cluster | Other releases |
| Create, expand, snapshot, restore, clone, delete | The ceph-csi v3.18.2 controller was compiled and driven over gRPC against that Ceph cluster, with the least-privilege users from these pages | Sidecars, kubelet, attach |
| Mapping and mounting on a node (krbd, kernel CephFS) | Taken from the ceph-csi source and documentation | **Not run** |

Blocks labelled "Lab output (19.2.3)" come from that work. `kubectl` output is labelled illustrative.

## Official references

- [ceph-csi v3.18.2](https://github.com/ceph/ceph-csi/tree/v3.18.2)
- [Ceph CSI documentation](https://docs.ceph.com/en/latest/csi/)
- [Rook v1.21.5 documentation](https://github.com/rook/rook/tree/v1.21.5/Documentation)
