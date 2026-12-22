---
title: "Removal and decommissioning"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Removal and decommissioning

Every page in this directory deletes something: a daemon, an OSD, a host, a pool, a file system, a bucket, an image, or
the whole cluster. Most of these actions cannot be undone, and some of them remove data that no other copy holds.

> **CRITICAL** — read the STOP — CONFIRM block of the page before you run any command on it. A green `ceph -s` does not
> authorise removal. Removal needs the evidence listed on each page, a second operator, and a written change record.

```mermaid
flowchart TD
  A[What is being removed] --> B{Daemon or hardware}
  B -- OSD --> C[remove-osd]
  B -- whole host --> D[remove-host]
  B -- monitor --> E[remove-monitor]
  B -- mgr or service --> F[remove-manager-or-service]
  A --> G{Data}
  G -- pool --> H[remove-pool]
  G -- CephFS --> I[remove-cephfs]
  G -- RGW zone or bucket --> J[remove-rgw]
  G -- RBD image --> K[remove-rbd-image]
  A --> L{Whole cluster}
  L -- yes --> M[purge-cluster]
  C --> N[Run pre-maintenance-check.sh first]
  D --> N
  E --> N
  N --> O{All evidence listed in the STOP block present?}
  O -- no --> P[Stop and fix the gap]
  O -- yes --> Q[Second operator confirms]
```

| Page | Class | Removes |
|---|---|---|
| [Remove an OSD](remove-osd.md) | CRITICAL | One OSD: data on it is re-replicated first, then the OSD is purged |
| [Remove a host](remove-host.md) | CRITICAL | A host and all of its daemons, drained first |
| [Remove a monitor](remove-monitor.md) | CRITICAL | One mon; quorum must survive |
| [Remove a manager or service](remove-manager-or-service.md) | CAUTION | Daemons of one service and its spec |
| [Remove a pool](remove-pool.md) | CRITICAL | A pool and every object in it |
| [Remove an MDS](remove-mds.md) | CAUTION | One metadata server; file data is not touched |
| [Remove a CephFS file system](remove-cephfs.md) | CRITICAL | A file system; its pools remain until removed |
| [Remove RGW](remove-rgw.md) | CRITICAL | RGW daemons, users, buckets or zones |
| [Remove an RBD image](remove-rbd-image.md) | CRITICAL | An image, or moves it to the trash |
| [Purge a cluster](purge-cluster.md) | CRITICAL | Every daemon of one cluster on every host |
| [Uninstall Ceph from a cephadm host](uninstall-host.md) | CRITICAL | Cluster files on one host left behind by a removed member |
| [Remove package-based (legacy) Ceph](remove-legacy-ceph.md) | CRITICAL | Packages, units and files that cephadm does not manage |

Related: [lifecycle procedures](../lifecycle/README.md) for maintenance that keeps the hardware in place,
[OSD replacement](../osd/replace-failed-disk.md) for a failed disk that should keep its OSD id,
[monitor quorum loss](../../runbooks/mon-quorum-loss.md) for a cluster that cannot form quorum, and the
[pre-maintenance check](../../../scripts/pre-maintenance-check.sh) script, which is read-only and sets no flags.
