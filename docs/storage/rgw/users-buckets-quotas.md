---
title: "RGW users, keys, buckets and quotas"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RGW users, keys, buckets and quotas

> **CAUTION** — a key printed to a terminal or ticket is compromised. Write generated keys to a file with mode 600 and
> send them to the owner through a protected channel. Removing a user or bucket is covered in
> [remove RGW](../../sop/removal/remove-rgw.md) and [remove an RBD image](../../sop/removal/remove-rbd-image.md) and
> is not done here.

## Applicable versions

All three series. The `radosgw-admin` options used here (`--gen-access-key`, `--gen-secret`, `--quota-scope`, `--max-size`,
`--max-objects`) are in the 21.2.2 man page. Global quotas live in the period configuration.

## Create a user with generated keys

```bash
UID_NAME=app01
radosgw-admin user create --uid=$UID_NAME --display-name="Application 01" \
    --email=ops@example.com --gen-access-key --gen-secret > /root/rgw-$UID_NAME.json
chmod 600 /root/rgw-$UID_NAME.json
```

The JSON file holds the access key and secret. Do not `cat` it into a ticket or chat. To read a single field in a
script, use `jq -r '.keys[0].access_key' /root/rgw-$UID_NAME.json` and keep the output out of logs.

Inspect the user without printing secrets:

```bash
radosgw-admin user info --uid=$UID_NAME | jq '{user_id, display_name, suspended, max_buckets}'
radosgw-admin user list
```

## Keys for an existing user

```bash
radosgw-admin key create --uid=$UID_NAME --key-type=s3 --gen-access-key --gen-secret
radosgw-admin key rm --uid=$UID_NAME --key-type=s3 --access-key=$OLD_ACCESS_KEY
```

Rotate keys in two steps: create the new key, move clients to it, then remove the old key. A removed key stops working
immediately. Routine rotation is in [key rotation](../../security/key-rotation.md).

## Caps

Caps grant administrative rights on the user's own data, for example to read usage or manage buckets through the
Admin Ops API:

```bash
radosgw-admin caps add --uid=$UID_NAME --caps="buckets=read;usage=read"
radosgw-admin caps rm --uid=$UID_NAME --caps="usage=read"
```

Do not give `users=*` or `--admin` to application users. The Admin Ops API caps are listed in
[RGW Admin Ops API](../../api/rgw-admin-ops-api.md).

## Quotas

Quotas are set per user or per bucket. Scope is required:

```bash
radosgw-admin quota set --quota-scope=user --uid=$UID_NAME --max-size=500G --max-objects=5000000
radosgw-admin quota enable --quota-scope=user --uid=$UID_NAME
radosgw-admin quota set --quota-scope=bucket --uid=$UID_NAME --max-objects=1000000
radosgw-admin quota enable --quota-scope=bucket --uid=$UID_NAME
```

A negative value means no limit. Disable a quota with `quota disable`. Read the current settings with:

```bash
radosgw-admin user info --uid=$UID_NAME | jq '.user_quota, .bucket_quota'
radosgw-admin user stats --uid=$UID_NAME --sync-stats
```

`user stats --sync-stats` refreshes the usage counters from the bucket indexes. Without it, the numbers can lag.

Gateways cache quota settings and refresh them periodically. A change can take a short time to apply everywhere.

## Buckets

```bash
radosgw-admin bucket list --uid=$UID_NAME
radosgw-admin bucket stats --bucket=$BUCKET
radosgw-admin bucket limit check
radosgw-admin bucket suspend --bucket=$BUCKET
radosgw-admin bucket unsuspend --bucket=$BUCKET
```

Captured output of `radosgw-admin bucket stats --bucket=logs`, trimmed:

Lab output (19.2.3), trimmed:

```text
    "bucket": "logs",
    "versioning": "off",
    "num_shards": 11,
    "object_lock_enabled": false,
    "owner": "app01",
    "usage": {"rgw.main": {"size": 1, "size_actual": 4096, "num_objects": 1}}
```

`bucket suspend` stops access to the bucket without deleting data; it is reversible. `bucket limit check` shows sharding stats for buckets; its option for listing only buckets nearing or over the per-shard object limit is described in the `radosgw-admin` man page. Resharding is covered in [dynamic resharding](https://docs.ceph.com/en/umbrella/radosgw/dynamicresharding/).

Ownership can change with `bucket chown`; check the owner's quota before moving a large bucket.

## Global quotas

Global quotas apply to every zone through the period configuration:

```bash
radosgw-admin global quota set --quota-scope bucket --max-objects 1024
radosgw-admin global quota enable --quota-scope bucket
radosgw-admin period update --commit
```

`period update --commit` is needed for the change to reach other zones in a multisite setup ([multisite](multisite.md)).

## Decision tree

```mermaid
flowchart TD
    A[Access request] --> B{Need admin API}
    B -->|Yes| C[Narrow caps, not admin]
    B -->|No| D[Plain user with key]
    D --> E{Limit usage}
    E -->|Yes| F[quota set with scope]
    E -->|No| G[Done]
    C --> G
    F --> G
```

## Official references

- <https://docs.ceph.com/en/umbrella/radosgw/admin/>
- <https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/>
- <https://docs.ceph.com/en/umbrella/radosgw/adminops/>
