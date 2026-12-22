---
title: "S3 object lock (WORM)"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# S3 object lock (WORM)

Object lock stops the deletion of object versions for a set time. It protects against mistakes and ransomware that has S3 credentials.

| Protection | Who can remove it |
|---|---|
| `GOVERNANCE` retention | A user with `s3:BypassGovernanceRetention` and the bypass header |
| `COMPLIANCE` retention | Nobody through S3, until the date. It can be extended, not shortened |
| Legal hold | Anyone with `s3:PutObjectLegalHold`. It has no date |

## What it does not protect

- **Ceph administrators.** In the lab, `radosgw-admin bucket rm --purge-objects` deleted a bucket that held an object under `COMPLIANCE` retention. There was no warning. Anyone with `client.admin` can also delete the pool.
- Loss of the cluster. Keep a second copy at another site with other administrators.

If you need WORM for legal reasons, limit and audit admin access, and get your auditor's approval.

## Create a locked bucket

```bash
aws s3api create-bucket --bucket worm --object-lock-enabled-for-bucket
aws s3api put-object-lock-configuration --bucket worm --object-lock-configuration '{"ObjectLockEnabled":"Enabled","Rule":{"DefaultRetention":{"Mode":"GOVERNANCE","Days":30}}}'
aws s3api get-object-lock-configuration --bucket worm
```

Creation with object lock also enables versioning, which then cannot be suspended (`409`).

**Start with `GOVERNANCE` and a short time.** With `COMPLIANCE`, a mistake such as 3650 days cannot be corrected through S3, and the space stays in use.

A default rule applies to new objects only. The documentation says that object lock must be enabled at bucket creation. In 19.2.3, enabling it later worked on a bucket with versioning. Without versioning it failed: `409 InvalidBucketState: Object lock cannot be enabled unless the bucket has versioning enabled`. Do not build on this difference; create the bucket with object lock.

## Set it for one object

```bash
aws s3api put-object --bucket worm --key contract.pdf --body contract.pdf --object-lock-mode GOVERNANCE --object-lock-retain-until-date 2027-01-31T00:00:00Z
VERSION=$(aws s3api head-object --bucket worm --key contract.pdf --query VersionId --output text)
aws s3api get-object-retention --bucket worm --key contract.pdf --version-id "$VERSION"
aws s3api put-object-legal-hold --bucket worm --key contract.pdf --version-id "$VERSION" --legal-hold Status=ON
```

## Lab results (19.2.3)

| Action | Result |
|---|---|
| Delete without a version ID | 204. Adds a delete marker; the locked version stays |
| Delete a `COMPLIANCE` version, with bypass | 403 `AccessDenied`, forbidden by object lock |
| Shorten `COMPLIANCE` retention | 403 |
| Extend `COMPLIANCE` retention | 200 |
| Delete a `GOVERNANCE` version | 403 |
| The same with the bypass header | 204 |
| The same with the bypass header and a legal hold | 403 |

The bypass header is `--bypass-governance-retention` in the AWS CLI. The bucket owner has the right by default. Add a `Deny` for `s3:BypassGovernanceRetention` in the bucket policy for the application's user.

## Operate it

- Lifecycle rules do not remove a locked version before its date. Add a rule for noncurrent versions, or data stays after the lock ends.
- Plan capacity: locked data cannot be deleted when the cluster is [nearly full](../../runbooks/nearfull.md).
- Retention dates use the gateway's clock. Monitor time synchronisation.
- Run the object lock check of the [S3 smoke test](s3-testing.md) after each upgrade.

## Official references

- [Bucket operations: object lock](https://docs.ceph.com/en/umbrella/radosgw/s3/bucketops/)
- [Object operations](https://docs.ceph.com/en/umbrella/radosgw/s3/objectops/)
