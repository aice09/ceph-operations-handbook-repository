---
title: "Storage: pools, erasure coding, RBD, CephFS and RGW"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Storage

Pages on how data is placed and exposed: RADOS pools, CRUSH rules, erasure coding and the three client interfaces.

| Page | Covers |
|---|---|
| [Pools and CRUSH](pools-and-crush.md) | Pool creation, device classes, CRUSH rules, quotas |
| [Erasure coding](erasure-coding.md) | Profiles, EC pools for RBD and CephFS, FastEC (one-way flag) |
| [PG autoscaler and balancer](pg-autoscaler-and-balancer.md) | `pg_autoscale_mode`, `mon_target_pg_per_osd` change in Umbrella, balancer modes |
| [RBD](rbd/README.md) | Block images, snapshots, clones, mirroring, trash, export and import |
| [CephFS](cephfs/README.md) | File systems, kernel and FUSE mounts, subvolumes, snapshots, quotas |
| [RGW](rgw/README.md) | Object gateway deployment, users, multisite, lifecycle, S3 clients |

Related: [API references](../api/README.md), [upgrade pre-checks](../sop/upgrades/pre-upgrade-checks.md),
[pool removal](../sop/removal/remove-pool.md).
