---
title: "radosgw-admin cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# radosgw-admin cheatsheet

`radosgw-admin` changes the zone's pools directly. It needs `client.admin` or an entity with `rwx` on all RGW pools. "rgw" in the privileges column means that. In a multisite setup, change users, accounts and buckets in the **master zone**.

## Users and keys

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `radosgw-admin user list` | All user IDs | SAFE | rgw | all | Paged at 1000: `--max-entries`, `--marker` |
| `radosgw-admin user info --uid=U` | Keys, quotas, caps | SAFE | rgw | all | Prints the **secret keys** |
| `radosgw-admin user create --uid=U --display-name=N` | New user | CAUTION | rgw | all | Prints the secret key |
| `radosgw-admin key create --uid=U --key-type=s3 --gen-access-key --gen-secret` | One more key | CAUTION | rgw | all | Prints the secret key |
| `radosgw-admin key create --uid=U --key-type=s3 --access-key=K --key-active=false` | Deactivates a key, reversible | CAUTION | rgw | all | |
| `radosgw-admin key rm --uid=U --key-type=s3 --access-key=K` | Deletes a key | CRITICAL | rgw | all | No undo |
| `radosgw-admin user suspend --uid=U` | Blocks the user. `user enable` undoes it | CAUTION | rgw | all | |
| `radosgw-admin user rm --uid=U` | Deletes a user | CRITICAL | rgw | all | `--purge-data` deletes the objects too |

```bash
radosgw-admin user create --uid=app1 --display-name='App one' --max-buckets=10 > /dev/null
radosgw-admin user info --uid=app1 | grep -vE 'secret_key|access_key'
```

Lab output (19.2.3), shortened

```json
{
    "user_id": "app1",
    "display_name": "App one",
    "email": "",
    "suspended": 0,
    "max_buckets": 10
}
```

