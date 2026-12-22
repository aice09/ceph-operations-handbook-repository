---
title: "Bucket policy, versioning and lifecycle"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Bucket policy, versioning and lifecycle

These are S3 features. The bucket owner sets them with an S3 client, not with `radosgw-admin`. The examples use the AWS CLI:

```bash
export AWS_PROFILE=app01
export AWS_ENDPOINT_URL=https://s3.example.com
aws s3api list-buckets
```

The lab ran the same operations with boto3.

## Bucket policy

This policy lets the user `reader` list and read only the `public/` prefix:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListPublic",
      "Effect": "Allow",
      "Principal": {"AWS": ["arn:aws:iam:::user/reader"]},
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::reports",
      "Condition": {"StringLike": {"s3:prefix": "public/*"}}
    },
    {
      "Sid": "ReadPublic",
      "Effect": "Allow",
      "Principal": {"AWS": ["arn:aws:iam:::user/reader"]},
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::reports/public/*"
    }
  ]
}
```

```bash
aws s3api put-bucket-policy --bucket reports --policy file://policy.json
aws s3api get-bucket-policy --bucket reports --query Policy --output text | jq .
```

| Request by `reader` (19.2.3) | Before | After |
|---|---|---|
| Get `public/a.txt` | 403 `AccessDenied` | 200 |
| Get `private/b.txt` | 403 | 403 |
| List with prefix `public/` | 403 | 200 |
| List the whole bucket | 403 | 403 |

Write the principal as `arn:aws:iam::TENANT:user/NAME`. Without a tenant, the field is empty: `arn:aws:iam:::user/NAME`. For an account, use its ID there.

`"Principal": "*"` makes the resource **public to anyone** who reaches the gateway. RGW supports a subset of the AWS actions, and rejects others with their position:

```text
Lab output (19.2.3)
400 InvalidArgument: At character offset 89, `s3:Nope` is not a valid action.
```

A wrong `Deny` can lock out the owner. An admin user, or `radosgw-admin policy --bucket=reports` for reading, helps to find it.

## Public access block

```bash
aws s3api put-public-access-block --bucket reports --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
```

Check your release first. In the lab, 19.2.3 had two problems:

| Observed in 19.2.3 | Status |
|---|---|
| With `BlockPublicAcls=true`, the owner's own `PutObject` failed with 403 | Fixed in 19.2.5, 20.2.3 and 21.2.0 |
| A policy that names one user counted as public. `GetBucketPolicyStatus` returned `IsPublic: true`, and `BlockPublicPolicy=true` rejected the policy with 403 | Not known if it is fixed |

> **UNVERIFIED** — the second row was not tested on a later release. Put a policy for a single named user and call `get-bucket-policy-status` before you rely on it.

Umbrella adds the same setting for a whole account through the S3 Control API.

## Versioning

```bash
aws s3api put-bucket-versioning --bucket reports --versioning-configuration Status=Enabled
aws s3api list-object-versions --bucket reports --prefix public/
```

- Objects from before have the version ID `null`.
- A normal delete adds a **delete marker**. The data stays and uses space.
- Versioning can be suspended, but not removed.
- `delete-bucket` fails with `409 BucketNotEmpty` while versions or markers exist, even if `aws s3 ls` shows nothing.

Bring a deleted object back by deleting its marker:

```bash
KEY=public/a.txt
MARKER=$(aws s3api list-object-versions --bucket reports --prefix "$KEY" --query 'DeleteMarkers[?IsLatest].VersionId | [0]' --output text)
aws s3api delete-object --bucket reports --key "$KEY" --version-id "$MARKER"
```

Always combine versioning with a lifecycle rule for old versions. Otherwise the bucket only grows.

## Lifecycle

```json
{
  "Rules": [
    {"ID": "expire-tmp", "Status": "Enabled", "Filter": {"Prefix": "tmp/"}, "Expiration": {"Days": 7}},
    {"ID": "abort-mpu", "Status": "Enabled", "Filter": {"Prefix": ""}, "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 3}},
    {"ID": "old-versions", "Status": "Enabled", "Filter": {"Prefix": ""}, "NoncurrentVersionExpiration": {"NoncurrentDays": 30}}
  ]
}
```

```bash
aws s3api put-bucket-lifecycle-configuration --bucket logs --lifecycle-configuration file://lifecycle.json
aws s3api get-bucket-lifecycle-configuration --bucket logs
```

Expired objects are deleted for good. Test the prefix with a `list-objects-v2` first. This call **replaces** all rules of the bucket.

The gateways process the rules once a day between 00:00 and 06:00 local time (`rgw_lifecycle_work_time`). Check it:

```bash
radosgw-admin lc list
radosgw-admin lc get --bucket=logs
radosgw-admin lc process --bucket=logs
```

`lc list` shows `UNINITIAL`, `PROCESSING` or `COMPLETE` for each bucket. In the lab, a run deleted `tmp/*` and kept `keep/1`. If buckets do not reach `COMPLETE` by the morning, raise `rgw_lc_max_worker` or widen the window.

Do not set `rgw_lc_debug_interval` in production. It treats seconds as days and deletes data early.

To move objects to a cheaper pool, add a storage class to the zonegroup and the zone, then use a `Transitions` rule. An unknown class gives `400 InvalidArgument`. See [Pool placement](https://docs.ceph.com/en/umbrella/radosgw/placement/).

## Official references

- [Bucket policies](https://docs.ceph.com/en/umbrella/radosgw/bucketpolicy/)
- [S3 API support](https://docs.ceph.com/en/umbrella/radosgw/s3/)
- [Bucket operations](https://docs.ceph.com/en/umbrella/radosgw/s3/bucketops/)
- Release notes: [Squid](https://docs.ceph.com/en/latest/releases/squid/), [Tentacle](https://docs.ceph.com/en/latest/releases/tentacle/)
