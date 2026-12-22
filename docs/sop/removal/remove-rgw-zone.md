---
title: "Remove an RGW zone"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Remove an RGW zone

> **CRITICAL** — removes a site from a multisite configuration and can delete all its objects.

## 1. Purpose

Take a secondary zone out of a zonegroup, delete its configuration, and optionally its pools.

## 2. Scope

A **secondary** zone. To retire the master zone, first promote another zone with the failover procedure in
[multisite](../../storage/rgw/multisite.md), let it catch up, and then treat the old master as a secondary.

## 3. Applicable versions

All. The commands are `radosgw-admin zone delete` and `zonegroup remove`.

Two traps, both seen on 19.2.3:

- `radosgw-admin --help` lists `zone rm`, but the tool rejects it: `ERROR: Unrecognized argument: 'rm'`. Use `zone delete`.
- `zonegroup remove` takes a zone out of a zonegroup. `zonegroup delete` deletes the whole zonegroup.

## 4. Deployment method

Any. Gateways are stopped with the orchestrator or systemd.

## 5. Prerequisites

- All objects that exist only in this zone are synchronised or no longer needed. Check this also for buckets with sync
  policies: "caught up" covers only what is configured to sync.
- Clients use another zone's endpoint.

## 6. Required privileges

`client.admin` on the clusters of the master zone and of the zone to remove.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The master zone is removed by mistake | Low | No metadata writes; `radosgw-admin` stops working in the realm | Check `master_zone` first. The tool does **not** refuse |
| Objects not yet replicated | Medium | Permanent loss | `sync status` on both sides, then compare bucket statistics |
| Wrong pools deleted | Low | Loss of another zone, or with `.rgw.root` of the whole configuration | Take pool names from `zone get` |
| Zone deleted before it left the zonegroup | Low | `period update` fails | Keep the order below |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
ZONE=us-west
radosgw-admin zonegroup get | grep master_zone
radosgw-admin zone get --rgw-zone="$ZONE" | grep -E '"(id|name)"|pool'
radosgw-admin sync status
radosgw-admin sync error list | head
```

The `id` of the zone must **not** equal `master_zone`. Save the pool names; `zone get` also prints the system user's
keys, so do not store its full output.

## 9. Procedure

### Step 1 — Stop client traffic, let sync finish

Move clients to another zone. Then, on both sides, wait for `data is caught up with source`, with no shard
`recovering` or behind:

```bash
radosgw-admin sync status
radosgw-admin bucket sync status --bucket=important-bucket
radosgw-admin bucket stats --bucket=important-bucket
```

### Step 2 — Stop the gateways of the zone

```bash
ceph orch ls rgw --export > rgw-spec-before.yaml
ceph orch rm rgw.us-west
```

### Step 3 — Remove the zone from the zonegroup

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] This is not the master zone.
> - [ ] Both sides report caught up, and important buckets have equal object counts.
> - [ ] No client uses the zone's endpoints; its gateways are stopped.
> - [ ] The list of pools to delete comes from `zone get` and is saved.

On the master zone's cluster:

```bash
ZONEGROUP=us
ZONE=us-west
radosgw-admin zonegroup remove --rgw-zonegroup="$ZONEGROUP" --rgw-zone="$ZONE"
radosgw-admin period update --commit
```

### Step 4 — Delete the zone

On the cluster that holds the zone:

```bash
ZONE=us-west
radosgw-admin zone delete --rgw-zone="$ZONE"
radosgw-admin period update --commit
```

Run the second command only if this cluster also serves the master zone. On a separate cluster that is being retired,
the realm and period are leftovers: delete them with `radosgw-admin zonegroup delete` and `radosgw-admin realm rm`.

### Step 5 — Delete the pools

This deletes the objects. Never delete `.rgw.root` while any zone remains on this cluster.

```bash
ZONE=us-west
ceph osd pool ls | grep "^$ZONE\.rgw\."
ceph config set mon mon_allow_pool_delete true
for POOL in $(ceph osd pool ls | grep "^$ZONE\.rgw\."); do
  ceph osd pool rm "$POOL" "$POOL" --yes-i-really-really-mean-it
done
ceph config rm mon mon_allow_pool_delete
```

Check the first command's list against the saved pool names. Zones with custom placement use pool names that this
pattern misses.

## 10. Expected output

Lab output (19.2.3), real two-zone realm in one cluster:

```text
$ radosgw-admin sync status --rgw-zone=us-west
      data sync source: 4fc05f2e-bf66-436e-96a9-8586371aaf8d (us-east)
                        syncing
                        full sync: 0/128 shards
                        incremental sync: 128/128 shards
                        data is caught up with source
$ radosgw-admin zone delete --rgw-zone=us-west
$ radosgw-admin zone list
{
    "default_info": "4fc05f2e-bf66-436e-96a9-8586371aaf8d",
    "zones": [
        "us-east",
        "default"
    ]
}
$ ceph osd pool rm us-west.rgw.buckets.data us-west.rgw.buckets.data --yes-i-really-really-mean-it
pool 'us-west.rgw.buckets.data' removed
```

What happens when the **master** zone is removed. There is a notice, not an error:

```text
$ radosgw-admin zonegroup remove --rgw-zonegroup=us --rgw-zone=us-east
NOTICE: removed master_zone of zonegroup us
$ radosgw-admin period update --commit
Unable to initialize site config.
```

## 11. Validation

```bash
radosgw-admin zone list
radosgw-admin zonegroup get
radosgw-admin period get
radosgw-admin sync status
ceph osd pool ls
```

The zone is in none of them, and the other zones serve S3 requests. In the lab, all three test objects were still
readable from `us-east`.

## 12. Rollback

- **After step 3:** add the zone back with `radosgw-admin zonegroup add --rgw-zonegroup=us --rgw-zone=us-west`, commit
  the period, start the gateways.
- **Master zone removed by mistake, not committed:** in the lab, `radosgw-admin zonegroup add --rgw-zonegroup=us
  --rgw-zone=us-east --master` followed by `radosgw-admin period update --commit` repaired it.
- **After step 4:** create the zone again with the same name; sync starts from the beginning unless the pools remain.
- **After step 5:** none for objects that existed only here.

## 13. Escalation

If `radosgw-admin` prints `Unable to initialize site config`, stop changing the realm and use the rollback above. If
gateways of the remaining zones fail, see [RGW unavailable](../../runbooks/rgw-unavailable.md).

## 14. Post-operation checks

- Remove the zone from DNS, load balancers and monitoring.
- Delete the system user or rotate its key if the retired site knew it: [RGW credentials](../../security/rgw-credentials.md).
- Sync logs on the remaining zones shrink; `sync status` no longer lists the zone as a source.

## 15. Official references

- [Multisite: deleting a zone](https://docs.ceph.com/en/umbrella/radosgw/multisite/)
- [radosgw-admin(8)](https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/)
- [Pools](https://docs.ceph.com/en/umbrella/rados/operations/pools/)

The multisite page shows `zonegroup remove --zonegroup=… --zone=…` in its "Deleting a Zone" section. The other sections
of the same page, and our lab, use `--rgw-zonegroup` and `--rgw-zone`.
