---
title: "RGW users, accounts and buckets"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RGW users, accounts and buckets

Key creation, rotation, suspension and admin caps are in [RGW credentials](../../security/rgw-credentials.md). This page covers ownership, buckets and limits.

In a [multisite](multisite.md) setup, change users and accounts in the master zone.

## Who owns a bucket

| Owner | When | Effect of deleting the user |
|---|---|---|
| User | Default | Needs a new owner first, or all data goes |
| Account (Squid and later) | Several users or applications of one team | None. The account owns the buckets |

```bash
umask 077
radosgw-admin account create --account-name=team-a --email=team-a@example.com > account.json
ACCOUNT_ID=$(jq -r .id account.json)
radosgw-admin user create --uid=team-a-root --display-name=TeamARoot --account-id="$ACCOUNT_ID" --account-root > team-a-root.json
radosgw-admin quota set --quota-scope=account --account-id="$ACCOUNT_ID" --max-size=5T
radosgw-admin quota enable --quota-scope=account --account-id="$ACCOUNT_ID"
radosgw-admin account list
```

An account ID is `RGW` and 17 digits. The account root user can create further users, roles and policies through the IAM API. An old user can be moved into an account with `radosgw-admin user modify --uid=NAME --account-id=ID`. This also moves the ownership of its buckets, and it cannot be undone. **The user then has no permissions** until you add an identity policy or `--account-root`. Names of account users allow letters, digits and `+=,.@-_`, but no spaces. This migration was not run in the lab.

## Inspect

```bash
radosgw-admin user list
radosgw-admin user stats --uid=app01 --sync-stats
radosgw-admin bucket list --uid=app01
radosgw-admin bucket stats --bucket=logs
radosgw-admin bucket limit check
```

The subcommand is `list`. `user ls` and `account ls` are not valid.

`bucket stats` shows size, object count, shards, owner, versioning and object lock:

```text
Lab output (19.2.3), trimmed
    "bucket": "logs",
    "versioning": "off",
    "num_shards": 11,
    "object_lock_enabled": false,
    "owner": "app01",
    "usage": {"rgw.main": {"size": 1, "size_actual": 4096, "num_objects": 1}}
```

`size_actual` counts 4 KiB blocks. Many small objects use much more than `size`.

`bucket limit check` shows `fill_status` for each bucket index shard. With dynamic resharding (default), RGW adds shards by itself at about 100,000 objects per shard. Writes to the bucket pause for a short time during a reshard.

## Quotas and rate limits

```bash
radosgw-admin quota set --quota-scope=user --uid=app01 --max-size=1T --max-objects=10000000
radosgw-admin quota enable --quota-scope=user --uid=app01
radosgw-admin quota set --quota-scope=bucket --uid=app01 --max-objects=1000000
radosgw-admin quota enable --quota-scope=bucket --uid=app01
radosgw-admin ratelimit get --ratelimit-scope=user --uid=app01
```

| Scope | Limits |
|---|---|
| `user` | All buckets of the user together |
| `bucket` with `--uid` | **Each** bucket of the user |
| `bucket` with `--bucket` | One bucket |
| `account` | All buckets of the account |

`quota set` alone does nothing. You must also run `enable`. A client over its quota gets `403 QuotaExceeded`; over its rate limit it gets `503 SlowDown` (with a `Retry-After` header in Umbrella). Details and rate limit commands are in [RGW credentials](../../security/rgw-credentials.md#limit-what-a-user-can-do).

## Usage accounting

The usage log is off by default, so `radosgw-admin usage show` is empty. Turn it on, then restart the gateways:

```bash
ceph config set client.rgw rgw_enable_usage_log true
ceph orch restart rgw.main
radosgw-admin usage show --uid=app01 --start-date=2026-12-01 --end-date=2027-01-01
radosgw-admin usage trim --end-date=2026-09-01
```

The log grows in the `log` pool. Trim it on a schedule.

## Change the owner

```bash
radosgw-admin bucket link --bucket=logs --uid=app02
radosgw-admin bucket chown --bucket=logs --uid=app02
```

`link` moves the bucket. `chown` also changes the ACL of every object, which takes long for large buckets.

## Stop access to one bucket

`radosgw-admin bucket suspend --bucket=logs` and `bucket unsuspend` are new in 21.2.1. On older releases, suspend the user or use a bucket policy with `Deny`.

## Delete a bucket

> **STOP — CONFIRM**
> `--purge-objects` deletes every object and version. There is no trash. In the lab it also deleted a bucket with [compliance-mode object locks](object-lock.md#what-it-does-not-protect). Confirm the bucket name, the owner's approval, the object count in `bucket stats`, and in multisite that the deletion may reach all zones.

```bash
BUCKET=old-logs
radosgw-admin bucket stats --bucket="$BUCKET"
radosgw-admin bucket rm --bucket="$BUCKET" --purge-objects
```

An empty bucket needs no `--purge-objects`. Space comes back only after garbage collection (`rgw_gc_obj_min_wait`, 2 hours by default). `radosgw-admin gc list --include-all` shows what is waiting. For a bucket with many objects, a [lifecycle rule](policies-versioning-lifecycle.md#lifecycle) is gentler than a purge.

## Official references

- [Admin guide](https://docs.ceph.com/en/umbrella/radosgw/admin/), [Accounts](https://docs.ceph.com/en/umbrella/radosgw/account/)
- [radosgw-admin(8)](https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/)
- [Dynamic resharding](https://docs.ceph.com/en/umbrella/radosgw/dynamicresharding/)
