---
title: "RGW multisite"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm; notes for package-based"
verified: "2026-12-22"
---

# RGW multisite

Multisite copies users, buckets and objects between zones. Each zone normally has its own Ceph cluster. Replication is asynchronous: after a disaster, recent objects can be missing.

| Term | Meaning |
|---|---|
| Realm | The whole setup, with one namespace of users and buckets |
| Zonegroup | Zones that hold the same object data |
| Zone | One set of pools and gateways |
| Period | A version of the configuration. Changes work only after `period update --commit` |
| Master zone | Handles all metadata writes: users, bucket creation |

All zones accept object reads and writes (active-active). For the same object written in two zones, the last write wins.

> **Lab scope** — the commands on this page were run on 19.2.3 with two zones and two gateways in **one** cluster. `realm pull`, the `ceph rgw` module and cephadm were not run. A real setup needs two clusters.

## Prepare

- The gateways of each zone reach each other over HTTP(S). Clients can use other endpoints.
- Clocks are synchronised.
- Both clusters run the same Ceph release, except during an upgrade.
- The link carries the whole write rate.

## Convert a single zone to a realm

The objects stay where they are. The gateways need a restart.

1. Create the realm and rename the defaults:

   ```bash
   radosgw-admin realm create --rgw-realm=prod --default
   radosgw-admin zonegroup rename --rgw-zonegroup=default --zonegroup-new-name=eu
   radosgw-admin zone rename --rgw-zone=default --zone-new-name=eu-1 --rgw-zonegroup=eu
   radosgw-admin zonegroup modify --api-name=eu --rgw-zonegroup=eu
   radosgw-admin zonegroup modify --rgw-realm=prod --rgw-zonegroup=eu --endpoints=https://rgw-eu-1.example.com --master --default
   ```

2. Create the system user and give its key to the zone. The files hold secrets:

   ```bash
   umask 077
   radosgw-admin user create --uid=sync --display-name="Multisite sync" --system > sync-user.json
   ACCESS=$(jq -r '.keys[0].access_key' sync-user.json)
   SECRET=$(jq -r '.keys[0].secret_key' sync-user.json)
   radosgw-admin zone modify --rgw-realm=prod --rgw-zonegroup=eu --rgw-zone=eu-1 --endpoints=https://rgw-eu-1.example.com --access-key="$ACCESS" --secret="$SECRET" --master --default
   radosgw-admin period update --commit
   ```

3. Set the zone for the gateways and restart them:

   ```bash
   ceph config set client.rgw rgw_realm prod
   ceph config set client.rgw rgw_zonegroup eu
   ceph config set client.rgw rgw_zone eu-1
   ceph orch restart rgw.main
   ```

   With cephadm, also put `rgw_realm`, `rgw_zonegroup` and `rgw_zone` in the service spec.

Pool names keep the prefix `default.`. That is correct. Do not rename or delete them.

## Add the second zone

Run this on the second cluster:

```bash
radosgw-admin realm pull --url=https://rgw-eu-1.example.com --access-key="$ACCESS" --secret="$SECRET"
radosgw-admin realm default --rgw-realm=prod
radosgw-admin zone create --rgw-zonegroup=eu --rgw-zone=eu-2 --endpoints=https://rgw-eu-2.example.com --access-key="$ACCESS" --secret="$SECRET"
radosgw-admin period update --commit
ceph orch apply rgw main --realm=prod --zonegroup=eu --zone=eu-2 --placement="2 ceph-osd-01 ceph-osd-02"
```

The first full sync can take days. Limit new load during this time.

The mgr module `rgw` does the same with fewer steps: `ceph rgw realm bootstrap` on the first cluster, and `ceph rgw zone create` with the realm token on the second. The token is a secret.

## Check the sync

```bash
radosgw-admin sync status
radosgw-admin bucket sync status --bucket=reports
radosgw-admin sync error list
```

```text
Lab output (19.2.3)
          realm a366d5cb-8d7e-47f7-958b-6e4c622abcf0 (prod)
      zonegroup 910ec6c4-4106-4719-85b3-f1accc2d34df (eu)
           zone 22fc3e8b-c20f-4ddf-ace6-189410f75a6c (eu-2)
  metadata sync syncing
                full sync: 0/64 shards
                incremental sync: 64/64 shards
                metadata is caught up with master
      data sync source: 79d9021d-6ce6-4cbf-8680-588a3df02f3b (eu-1)
                        syncing
                        full sync: 0/128 shards
                        incremental sync: 128/128 shards
                        data is caught up with source
```

| Output | Meaning |
|---|---|
| `metadata sync no sync (zone is master)` | Normal in the master zone |
| `data is behind on N shards` | Normal under load. Look at `oldest incremental change not applied` and alert on its age |
| `N shards are recovering` | Retries. Look at `sync error list` if it stays |
| `failed to retrieve sync info` | The other zone's endpoint or the system key is wrong, or its gateway is down |

In the lab, a new object arrived in the other zone after 4 to 15 seconds. `HeadObject` shows `x-amz-replication-status`: `PENDING` or `COMPLETED` at the source, `REPLICA` at the target.

## Behaviour when the master zone is down

| Request to `eu-2` (19.2.3) | Result |
|---|---|
| Write an object to an existing bucket | Works |
| Create a bucket | `500 InternalError` |

So a short outage of the master needs no failover if applications do not create buckets or users.

## Failover

> **STOP — CONFIRM**
> Promotion loses metadata that did not sync, such as new users and buckets. Confirm that the master cannot return soon, that its gateways are **stopped** (two masters give diverging metadata), and note the last output of `sync status`.

On the second cluster:

```bash
radosgw-admin zone modify --rgw-zone=eu-2 --master --default
radosgw-admin period update --commit
ceph orch restart rgw.main
radosgw-admin sync status
```

If the zone is read-only, add `--read-only=false` to the first command. In the lab, bucket creation worked again after the commit. Then move client DNS to `eu-2`.

## Fail back

1. Start one gateway in the old zone. Pull the current configuration:

   ```bash
   radosgw-admin realm pull --url=https://rgw-eu-2.example.com --access-key="$ACCESS" --secret="$SECRET"
   ```

2. Wait until `radosgw-admin sync status` in `eu-1` reports metadata **and** data as caught up.
3. Promote `eu-1` and restart **all** gateways in both zones:

   ```bash
   radosgw-admin zone modify --rgw-zone=eu-1 --master --default
   radosgw-admin period update --commit
   ceph orch restart rgw.main
   radosgw-admin sync status
   ```

Do not leave out the restart. In the lab, the `eu-1` gateway logged `rgw realm reloader: Frontends paused` after this commit and never answered again. It accepted connections and hung, and it needed a `SIGKILL`. Use a load balancer check that makes an HTTP request, not only a TCP check.

## Limits

- Multisite is not a backup. Deletions replicate too. Use [versioning](policies-versioning-lifecycle.md#versioning) or an [archive zone](https://docs.ceph.com/en/umbrella/radosgw/archive-sync-module/).
- To copy only some buckets, use a [sync policy](https://docs.ceph.com/en/umbrella/radosgw/multisite-sync-policy/).
- To stop one bucket: `radosgw-admin bucket sync disable --bucket=NAME`.
- To remove a zone, follow [Remove an RGW zone](../../sop/removal/remove-rgw-zone.md).

## Official references

- [Multisite](https://docs.ceph.com/en/umbrella/radosgw/multisite/)
- [mgr rgw module](https://docs.ceph.com/en/umbrella/mgr/rgw/), [cephadm RGW service](https://docs.ceph.com/en/umbrella/cephadm/services/rgw/)
