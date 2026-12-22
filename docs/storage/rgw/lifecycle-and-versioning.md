---
title: "RGW lifecycle, bucket versioning and object lock"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RGW lifecycle, bucket versioning and object lock

> **CAUTION** — a lifecycle expiration rule deletes objects automatically and cannot restore them. Object lock in
> `COMPLIANCE` mode cannot be shortened or removed by anyone, including the bucket owner and administrators, until the
> retention period ends. Test each rule on a scratch bucket first.

## Applicable versions

The S3 feature table in the 21.2.2 documentation lists bucket lifecycle and bucket object versions as supported. Object
lock is set through the bucket-creation header and the object-lock subresources. The `radosgw-admin lc` commands are in
the 21.2.2 man page.

## Lifecycle rules

Lifecycle configuration is an S3 subresource on the bucket. The rules are applied by the gateway's lifecycle thread,
which runs inside the `rgw_lifecycle_work_time` window (default `00:00-06:00`, local time of the gateway).

```json
{
  "Rules": [
    {
      "ID": "expire-tmp-7d",
      "Status": "Enabled",
      "Filter": { "Prefix": "tmp/" },
      "Expiration": { "Days": 7 }
    },
    {
      "ID": "abort-stale-uploads",
      "Status": "Enabled",
      "Filter": { "Prefix": "" },
      "AbortIncompleteMultipartUpload": { "DaysAfterInitiation": 3 }
    }
  ]
}
```

Apply it with the AWS CLI pointed at the gateway (see [S3 clients](s3-clients.md)):

```bash
aws --endpoint-url "$RGW_ENDPOINT" s3api put-bucket-lifecycle-configuration \
    --bucket "$BUCKET" --lifecycle-configuration file://lifecycle.json
aws --endpoint-url "$RGW_ENDPOINT" s3api get-bucket-lifecycle-configuration --bucket "$BUCKET"
```

> **UNVERIFIED** — which individual rule elements (for example `NoncurrentVersionExpiration`, `Transition` and
> `ExpiredObjectDeleteMarker`) are honoured by 21.2.2. The S3 feature table says only "Bucket Lifecycle: Supported", and
> the 21.2.2 S3 pages do not list rule elements. Test every element on a scratch bucket and read the `lc` status below.

### Processing and inspection

```bash
radosgw-admin lc list
radosgw-admin lc get --bucket=$BUCKET
radosgw-admin lc process --bucket=$BUCKET
```

`lc process` runs the lifecycle work for one bucket immediately, outside the scheduled window. Use it to test a rule.
`lc list` shows per-bucket progress; a bucket that has not progressed for longer than one window needs attention
([RGW runbook](../../runbooks/rgw-issues.md)).

Illustrative output:

```text
[
    {
        "bucket": ":app01-logs:9c1b7d4e.4123.1",
        "started": "Tue, 23 Dec 2026 00:00:01 GMT",
        "status": "COMPLETE"
    }
]
```

## Bucket versioning

Versioning keeps every version of an object, so deleting an object adds a delete marker and keeps the older data. Enable
it with the S3 versioning subresource:

```bash
aws --endpoint-url "$RGW_ENDPOINT" s3api put-bucket-versioning \
    --bucket "$BUCKET" --versioning-configuration Status=Enabled
aws --endpoint-url "$RGW_ENDPOINT" s3api get-bucket-versioning --bucket "$BUCKET"
```

The 21.2.2 bucket operations page documents `PUT /?versioning` for enabling and suspending versioning. Versioning grows
usage: old versions count against quotas until a lifecycle rule removes them. Plan a `NoncurrentVersionExpiration`
rule with the versioning change (and confirm the element is honoured, see the UNVERIFIED note above).

Suspending versioning stops new versions. Existing versions stay until removed.

## Object lock

Object lock must be enabled when the bucket is created; the 21.2.2 documentation requires this.

