---
title: "Ceph CSI compatibility"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi, ceph-csi-operator, Rook"
verified: "2026-12-22"
---

# Ceph CSI compatibility

Four versions have to agree: Kubernetes, ceph-csi, Ceph and the **node kernel**. The kernel is the one people forget; the controller may work while every mount fails.

## ceph-csi and Kubernetes

Versions tested by the ceph-csi project, from the [v3.18.2 README](https://github.com/ceph/ceph-csi/blob/v3.18.2/README.md):

| ceph-csi | Tested Kubernetes |
|---|---|
| 3.18.x | 1.34, 1.35, 1.36 |
| 3.17.1 | 1.34, 1.35, 1.36 |
| 3.17.0 | 1.33, 1.34, 1.35 |
| 3.16.x | 1.32, 1.33, 1.34 |

Untested does not mean broken, but you would be the one testing it. Upgrade ceph-csi one minor release at a time.

| Component | Version | Kubernetes stated by its project |
|---|---|---|
| ceph-csi-operator | 1.1.2 | 1.32 or later |
| Rook | 1.21.5 (ships ceph-csi 3.18.2, operator 1.1.1) | 1.32 to 1.37 |
| external-snapshotter | 8.7.1 | see its README |

## Images of v3.18.2

| Image | Version |
|---|---|
| `quay.io/cephcsi/cephcsi` | `v3.18.2` |
| `registry.k8s.io/sig-storage/csi-provisioner` | `v6.3.0` |
| `registry.k8s.io/sig-storage/csi-attacher` | `v4.13.0` |
| `registry.k8s.io/sig-storage/csi-resizer` | `v2.2.1` |
| `registry.k8s.io/sig-storage/csi-snapshotter` | `v8.6.0` |
| `registry.k8s.io/sig-storage/csi-node-driver-registrar` | `v2.18.0` |

Since 3.17 the cephcsi image is based on Rocky Linux 10, which needs an **x86-64-v3** CPU (AVX2, about 2013 and later). On older CPUs the container exits at start. Upstream also publishes `v3.18.2-rocky9`, which it tests less. Arm64 is marked experimental.

```bash
# On a worker node: prints the supported x86-64 levels
/lib64/ld-linux-x86-64.so.2 --help | grep -E 'x86-64-v[234]'
```

## Ceph and features

Upstream requires Ceph 16.2 or later for most features. All releases this handbook covers qualify.

| Feature | Status in 3.18 | Extra requirement |
|---|---|---|
| RBD RWO, file and block; RWX block | GA | |
| RBD and CephFS RWOP | Alpha | Kubernetes 1.22 |
| CephFS RWO and RWX | GA | |
| Snapshot, restore, clone (both) | GA | Snapshot CRDs and controller |
| Expansion (both) | Beta | |
| CephFS volume group snapshot | Alpha | Ceph 19, Kubernetes 1.31 |
| Topology-aware RBD provisioning | Alpha | |
| rbd-nbd QoS through VolumeAttributesClass | Alpha | Kubernetes 1.34 |
| NFS driver | Alpha | |
| NVMe-oF driver | Alpha | Ceph 20.2 |

These are ceph-csi's own labels, not the Kubernetes ones: `ReadWriteOncePod` is stable in Kubernetes itself.

## Node kernels

| Need | Minimum kernel | Source |
|---|---|---|
| `layering` | 3.8 | ceph-csi source |
| `exclusive-lock` | 4.9 | ceph-csi source |
| Separate data pool (erasure coding) | 4.11 | ceph-csi source |
| `deep-flatten` | 5.1, or RHEL 8 `4.18` with backport | ceph-csi source |
| `object-map`, `fast-diff` | see the running kernel, below | |
| `journaling` | not in krbd: use rbd-nbd, or snapshot-based mirroring | ceph-csi docs |
| CephFS quota enforcement | 4.17 | ceph-csi docs |
| Read from the nearest replica | 5.8 | ceph-csi docs |
| Messenger v2 (`ms_mode`, port 3300) | 5.11 | [rbd(8)](https://docs.ceph.com/en/umbrella/man/8/rbd/) |
| CephFS `fscrypt` | 6.6 | ceph-csi docs |

Do not guess for a distribution kernel, because vendors backport. Ask the kernel, as ceph-csi does:

```bash
sudo modprobe rbd && cat /sys/bus/rbd/supported_features
sudo modprobe ceph && modinfo ceph | head -3
```

The value is a hexadecimal bit mask: layering 0x1, striping 0x2, exclusive-lock 0x4, object-map 0x8, fast-diff 0x10, deep-flatten 0x20, journaling 0x40, data-pool 0x80. `0x3d` covers the five features used in this handbook's StorageClass.

## CephX key types: aes and aes256k

Recent Ceph releases can create keys of type `aes256k`. The **node kernel** must understand the type, because krbd and the kernel CephFS client receive the key directly.

| Client | Understands `aes256k` |
|---|---|
| Mainline kernel | 7.0 or later |
| RHEL 9.8 | `5.14.0-687.4.1.el9_8` or later |
| RHEL 10.2 | `6.12.0-211.5.1.el10_2` or later |
| CentOS Stream 9 / 10 | `5.14.0-691.el9` / `6.12.0-216.el10` or later |
| `rbd` and `mount.ceph` inside the cephcsi image | ceph-common 19.2.6, 20.2.4 or later |
| ceph-fuse, rbd-nbd | not limited by the kernel |

So create CSI users with an `aes` key unless every node qualifies. ceph-csi's own [capability examples](https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/capabilities.md) use `--key-type=aes`. The option exists from Ceph 19.2.6, 20.2.4 and 21.2.0; older versions reject it (tested on 19.2.3) and only create `aes` keys anyway.

A key type mismatch shows as a map or mount failure, not as a provisioning failure:

```text
adding ceph secret key to kernel failed ... key type not supported
Unknown error 524
```

> **UNVERIFIED** — the exact ceph-common version inside `quay.io/cephcsi/cephcsi:v3.18.2`. Check it with `kubectl -n ceph-csi-rbd exec ds/ceph-csi-rbd-nodeplugin -c csi-rbdplugin -- ceph --version`.

Cluster-side settings, health warnings and migration order are in [CephX key migration](../../sop/upgrades/cephx-key-migration.md).

## Checklist before an install or upgrade

- Kubernetes version is in the tested row.
- Node CPUs are x86-64-v3, or you pinned the `-rocky9` image.
- `supported_features` on **every** node covers the StorageClass `imageFeatures`.
- Kernels are 5.11 or later if the monitor list uses port 3300.
- The CSI users' key type is understood by every node kernel.

## Official references

- [ceph-csi README, support matrix](https://github.com/ceph/ceph-csi/blob/v3.18.2/README.md)
- [ceph-csi krbd feature table in the source](https://github.com/ceph/ceph-csi/blob/v3.18.2/internal/rbd/rbd_util.go)
- [Rook prerequisites](https://github.com/rook/rook/blob/v1.21.5/Documentation/Getting-Started/Prerequisites/prerequisites.md)
- [Mounting CephFS with the kernel driver](https://docs.ceph.com/en/umbrella/cephfs/mount-using-kernel-driver/)
