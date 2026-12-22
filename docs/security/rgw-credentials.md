---
title: "RGW users, S3 credentials and quotas"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RGW users, S3 credentials and quotas

`radosgw-admin` works directly on the RADOS pools. It needs a CephX entity with access to them, normally `client.admin`, and it does not need a running gateway. In a multisite setup, create and change users in the **master zone** only.

## Create a user

```bash
S3_USER=app1
umask 077
radosgw-admin user create --uid="$S3_USER" --display-name='App one' --max-buckets=10 \
  > "/root/rgw-$S3_USER.json"
```

The output contains the secret key, so the example writes it to a protected file. Hand the two values over through your secret store, then delete the file.

Never give a normal user `--system` or `--admin`. Both bypass the bucket permissions.

For several applications of one team, 19.2 and later can group users in an IAM **account** (`radosgw-admin account create`). The account owns the buckets, so a user can be deleted without losing them.

## Limit what a user can do

```bash
S3_USER=app1
radosgw-admin quota set --uid="$S3_USER" --quota-scope=user --max-size=10G --max-objects=100000
radosgw-admin quota enable --uid="$S3_USER" --quota-scope=user
radosgw-admin ratelimit set --ratelimit-scope=user --uid="$S3_USER" --max-write-ops=1000
radosgw-admin ratelimit enable --ratelimit-scope=user --uid="$S3_USER"
radosgw-admin user modify --uid="$S3_USER" --max-buckets=20
```

- A quota is checked with cached statistics. A user can go over it for a short time.
- Rate limits count per accumulation interval (`rgw_ratelimit_interval`, one minute by default) and **per gateway daemon**. With three gateways, a client can reach three times the limit.
- `--max-buckets=-1` stops bucket creation. `0` means no limit.

For read-only access to one bucket, use a bucket policy, not a second key. See [Policies, versioning and lifecycle](../storage/rgw/policies-versioning-lifecycle.md).

## Rotate an access key

A user can have several keys. This makes a rotation without downtime possible.

1. Add a second key. Both work now.

   ```bash
   S3_USER=app1
   umask 077
   radosgw-admin key create --uid="$S3_USER" --key-type=s3 --gen-access-key --gen-secret \
     > "/root/rgw-$S3_USER-new.json"
   ```

2. Give the new key to the application. Restart it and check that it works.

3. Deactivate the old key. This is reversible, because the secret stays stored.

   ```bash
   S3_USER=app1
   OLD_KEY=REPLACE_WITH_OLD_ACCESS_KEY
   radosgw-admin key create --uid="$S3_USER" --key-type=s3 --access-key="$OLD_KEY" --key-active=false \
     > /dev/null
   ```

   Requests with the old key now get `403 (InvalidAccessKeyId)`. If something breaks, run the command again with `--key-active=true`.

4. Wait for at least one full cycle of the application, including its monthly jobs.

5. > **STOP — CONFIRM**
   > `key rm` cannot be undone. Check that you name the old key.

   ```bash
   S3_USER=app1
   OLD_KEY=REPLACE_WITH_OLD_ACCESS_KEY
   radosgw-admin key rm --uid="$S3_USER" --key-type=s3 --access-key="$OLD_KEY"
   radosgw-admin user info --uid="$S3_USER" | grep -c '"access_key"'
   ```

If a key leaked, start with step 3 and accept the outage. Then look at the access log for what the key did. Presigned URLs made with the old key stop working too, because RGW checks their signature with the stored secret. STS session tokens carry their own key pair and can outlive the key.

> **UNVERIFIED** — The behaviour of STS tokens after a key change was not tested. After a leak, also suspend the user until the longest token lifetime has passed.

## Suspend and enable

```bash
radosgw-admin user suspend --uid=app1
radosgw-admin user enable --uid=app1
```

All keys of a suspended user get `403 (UserSuspended)`. The buckets and data stay. Suspend first, delete weeks later.

## Delete a user

> **STOP — CONFIRM**
> `radosgw-admin user rm --purge-data` deletes all buckets and objects of the user. There is no undo. Without `--purge-data`, the command refuses while the user owns buckets.

```bash
S3_USER=app1
radosgw-admin bucket list --uid="$S3_USER"
radosgw-admin user stats --uid="$S3_USER" --sync-stats
radosgw-admin user rm --uid="$S3_USER"
```

To keep the data, move each bucket to another user first:

```bash
radosgw-admin bucket link --bucket=demo --uid=app2
radosgw-admin bucket chown --bucket=demo --uid=app2
```

## Admin caps for automation

A portal that creates users through the [Admin Ops API](../api/rgw-admin-ops.md) needs an RGW user with caps. These are not CephX capabilities, they only have a similar name.

```bash
radosgw-admin user create --uid=portal --display-name='Self-service portal' > /dev/null
radosgw-admin caps add --uid=portal --caps='usage=read;metadata=read;users=read' > /dev/null
```

| Cap | Allows |
|---|---|
| `users=*` | Create users and keys. In practice full control over S3 data |
| `buckets=*` | Change and delete any bucket |
| `usage=read` | Read usage for billing |
| `metadata=read` | Read user metadata, **including secret keys** |

Add `write` only when the tool needs it. Remove caps with `radosgw-admin caps rm`.

## Dashboard and RGW

The dashboard manages RGW through a system user (`dashboard`) that it creates itself. After you rotate or delete that user's key, run `ceph dashboard set-rgw-credentials`.

## Audit

```bash
radosgw-admin user list
radosgw-admin user info --uid=app1 | grep -E '"(suspended|system|admin|active|create_date|type|perm)"'
```

Look for system users that nobody can explain, for users with `"caps"` that are not empty, and for keys with an old `create_date`.

## Sources

- <https://docs.ceph.com/en/umbrella/radosgw/admin/>
- <https://docs.ceph.com/en/umbrella/radosgw/account/>
- <https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/>
