---
title: "RGW object storage"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RGW object storage

The Ceph Object Gateway (RGW) serves S3 and Swift APIs over RADOS. Pages in this directory:

| Page | Covers |
|---|---|
| [Deploy RGW](deploy-rgw.md) | `ceph orch apply rgw`, placement, ports, specs |
| [Users, buckets and quotas](users-buckets-quotas.md) | `radosgw-admin` users, keys, caps, quotas, buckets |
| [Multisite](multisite.md) | Realms, zonegroups, zones, sync status, the CVE-2026-54330 `rgw_sigv4_insecure` window |
| [Lifecycle and versioning](lifecycle-and-versioning.md) | Expiration, versioning, object lock |
| [Bucket policies and public access block](bucket-policy-and-public-access.md) | `put-bucket-policy`, principals and tenants, public access block |
| [S3 clients](s3-clients.md) | AWS CLI, s3cmd and boto3 configuration |

Related: [S3 API compatibility](../../api/s3-api.md), [RGW Admin Ops API](../../api/rgw-admin-ops-api.md),
[remove RGW](../../sop/removal/remove-rgw.md), [RGW cheatsheet](../../cheatsheets/rgw.md),
[RGW troubleshooting](../../runbooks/rgw-issues.md), and [CephX identity and policies](../../security/rgw-identity-and-policies.md).

Upstream: <https://docs.ceph.com/en/umbrella/radosgw/>
