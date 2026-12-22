---
title: "Remove RGW daemons, users, buckets or zones"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Remove RGW daemons, users, buckets or zones

> **CRITICAL** — removing a bucket with `--purge-objects` deletes every object in it. Removing a user with `user rm`
> deletes its keys, so every S3 or Swift client using them stops working at once. Removing a zone from a multisite setup
> can strand data in the other zones. Only the gateway daemon step is reversible.

## 1. Purpose

Remove an RGW service (its gateway daemons), or the RGW data it holds (users, buckets, zones) when the data is retired.

## 2. Scope

Three levels, each with its own gate:

| Level | What is removed | Reversible? |
|---|---|---|
| A. Gateway daemons | The `rgw` service and its daemons | Yes, by re-applying the spec |
| B. Users and buckets | Keys, bucket indexes and objects | No, unless backed up |
| C. Zone, zonegroup, realm | Multisite configuration and pools | No; affects other zones |

Level A is in scope here because it is the first step of any RGW removal. Levels B and C need the approval of the data owner
and, for C, of every zone owner.

## 3. Applicable versions

Verified against Umbrella 21.2.2: `doc/cephadm/services/index.rst` (`ceph orch rm rgw.<name>`),
`doc/radosgw/admin.rst` (`user rm`, `subuser rm`), `doc/radosgw/multisite.rst` (`zone delete`, `realm rm`), and
`doc/man/8/radosgw-admin.rst` (`bucket rm` with `--purge-objects`, `--bypass-gc`, `--inconsistent-index`).

> **UNVERIFIED** — the `radosgw-admin` commands are checked against the documentation only in this handbook; the RGW
> source is not in the checked tree. Confirm each flag with `radosgw-admin bucket rm --help` on the target release.
> The same applies to the zone commands in Squid and Tentacle.

## 4. Deployment method

cephadm for the gateway daemons (level A). `radosgw-admin` on any host with the admin keyring for levels B and C.

## 5. Prerequisites

- The owners of every bucket and user are known and have been told the planned window. S3 and Swift clients will fail.
- For level B, a backup of every bucket to be removed exists and has been restored in a test (see
  [RGW users, buckets and quotas](../../storage/rgw/users-buckets-quotas.md)).
- For level C, every zone's owner has agreed. The zone's pools are listed.
- Load balancers and DNS entries that point to the gateways are updated before level A.
- Lifecycle rules and multisite sync are checked for the buckets concerned (see
  [lifecycle and versioning](../../storage/rgw/lifecycle-and-versioning.md) and [multisite](../../storage/rgw/multisite.md)).

## 6. Required privileges

`client.admin` for the orchestrator. `radosgw-admin` needs a key with the rgw admin capability; use the admin user for the
change and do not share the key with clients.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wrong bucket or user name | Medium | Loss of data that was still needed | Read the name from `bucket stats` and type it twice in the change record |
| Clients keep using removed credentials | High | Application errors | Notify owners; suspend access as the admin guide describes |
| Objects in the garbage collector are not reclaimed | Medium | Space not freed | Use `--bypass-gc` only with the owner's approval (see step 4) |
| Zone removed while another zone still syncs | Low | Divergent data | Stop sync and get all zone owners to agree before level C |
| Gateway removed before the load balancer | Medium | Outage | Remove the load balancer entry first |

## 8. Pre-operation health checks

```bash
RGW_SERVICE=rgw.myrgw
ceph orch ls rgw
ceph orch ps --service-name "$RGW_SERVICE"
radosgw-admin bucket list
radosgw-admin user list
ceph -s
```

`ceph -s` must be clean for the pools the gateways use. A warning about the RGW pools is a stop until it is explained.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The gateway service name was read from `ceph orch ls rgw`.
> - [ ] Load balancer and DNS entries no longer send traffic to the gateways, or the owner has accepted the outage.
> - [ ] Every bucket and user in scope is listed in the change record, with its owner.
> - [ ] A backup of each bucket in scope is confirmed and restored in a test.
> - [ ] The garbage collector and `--bypass-gc` choice were approved by the data owner.
> - [ ] For a zone: every zone owner agreed, sync was stopped, and the zone pools were listed.
> - [ ] Client owners have been notified of the window.
> - [ ] The rollback is understood: level A can be re-applied; levels B and C cannot.

