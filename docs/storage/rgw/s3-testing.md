---
title: "S3 compatibility testing"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# S3 compatibility testing

RGW implements a large part of the S3 API, not all of it. Test the operations that your applications use after an installation, an upgrade, a proxy change or a client library change.

## Quick check with s3cmd

`~/.s3cfg`, mode 0600. For path-style requests, `host_bucket` has no `%(bucket)s`:

```text
[default]
access_key = REPLACE_WITH_ACCESS_KEY
secret_key = REPLACE_WITH_SECRET_KEY
host_base = s3.example.com
host_bucket = s3.example.com
use_https = True
```

```bash
s3cmd mb s3://check-01
s3cmd put /etc/hostname s3://check-01/
s3cmd ls s3://check-01
s3cmd info s3://check-01
s3cmd del s3://check-01/hostname
s3cmd rb s3://check-01
```

```text
Lab output (19.2.3, s3cmd 2.4.0)
Bucket 's3://s3cmd-demo/' created
upload: 'h.txt' -> 's3://s3cmd-demo/h.txt' (6 bytes in 0.1 seconds, 110.96 B/s) [1 of 1]
2026-12-22 18:18            6  s3://s3cmd-demo/h.txt
delete: 's3://s3cmd-demo/h.txt'
Bucket 's3://s3cmd-demo/' removed
```

## Smoke test

[`examples/api/s3_smoke_test.py`](../../../examples/api/s3_smoke_test.py) uses boto3 and checks nine features: basic operations, multipart, presigned URL, tagging, conditional PUT, versioning, lifecycle, bucket policy and object lock.

It creates two buckets with random names and removes them at the end. Use a test user, not a production one.

```bash
python3 -m venv ~/s3test && ~/s3test/bin/pip install boto3
export S3_ENDPOINT=https://s3.example.com
export AWS_PROFILE=s3test
~/s3test/bin/python examples/api/s3_smoke_test.py
```

It exits with 1 if a check fails. All nine checks passed on 19.2.3.

## Full test suite

The Ceph project maintains [ceph/s3-tests](https://github.com/ceph/s3-tests). Use the branch of your release. It needs several test users and creates and deletes many buckets, so run it only against a **test** cluster.

> **UNVERIFIED** — the suite was not run for this handbook.

## Differences that surprise clients

| Topic | RGW |
|---|---|
| Addressing | Path style always works. Virtual-host style needs `rgw_dns_name` and wildcard DNS and certificate |
| Region | RGW accepts any region in the signature. boto3 needs one, for example `us-east-1`. A `LocationConstraint` must name an existing zonegroup |
| ETag | MD5 for a single PUT, not for multipart. Do not use it as a checksum in general |
| Static website | `405 MethodNotAllowed` until `rgw_enable_static_website` is `true` (default `false`) |
| Server-side encryption | `400 InvalidRequest` without HTTPS or a KMS setup |
| S3 Select | Deprecated and disabled in 21.2.1 |
| Anonymous `GET /` | `200` with an empty bucket list. Good for a health check |
| Bucket names | One namespace for each tenant, not global |

## Errors

| HTTP | Code | Usual cause |
|---|---|---|
| 403 | `InvalidAccessKeyId` | Wrong key, or the user does not exist in this zone yet |
| 403 | `SignatureDoesNotMatch` | Wrong secret, or a proxy changed the `Host` header or the path |
| 403 | `RequestTimeTooSkewed` | Clock differs by more than 15 minutes |
| 403 | `AccessDenied` | Policy, ACL, suspended user or object lock |
| 404 | `NoSuchBucket` | Name, tenant or zone |
| 409 | `BucketAlreadyExists` | Another user owns the name |
| 409 | `BucketNotEmpty` | Old versions or delete markers remain |
| 503 | `SlowDown` | Rate limit, or the gateway is overloaded |

If no request works, go to [RGW unavailable](../../runbooks/rgw-unavailable.md). For the protocol level with curl, see [S3 API](../../api/s3-api.md).

## Official references

- [S3 API feature support](https://docs.ceph.com/en/umbrella/radosgw/s3/)
- [Common request parts](https://docs.ceph.com/en/umbrella/radosgw/s3/commons/)
