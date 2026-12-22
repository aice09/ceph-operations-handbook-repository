---
title: "RGW bucket policies and public access block"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (account-level S3 Control: Umbrella)"
deployment: "any"
verified: "2026-12-23"
---

# RGW bucket policies and public access block

A bucket policy grants or denies S3 requests on one bucket. The bucket owner sets it with an S3 client, not with
`radosgw-admin`. The public access block is a second guard: it refuses public ACLs or policies even when someone
writes one. Both change who can read data, so both are CAUTION operations.

Versioning and lifecycle rules are in [lifecycle and versioning](lifecycle-and-versioning.md).

## Set and read a policy

Create a policy file that lets one user list and read only the `public/` prefix of a bucket. The principal format is
the one in the upstream bucket-policy page: `arn:aws:iam::TENANT:user/NAME`. Without a tenant, leave the tenant field
empty, as in `arn:aws:iam:::user/NAME`.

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
export AWS_PROFILE=owner
export AWS_ENDPOINT_URL=https://s3.example.com
aws s3api put-bucket-policy --bucket reports --policy file://policy.json
aws s3api get-bucket-policy --bucket reports --query Policy --output text | jq .
```

Both actions in the example appear in the upstream list of supported actions (`s3:GetObject` and `s3:ListBucket`).
Test the policy with the reader's key on a scratch bucket before you rely on it.

A policy that names an action RGW does not accept is refused. Captured output for a policy with the invalid action
`s3:Nope`:

Lab output (19.2.3):

```text
400 InvalidArgument: At character offset 89, `s3:Nope` is not a valid action.
```

For identities, see [RGW identity and policies](../../security/rgw-identity-and-policies.md). Upstream notes that RGW does not yet support policies on users, groups or roles, and that bucket policies do not
support string interpolation. Grant access to the individual user named in the principal.

### Tenants

RGW gives each tenant its own bucket namespace. Under AWS, all accounts share one namespace. To use the same policy
on AWS and RGW, use the Amazon account ID as the tenant ID when you create the user. To reach a bucket owned by another
tenant, address it as `tenant:bucket` in the request.

> **Caution** — `"Principal": "*"` allows anyone who can reach the gateway. Use it only for a bucket that is meant to
> be public, and combine it with the public access block below.

A wrong `Deny` can lock out the owner. Keep an admin user that can delete or replace the policy, and test a change on
a scratch bucket first.

## Delete a policy

```bash
aws s3api delete-bucket-policy --bucket reports
```

Save the current policy first, so that you can restore it.

## Public access block

The bucket-level `PublicAccessBlock` is supported in this release line (S3 API). The account-level block through the
S3 Control API is supported from Umbrella (21.2.x). When both are set, the more restrictive setting applies.

```bash
aws s3api put-public-access-block --bucket reports \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api get-public-access-block --bucket reports
```

> **UNVERIFIED** — the behaviour of `BlockPublicAcls` and `BlockPublicPolicy` on each release was not tested for this
> page. Behaviour can differ between releases. Test the block on a scratch bucket first: confirm that the owner can
> still write objects, and that a policy naming one user is accepted.

Account-level settings use the S3 Control API, which uses the account ID in the request. The `s3control` API is enabled by
default through `rgw_enable_apis`. Upstream requires a wildcard DNS entry for the account hostname; see the upstream S3 Control page below.

## Check before you change anything

1. `aws s3api get-bucket-policy` returns the current policy, or an error if none exists. Save the output before you
   change it, so you can restore it.
2. `aws s3api get-public-access-block` shows whether the block is already set.
3. Test the new policy with the affected user's key on a scratch bucket.

## Official references

- [Bucket policies](https://docs.ceph.com/en/umbrella/radosgw/bucketpolicy/)
- [S3 API support](https://docs.ceph.com/en/umbrella/radosgw/s3/)
- [S3 Control](https://docs.ceph.com/en/umbrella/radosgw/s3/s3control/)
