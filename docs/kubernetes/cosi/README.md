---
title: "COSI index"
doc_type: index
classification: SAFE
applies_to: "Container Object Storage Interface v0.2.2; Rook v1.21.5; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "Rook"
verified: "2026-12-23"
---

# COSI index

Container Object Storage Interface (COSI) gives Kubernetes workloads buckets from Ceph RGW. In this handbook the
driver is the Ceph COSI driver that Rook starts; the handbook does not cover running it outside Rook.

| Page | Read it when |
|---|---|
| [ceph-cosi-driver.md](ceph-cosi-driver.md) | Enabling the driver, its user and its privileges. |
| [bucket-claims.md](bucket-claims.md) | Creating classes, claims and access secrets. |
| [../object-storage-s3-cosi.md](../object-storage-s3-cosi.md) | Choosing between an RGW user, a Rook claim and COSI for an application. |

Related: [RGW users, buckets and quotas](../../storage/rgw/users-buckets-quotas.md) and
[S3 API](../../api/s3-api.md).
