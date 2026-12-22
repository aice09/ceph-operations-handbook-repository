---
title: "Cheatsheet: RGW users, buckets, quotas, sync and housekeeping"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Cheatsheet: RGW users, buckets, quotas, sync and housekeeping

> **CAUTION** — user, key, quota and sync changes affect client access or replication. `bucket rm --purge-objects`,
> `user rm --purge-data`, `bilog trim` without a sync check, and multisite realm or zone removal are CRITICAL. They are
> in [danger commands](danger-commands.md) only.

Background: [deploy RGW](../storage/rgw/deploy-rgw.md), [users, buckets and quotas](../storage/rgw/users-buckets-quotas.md),
[multisite](../storage/rgw/multisite.md). Accounts, IAM and STS are in
[RGW identity and policies](../security/rgw-identity-and-policies.md).

`radosgw-admin` runs on a host with an admin keyring. On cephadm, use `cephadm shell -- radosgw-admin ...` or run it inside
an RGW container.

```bash
UID_NAME=johndoe
BUCKET=photos
```

## Users and keys

| Command | What it does | Class |
|---|---|---|
| `radosgw-admin user list` | All users. | SAFE |
| `radosgw-admin user info --uid=$UID_NAME` | Keys, caps, quotas and suspension state. Shows secret keys: handle the output carefully. | SAFE |
| `radosgw-admin user stats --uid=$UID_NAME [--sync-stats]` | Usage totals for a user. `--sync-stats` recomputes them and is slower. | SAFE |
| `radosgw-admin user check --uid=$UID_NAME` | Checks user metadata consistency. | SAFE |
| `radosgw-admin user create --uid=$UID_NAME --display-name="..."` | Creates a user and its first S3 key. | CAUTION |
| `radosgw-admin user modify --uid=$UID_NAME --display-name="..."` | Changes user attributes. | CAUTION |
| `radosgw-admin user suspend --uid=$UID_NAME` | Blocks all access by this user. Reversible with `user enable`. | CAUTION |
| `radosgw-admin user enable --uid=$UID_NAME` | Re-enables a suspended user. | CAUTION |
| `radosgw-admin key create --uid=$UID_NAME --gen-access-key --gen-secret` | Adds an S3 key pair. The old key keeps working until removed. | CAUTION |
| `radosgw-admin key rm --uid=$UID_NAME --access-key=<key>` | Removes one S3 key. Clients using it fail at once. | CAUTION |
| `radosgw-admin subuser create --uid=$UID_NAME --subuser=$UID_NAME:swift --access=full` | Creates a Swift subuser. | CAUTION |
| `radosgw-admin caps add --uid=$UID_NAME --caps="users=read"` | Adds admin caps for the Admin Ops API. | CAUTION |
| `radosgw-admin caps rm --uid=$UID_NAME --caps="users=read"` | Removes admin caps. | CAUTION |

Create the key pair, then pass it to clients through a secret store, not through a command line:

```bash
radosgw-admin user create --uid="$UID_NAME" --display-name="Photo service" \
  > /root/rgw-user-$UID_NAME.json
chmod 600 /root/rgw-user-$UID_NAME.json
```

The JSON file holds secret keys. Delete or move it into the secret store after use.

```bash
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

Key rotation: [RGW identity and policies](../security/rgw-identity-and-policies.md).

```bash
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

| Command | What it does | Class |
|---|---|---|
| `radosgw-admin bucket list [--uid=$UID_NAME]` | Buckets, optionally for one user. | SAFE |
| `radosgw-admin bucket stats --bucket=$BUCKET` | Object count, size and shard count. | SAFE |
| `radosgw-admin bucket limit check` | Objects per index shard against the limit. | SAFE |
| `radosgw-admin bucket check --bucket=$BUCKET` | Index consistency check. Add `--fix` only after a read-only run. | SAFE |
| `radosgw-admin bucket link --bucket=$BUCKET --uid=<new-owner>` | Points a bucket at another owner. | CAUTION |
| `radosgw-admin bucket chown --bucket=$BUCKET --uid=<new-owner>` | Changes owner and object ACLs. | CAUTION |
| `radosgw-admin bucket reshard --bucket=$BUCKET --num-shards=<n>` | Reshards the bucket index. Writes block during the reshard. | CAUTION |
| `radosgw-admin reshard list` / `reshard status --bucket=$BUCKET` | Pending reshard work. | SAFE |
| `radosgw-admin bucket suspend --bucket=$BUCKET` | Blocks writes and reads to one bucket. | CAUTION |
| `radosgw-admin bucket unsuspend --bucket=$BUCKET` | Reverses the line above. | CAUTION |
| `radosgw-admin bucket rm --bucket=$BUCKET` | Removes an empty bucket. Add `--purge-objects` to delete its objects too (CRITICAL). | CAUTION |

