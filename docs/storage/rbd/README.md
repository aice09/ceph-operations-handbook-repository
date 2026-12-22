---
title: "RBD block storage"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RBD block storage

RADOS Block Device (RBD) images are block devices striped over RADOS objects. Pages in this directory:

| Page | Covers |
|---|---|
| [Images](images.md) | Create, features, resize, map, default features |
| [Snapshots and clones](snapshots-and-clones.md) | Snapshots, protect, clone, flatten, rollback |
| [Mirroring](mirroring.md) | Journal-based and snapshot-based mirroring, promote and demote |
| [Trash, export and import](trash-export-import.md) | Deferred delete, `export`, `import`, `export-diff` |
| [Image encryption](encryption.md) | LUKS format and passphrase handling for librbd and rbd-nbd; krbd is not supported |

Related pages: [pools and CRUSH](../pools-and-crush.md) (RBD needs an `rbd` application tag),
[erasure coding](../erasure-coding.md) (RBD data on an EC pool), [RBD cheatsheet](../../cheatsheets/rbd.md),
and [RBD on Kubernetes](../../kubernetes/ceph-csi/install-rbd.md).

Upstream: <https://docs.ceph.com/en/umbrella/rbd/>