Rotation step by step: [RGW credentials](../security/rgw-credentials.md#rotate-an-access-key).

## Quotas and rate limits

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `radosgw-admin quota set --uid=U --quota-scope=user --max-size=10G` | Sets a limit | CAUTION | rgw | all | Has no effect until `quota enable` |
| `radosgw-admin quota enable --uid=U --quota-scope=user` | Turns it on | CAUTION | rgw | all | Checked with cached numbers |
| `radosgw-admin ratelimit set --ratelimit-scope=user --uid=U` | Requests or bytes for each interval | CAUTION | rgw | all | Applies to each gateway separately. Needs `ratelimit enable` |
| `radosgw-admin user stats --uid=U --sync-stats` | Usage, recalculated | CAUTION | rgw | all | Load with many buckets |

```bash
radosgw-admin quota set --uid=app1 --quota-scope=user --max-size=10G --max-objects=100000
radosgw-admin quota enable --uid=app1 --quota-scope=user
radosgw-admin user stats --uid=app1 --sync-stats
```

Lab output (19.2.3)

```json
{
    "stats": {
        "size": 19587,
        "size_actual": 36864,
        "size_kb": 20,
        "size_kb_actual": 36,
        "num_objects": 9
    },
    "last_stats_sync": "2026-12-22T18:17:52.867208Z",
    "last_stats_update": "2026-12-22T18:17:52.863902Z"
}
```

## Buckets

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `radosgw-admin bucket list` | All buckets. `--uid=U` for one user | SAFE | rgw | all | |
| `radosgw-admin bucket stats --bucket=B` | Size, objects, shards, owner | SAFE | rgw | all | Without `--bucket` it reads all buckets |
| `radosgw-admin bucket limit check` | Objects per shard and fill status | SAFE | rgw | all | |
| `radosgw-admin bucket check --bucket=B` | Compares the index statistics | SAFE | rgw | all | `--fix` changes them: CAUTION |
| `radosgw-admin bucket link`, `bucket chown` | New owner | CAUTION | rgw | all | The old owner loses access |
| `radosgw-admin bucket reshard --bucket=B --num-shards=N` | More index shards | CAUTION | rgw | all | Writes to the bucket wait during the final step |
| `radosgw-admin reshard list`, `reshard status` | Queue and state | SAFE | rgw | all | |
| `radosgw-admin bucket suspend`, `unsuspend` | Blocks one bucket | CAUTION | rgw | 20+ | In the manual from 20.2.6 |
| `radosgw-admin bucket logging list`, `info`, `flush` | S3 bucket logging | SAFE, CAUTION | rgw | 21 | In the manual from 21.2.2 |
| `radosgw-admin bucket rm --bucket=B --purge-objects` | Deletes the bucket with all objects | CRITICAL | rgw | all | `--bypass-gc` frees the space at once and removes the last chance |

```bash
radosgw-admin bucket limit check --uid=app1
radosgw-admin bucket stats --bucket=demo | grep -E '"(owner|num_shards|num_objects|size_kb_actual)"'
```

Lab output (19.2.3)

```json
[
    {
        "user_id": "app1",
        "buckets": [
            {
                "bucket": "demo",
                "tenant": "",
                "num_objects": 9,
                "num_shards": 11,
                "objects_per_shard": 0,
                "fill_status": "OK"
            }
        ]
    }
]
```

`fill_status` other than `OK` means that the bucket needs more shards. Dynamic resharding does it by itself if it is enabled.

## Space, garbage collection and lifecycle

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `radosgw-admin gc list` | Objects that wait for deletion | SAFE | rgw | all | `--include-all` shows also the ones that are not due |
| `radosgw-admin gc process` | Deletes due objects now | CAUTION | rgw | all | I/O load |
| `radosgw-admin lc list` | Buckets with a lifecycle policy, last run | SAFE | rgw | all | |
| `radosgw-admin lc process` | Runs the policies now | CRITICAL | rgw | all | Deletes objects that match |
| `radosgw-admin usage show --uid=U` | Billing data | SAFE | rgw | all | Empty unless `rgw_enable_usage_log` is on |

```bash
radosgw-admin gc list --include-all | grep -c '"tag"'
radosgw-admin lc list
```

Deleted objects free their space only after `rgw_gc_obj_min_wait` (2 hours by default). Space that does not come back at once is normal.

## Multisite

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `radosgw-admin sync status` | Metadata and data sync | SAFE | rgw | all | Run it in each zone |
| `radosgw-admin bucket sync status --bucket=B` | One bucket | SAFE | rgw | all | |
| `radosgw-admin sync error list` | Failed objects | SAFE | rgw | all | Shows old errors too |
| `radosgw-admin zonegroup get`, `zone get` | Configuration | SAFE | rgw | all | `zone get` prints the **system key** |
| `radosgw-admin period update --commit` | Publishes realm changes to all zones | CRITICAL | rgw | all | A mistake reaches all sites. Without `--commit` it only shows the result |

```bash
radosgw-admin sync status
```

Lab output (19.2.3), single zone

```text
          realm  ()
      zonegroup a4d8143c-a170-47f5-8f11-6202c90a40f1 (default)
           zone 7095d7ed-0296-4593-a2ab-1cdadf9fc5f9 (default)
   current time 2026-12-22T18:17:54Z
zonegroup features enabled: notification_v2,resharding
                   disabled: compress-encrypted
  metadata sync no sync (zone is master)
```

With several zones, look for `data is caught up with source`.

## Names that changed

The 21.2.2 manual writes `delete` for `period`, `zone`, `zonegroup`, `role` and `role-policy`, where older manuals write `rm`.

> **UNVERIFIED** — Whether 21.2.2 still accepts the `rm` form of these was not tested. Check `radosgw-admin help` before you use old scripts.

## Related pages

- [Users and buckets](../storage/rgw/users-buckets.md), [Multisite](../storage/rgw/multisite.md), [Admin Ops API](../api/rgw-admin-ops.md)
- <https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/>
- <https://docs.ceph.com/en/umbrella/radosgw/admin/>