```bash
radosgw-admin bucket limit check --uid=app1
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

`fill_status` other than `OK` means that the bucket needs more index shards.

## Quotas

| Command | What it does | Class |
|---|---|---|
| `radosgw-admin quota set --quota-scope=user --uid=$UID_NAME --max-objects=1024 --max-size=1G` | Per-user quota. Accepts `--max-objects` and `--max-size`. | CAUTION |
| `radosgw-admin quota set --quota-scope=bucket --bucket=$BUCKET --max-objects=...` | Per-bucket quota. | CAUTION |
| `radosgw-admin quota enable --quota-scope=user --uid=$UID_NAME` | Turns a configured quota on. | CAUTION |
| `radosgw-admin quota disable --quota-scope=user --uid=$UID_NAME` | Turns it off without losing the value. | CAUTION |
| `radosgw-admin global quota get` | Default quota applied to new users or buckets. | SAFE |

## Multisite and sync (read only)

| Command | What it does | Class |
|---|---|---|
| `radosgw-admin realm list` / `zonegroup list` / `zone list` | Multisite topology names. | SAFE |
| `radosgw-admin zonegroup get` / `zone get` | Configuration of the current zone group or zone. | SAFE |
| `radosgw-admin period get` | Current period. | SAFE |
| `radosgw-admin metadata sync status` | Metadata sync progress. | SAFE |
| `radosgw-admin data sync status --source-zone=<zone>` | Data sync progress from a peer zone. | SAFE |
| `radosgw-admin sync error list` | Pending sync errors. | SAFE |
| `radosgw-admin bucket sync disable --bucket=$BUCKET` / `enable` | Stops or resumes sync for one bucket. | CAUTION |
| `radosgw-admin period update --commit` | Commits a configuration change to all zones. Every zone must be reachable. | CAUTION |

Do not trim sync logs (`bilog trim`, `mdlog trim`, `datalog trim`, `sync error trim`) until the peer confirms it has
read them. Trimming ahead of sync causes resyncs. See [multisite](../storage/rgw/multisite.md).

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

## Housekeeping

| Command | What it does | Class |
|---|---|---|
| `radosgw-admin usage show --uid=$UID_NAME` | Usage records. | SAFE |
| `radosgw-admin gc list` | Garbage-collection queue. Read only. | SAFE |
| `radosgw-admin gc process` | Runs garbage collection now. Adds I/O. | CAUTION |
| `radosgw-admin lc list` | Lifecycle policy state per bucket. | SAFE |
| `radosgw-admin lc process` | Runs lifecycle expiry now. Deletes objects that match rules. | CAUTION |
| `radosgw-admin log list` / `log show` | RGW logs. | SAFE |
| `radosgw-admin metadata list user` | Lists metadata of one type. | SAFE |

## Accounts and roles (Squid and later)

Accounts were added in Squid (`versionadded`). Commands from the
[account guide](https://docs.ceph.com/en/umbrella/radosgw/account/); they are not in the `radosgw-admin` man page:

| Command | What it does | Class |
|---|---|---|
| `radosgw-admin account create [--account-name=N] [--account-id=ID] [--email=E]` | Creates an account and its root user. | CAUTION |
| `radosgw-admin account stats --account-id=ID --sync-stats` | Usage of an account. | SAFE |
| `radosgw-admin account rm --account-id=ID` | Removes an account. Confirm no resources remain. | CAUTION |
| `radosgw-admin role create` / `role list` / `role get` | IAM role management (see the [roles guide](https://docs.ceph.com/en/umbrella/radosgw/role/)). | CAUTION |

## Related

- [Danger commands](danger-commands.md), [config and auth](config-and-auth.md), [cephadm orchestration](cephadm-orch.md).
- [S3 API](../api/s3-api.md), [RGW admin ops API](../api/rgw-admin-ops-api.md).
- Upstream: [radosgw-admin man page](https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/),
  [admin guide](https://docs.ceph.com/en/umbrella/radosgw/admin/).
