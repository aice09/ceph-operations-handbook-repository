---
title: "S3 API compatibility in RGW"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# S3 API compatibility in RGW

> **SAFE** — reference only. Read the support status before you rely on an S3 feature in an application.

RGW implements a large part of the Amazon S3 API. The feature table in the upstream documentation gives the status of
each feature. This page summarises that table for the 21.2.2 documentation and lists the request headers RGW does not
support.

## Feature status (21.2.2 documentation)

| Area | Status | Remarks from the table |
|---|---|---|
| Create bucket | Supported | Different set of canned ACLs |
| Bucket lifecycle | Supported | See [lifecycle](../storage/rgw/lifecycle-and-versioning.md) |
| Bucket replication | **Partial** | Permitted only across zones |
| Policy (buckets, objects) | Supported | ACLs and bucket policies |
| Bucket website | Supported | |
| Bucket ACLs (get, put) | Supported | Different set of canned ACLs |
| Bucket location | Supported | |
| Bucket notification | Supported | See [notification compatibility](https://docs.ceph.com/en/umbrella/radosgw/s3-notification-compatibility/) |
| Bucket object versions | Supported | See [versioning](../storage/rgw/lifecycle-and-versioning.md) |
| Get bucket info (HEAD) | Supported | |
| Bucket request payment | Supported | |
| Put, delete, get object | Supported | |
| Object ACLs (get, put) | Supported | |
| Get object info (HEAD) | Supported | |
| POST object | Supported | |
| Copy object | Supported | |
| Multipart uploads | Supported | |
| Object tagging, bucket tagging | Supported | Policy verbs for tags are in the upstream tag-policy section |
| Storage class | Supported | See the upstream storage-classes section |
| Bucket logging | Supported | |
| Object ownership | Supported | |
| Bucket PublicAccessBlock | Supported | |
| Account PublicAccessBlock | Supported | See the S3 control page |

Read the full table in the upstream file `radosgw/s3.rst` before you certify an application; the table above reproduces
the rows that matter most for compatibility, not its remarks for every row.

## Request headers not supported

| Name | Type |
|---|---|
| `x-amz-id-2` | Response |

Clients that require this response header will see it missing. Most SDKs treat it as optional.

## Authentication

RGW accepts AWS Signature Version 4 signed requests and presigned URLs. Presigned URLs need the fixed RGW release:
CVE-2026-54330 allowed unsigned `x-amz-*` headers on a presigned PUT, and the fix rejects those requests. Check the
[release support matrix](../releases/release-support-matrix.md#security-floor) for the fixed versions, and the
[multisite page](../storage/rgw/multisite.md) for the `rgw_sigv4_insecure` window.

## Clients

Client configuration for the AWS CLI, s3cmd and boto3 is in [S3 clients](../storage/rgw/s3-clients.md).

## Official references

- <https://docs.ceph.com/en/umbrella/radosgw/s3/>
- <https://docs.ceph.com/en/umbrella/radosgw/s3/bucketops/>
- <https://docs.ceph.com/en/umbrella/radosgw/s3/objectops/>
- <https://docs.ceph.com/en/umbrella/security/CVE-2026-54330/>
