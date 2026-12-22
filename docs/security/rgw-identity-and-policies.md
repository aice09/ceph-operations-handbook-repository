---
title: "RGW identity and access: users, accounts, IAM, STS and bucket policies"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x (accounts and IAM from Squid), Tentacle 20.2.x (STS Lite deprecated), Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "cephadm"
verified: "2026-12-23"
---

# RGW identity and access: users, accounts, IAM, STS and bucket policies

> **CAUTION** — identity changes take effect for every request that uses the identity. Suspending a user, removing a key,
> or replacing a policy can cut off applications at once. Change one identity at a time and keep the previous key until
> the application has switched.

The Ceph Object Gateway (RGW) has several identity models. They can coexist on one cluster:

| Model | Who manages it | Available in | Use it for |
|---|---|---|---|
| Users, subusers, S3 and Swift keys | Administrator, `radosgw-admin` | All supported releases | Single applications and tenants |
| Accounts with an account root user | Administrator creates, root user manages | Squid and later | Self-service tenants |
| IAM users, groups and roles (IAM API) | Account root user, or delegated users | Squid and later | Fine-grained access inside an account |
| STS (temporary credentials) | Roles and OIDC or LDAP providers | Available in the releases checked; see below | Short-lived credentials for workloads |
| Bucket policies | Bucket owner | Bucket policies since Luminous | Access to one bucket for other principals |

Background: [multitenancy](https://docs.ceph.com/en/umbrella/radosgw/multitenancy/), [users, buckets and quotas](../storage/rgw/users-buckets-quotas.md).

## 1. Users, subusers and keys

Basic identity, as covered in the [RGW cheatsheet](../cheatsheets/rgw.md):

```bash
radosgw-admin user create --uid=photo-app --display-name="Photo app"
radosgw-admin key create --uid=photo-app --gen-access-key --gen-secret
radosgw-admin user suspend --uid=photo-app       # reversible block
radosgw-admin user enable --uid=photo-app
```

- A user can hold more than one S3 key. Create the new key, move the application, then remove the old key with
  `radosgw-admin key rm --uid=photo-app --access-key=<old-key>`.
- A Swift subuser is created with `radosgw-admin subuser create --uid=... --subuser=...:swift --access=full`. Access
  levels in the man page are `read`, `write`, `readwrite` and `full`.
- Admin caps (`radosgw-admin caps add --uid=... --caps="users=read"`) grant access to the Admin Ops API. Grant only what
  the tool needs; see the [Admin Ops API](../api/rgw-admin-ops-api.md).
- Secret keys appear in `radosgw-admin user info` output. Redact it before sharing.

## 2. Accounts (Squid and later)

The account page is marked `versionadded:: Squid`. An account is a self-service container for users, groups and roles.
An administrator creates it, and the **account root user** manages everything inside:

```bash
radosgw-admin account create --account-name=photos --email=owner@example.com
radosgw-admin account stats --account-id=REPLACE_WITH_ACCOUNT_ID --sync-stats
radosgw-admin account rm --account-id=REPLACE_WITH_ACCOUNT_ID
```

These `account` subcommands come from the [account guide](https://docs.ceph.com/en/umbrella/radosgw/account/); they are
not in the `radosgw-admin` man page checked for this handbook. Use the account ID the create command returns; do not
guess it.

The account root user's keys can call the IAM API. The root user should create narrower IAM users and roles for
applications and keep its own keys for administration only.

## 3. IAM API (Squid and later)

The IAM page is marked `versionadded:: Squid`. RGW serves a subset of the Amazon IAM API on the same HTTP endpoint as S3.
By default only account root users may use it, and they see only their own account. They delegate by attaching policies.
The page's tables list the supported actions; check them before writing automation, because an unsupported action fails.

Roles, role policies and trust policies are also managed by `radosgw-admin`:

```bash
radosgw-admin role create --role-name=S3Access1 \
  --assume-role-policy-doc='{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"AWS":["arn:aws:iam:::user/photo-app"]},"Action":["sts:AssumeRole"]}]}'
radosgw-admin role get --role-name=S3Access1
radosgw-admin role delete --role-name=S3Access1          # check dependent policies first
```

The trust policy example above is shaped after the upstream role page. Check the principal ARN format against the
[role guide](https://docs.ceph.com/en/umbrella/radosgw/role/) before using it.

## 4. STS

STS returns temporary credentials. It is off by default.

| Option | Default in 21.2.2 | Purpose |
|---|---|---|
| `rgw_s3_auth_use_sts` | `false` | Allows S3 authentication with STS-issued credentials. |
| `rgw_sts_key` | unset | Key used to protect STS session tokens. Keep it secret and identical on every RGW that issues or checks tokens. |
| `rgw_sts_max_session_duration` | 43200 seconds | Upper limit for a session. |

The STS page lists `AssumeRole` and `AssumeRoleWithWebIdentity`. The web-identity flow needs an OpenID Connect provider
registered for the account before the call.

**Security note.** CVE-2026-39944 allowed a bit-flip in RGW's STS session tokens, which led to privilege escalation. It
affects releases before 19.2.6 and 20.2.4 and needs `rgw_s3_auth_use_sts` set to true. Patch first, then review every
role that trusts a web identity.

**STS Lite** is marked `deprecated:: Tentacle` in the upstream docs, and the Tentacle release notes say the same. Do not
build new integrations on STS Lite; use STS with OIDC or the IAM API.

## 5. Bucket policies

Bucket policies are attached to one bucket and name principals. They are the least complex way to give another
identity access to a single bucket. The upstream bucket-policy page is marked `versionadded:: Luminous`. Attach them
with an S3 client (`put-bucket-policy`), not with `radosgw-admin`.

- Prefer an explicit `Deny` for data that must never be read by a given principal.
- Test a policy with a non-owner identity before you announce it.
- After a change, read it back with `get-bucket-policy` and compare with the file in your change record.

The repository's [S3 API page](../api/s3-api.md) lists the verbs the gateway supports; see also
[S3 clients](../storage/rgw/s3-clients.md).

## 6. Choosing a model

- One application, one bucket: an RGW user with one key, plus a bucket policy if other identities need access.
- Multiple teams on one cluster: accounts, with an IAM role per application.
- Workloads that must not hold long-lived keys: STS with an OIDC provider, on a release with the CVE-2026-39944 fix.

## 7. Verification

```bash
radosgw-admin user info --uid=photo-app | grep -c access_key     # expected count of keys
radosgw-admin bucket stats --bucket=photos | head -20
```

Then test each application with its own key. A key that works in a test is not proof that the policy is right. Test one
denied action as well.

## Related

- [CephX users and caps](cephx-users-and-caps.md), [hardening](hardening.md), [audit and CVE tracking](audit-and-cve-tracking.md).
- [RGW cheatsheet](../cheatsheets/rgw.md), [RGW deployment](../storage/rgw/deploy-rgw.md), [multisite](../storage/rgw/multisite.md).
- Upstream: [STS](https://docs.ceph.com/en/umbrella/radosgw/STS/), [IAM](https://docs.ceph.com/en/umbrella/radosgw/iam/),
  [bucket policies](https://docs.ceph.com/en/umbrella/radosgw/bucketpolicy/).