### Step 1 — Level A: remove the gateway service

```bash
RGW_SERVICE=rgw.myrgw
ceph orch rm "$RGW_SERVICE"
```

The service spec and its daemons are removed. The buckets, users and pools stay. See
[remove a manager or service](remove-manager-or-service.md) for the spec export and the rollback.

### Step 2 — Level B: remove a user (after backup)

```bash
RGW_UID=johndoe
radosgw-admin user rm --uid="$RGW_UID"
```

`user rm` removes the user and its subusers. Add `--purge-data` only if the user's data is to be deleted with the user.
`--purge-keys` removes a subuser's keys when a subuser is removed with `subuser rm`.

### Step 3 — Level B: remove a bucket and its objects (after backup)

```bash
BUCKET=old-logs
radosgw-admin bucket rm --bucket="$BUCKET" --purge-objects
```

`--purge-objects` deletes every object in the bucket. The bucket must be empty otherwise, so the command is the way to
remove the data as well as the index.

### Step 4 — Level B: bypass the garbage collector (only when approved)

```bash
BUCKET=old-logs
radosgw-admin bucket rm --bucket="$BUCKET" --purge-objects --bypass-gc
```

`--bypass-gc` triggers object deletion without involving the garbage collector (`doc/man/8/radosgw-admin.rst`).
`--inconsistent-index` is only meaningful with `--bypass-gc` and ignores bucket index consistency; use it only with a
second approval.

### Step 5 — Level C: zone and realm (only with all zone owners agreed)

Deleting a zone is a multi-step change. The steps, their order and the period update are in the multisite documentation
(`doc/radosgw/multisite.rst`), which must be followed as written; this page does not reproduce them. The `realm rm`
command is used only when the realm has no zone left.

> **Note** — in 21.2.2 the subcommand is `zone delete`: it is the only spelling in the command table of
> `src/rgw/radosgw-admin/radosgw-admin.cc`. The 19.2.3 help output lists `zone rm`. On Squid, run
> `radosgw-admin help | grep zone` and use the name it prints.

Pools of the zone are removed with [remove a pool](remove-pool.md) as a separate change.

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

```text
Illustrative output of radosgw-admin bucket rm --bucket=old-logs --purge-objects
(no output on success; the command returns 0)
```

```text
Illustrative output of ceph orch rm rgw.myrgw
Removed service rgw.myrgw
```

## 11. Validation

```bash
BUCKET=old-logs
RGW_UID=johndoe
radosgw-admin bucket stats --bucket="$BUCKET"         # expect an error: no such bucket
radosgw-admin user info --uid="$RGW_UID"              # expect an error for a removed user
ceph orch ls rgw
ceph -s
```

For level A, the service is absent from `ceph orch ls`. For level C, `radosgw-admin zone list` no longer shows the zone.

## 12. Rollback

- **Level A:** re-apply the saved spec: `ceph orch apply -i <saved spec file>`.
- **Level B:** no rollback without a backup. Restore the bucket into a new bucket from backup, and recreate the user with the
  same keys only from a secret store the owner controls.
- **Level C:** no rollback once the zone is deleted. Rebuilding a zone is a multisite project, not a rollback.

## 13. Escalation

- A client reports unexpected errors after step 1: restore the spec, and check load balancer and DNS entries.
- A bucket deletion stops partway: stop, do not run it again with `--bypass-gc` without approval, and check the index.
- Zone owners disagree at any point: stop at once.

## 14. Post-operation checks

- Remove the user and bucket from the inventory and from client configuration.
- Watch the garbage collector and the pool usage for a day, using the monitoring pages.
- Run [cluster-health.sh](../../../scripts/cluster-health.sh) and [pool-inventory.sh](../../../scripts/pool-inventory.sh).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/radosgw/admin/>
- <https://docs.ceph.com/en/umbrella/radosgw/multisite/>
- <https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/index/#removing-a-service>