```bash
aws --endpoint-url "$RGW_ENDPOINT" s3api create-bucket --bucket "$LOCKED_BUCKET" \
    --object-lock-enabled-for-bucket
aws --endpoint-url "$RGW_ENDPOINT" s3api put-object-lock-configuration --bucket "$LOCKED_BUCKET" \
    --object-lock-configuration '{"ObjectLockEnabled":"Enabled","Rule":{"DefaultRetention":{"Mode":"GOVERNANCE","Days":30}}}'
```

The 21.2.2 documentation for `PUT BUCKET OBJECT LOCK` lists the modes `GOVERNANCE` and `COMPLIANCE`, and states that the
operation fails with `InvalidBucketState` when object lock was not enabled at creation.

| Mode | Who can change or remove a locked version before retention ends |
|---|---|
| `GOVERNANCE` | Users allowed to bypass governance retention (AWS S3 semantics) |
| `COMPLIANCE` | Nobody (AWS S3 semantics) |

> **UNVERIFIED** — whether RGW in 21.2.2 enforces the bypass and compliance rules exactly as AWS S3 does, and which
> policy action grants the bypass. Test with a scratch locked bucket: attempt to delete a locked version, then with the
> bypass header as a user who has the grant.

> **COMPLIANCE is permanent.** Use it only when the legal or policy requirement is written down and the owner has
> signed off on the retention length. A mistaken retention cannot be shortened by Ceph administrators.

### Retention and legal hold on one object

Upstream defines per-object retention with `PUT` and `GET` on `?retention` and a legal hold on `?legal-hold`, and the
bucket default with `PUT` on `?object-lock` (`Mode` is `GOVERNANCE` or `COMPLIANCE`; `Days` or `Years`). A version
keeps its retention until its date, and a legal hold has no date.

```bash
aws --endpoint-url "$RGW_ENDPOINT" s3api put-object --bucket "$LOCKED_BUCKET" --key contract.pdf --body contract.pdf \
    --object-lock-mode GOVERNANCE --object-lock-retain-until-date 2027-01-31T00:00:00Z
VERSION=$(aws --endpoint-url "$RGW_ENDPOINT" s3api head-object --bucket "$LOCKED_BUCKET" --key contract.pdf \
    --query VersionId --output text)
aws --endpoint-url "$RGW_ENDPOINT" s3api get-object-retention --bucket "$LOCKED_BUCKET" --key contract.pdf --version-id "$VERSION"
aws --endpoint-url "$RGW_ENDPOINT" s3api put-object-legal-hold --bucket "$LOCKED_BUCKET" --key contract.pdf \
    --version-id "$VERSION" --legal-hold Status=ON
```

Lifecycle rules do not remove a locked version before its retention date. Add a rule for noncurrent versions, or the data
stays after the lock ends.

### What object lock does not protect

- Administrators with access to the cluster. `radosgw-admin bucket rm --purge-objects` removes a bucket and all of its
  objects (upstream `radosgw-admin` man page), and an administrator who can reach the pools can also remove data.
- The loss of the cluster. Keep a second copy at another site, managed by other administrators.

> **UNVERIFIED** — in a test lab on 19.2.3, `bucket rm --purge-objects` removed a bucket that held a `COMPLIANCE` version,
> without a warning. This was not re-tested on 21.2.2. Test it on a scratch bucket before you rely on the retention rules
> against administrators.

## Decision tree

```mermaid
flowchart TD
    A[Retention need] --> B{Automatic deletion wanted}
    B -->|Yes| C[Lifecycle expiration on prefix, test on scratch bucket]
    B -->|No| D{Protect against deletion}
    D -->|Yes| E{Legal hold required}
    E -->|Yes| F[Object lock COMPLIANCE, owner sign-off]
    E -->|No| G[Object lock GOVERNANCE]
    D -->|No| H[Versioning only]
```

## Official references

- <https://docs.ceph.com/en/umbrella/radosgw/s3/bucketops/>
- <https://docs.ceph.com/en/umbrella/radosgw/s3/>
- <https://docs.ceph.com/en/umbrella/radosgw/config-ref/>
- <https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/>
