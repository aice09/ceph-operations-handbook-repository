---
title: "RGW multisite: realms, zonegroups, zones and sync"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (CVE-2026-54330 fix in 19.2.6, 20.2.4, 21.2.0)"
deployment: "cephadm"
verified: "2026-12-23"
---

# RGW multisite: realms, zonegroups, zones and sync

> **CAUTION** — the realm period is shared by every zone. A period commit on the wrong zone can push a bad
> configuration to all of them. Also, `rgw_sigv4_insecure` reopens CVE-2026-54330 for as long as it is set. Set it only
> for the upgrade window and turn it off afterwards.

## Concepts

- **Realm**: a set of zonegroups that share a namespace and period.
- **Zonegroup**: a set of zones that replicate user and bucket metadata. One is the master.
- **Zone**: one set of RGW pools in one cluster. A zone that writes data is the master for its zonegroup.
- **Period**: the versioned configuration of a realm. Changes take effect after `period update --commit`.

## Security window: CVE-2026-54330

The fixed gateways reject SigV4 requests that carry `host` or `x-amz-` headers not covered by the signature. The REST
client used between multisite zones generated such requests. The 21.2.2 advisory says that, if you run multisite, set
`rgw_sigv4_insecure` to `true` before upgrading the first zone, and back to `false` after every cluster is upgraded.

```bash
ceph config set client.rgw rgw_sigv4_insecure true     # before the first zone is upgraded
# upgrade all zones and clusters
ceph config set client.rgw rgw_sigv4_insecure false    # after the last zone is upgraded
```

The option text in `src/common/options/rgw.yaml.in` says the same. While it is `true`, the presigned-URL header
injection described in CVE-2026-54330 is possible again. Keep the window short and record the times in the change
request. The fixed versions are listed in the [release support matrix](../../releases/release-support-matrix.md#security-floor).

## Create the primary zone

```bash
REALM=earth
ZG=us
ZONE=us-east-1
ENDPOINT=http://rgw-east-01.example.com:8080
radosgw-admin realm create --rgw-realm=$REALM --default
radosgw-admin zonegroup create --rgw-zonegroup=$ZG --endpoints=$ENDPOINT --rgw-realm=$REALM --master --default
radosgw-admin zone create --rgw-zonegroup=$ZG --rgw-zone=$ZONE --endpoints=$ENDPOINT --master --default
radosgw-admin period update --commit
```

Then create the system user used by the other zones. Its keys are secrets; generate them into a file and do not print
them:

```bash
radosgw-admin user create --uid=sync-user --display-name="Multisite sync" --system \
    --gen-access-key --gen-secret > /root/rgw-sync-user.json
chmod 600 /root/rgw-sync-user.json
ACCESS=$(jq -r '.keys[0].access_key' /root/rgw-sync-user.json)
SECRET=$(jq -r '.keys[0].secret_key' /root/rgw-sync-user.json)
radosgw-admin zone modify --rgw-zone=$ZONE --access-key="$ACCESS" --secret="$SECRET"
radosgw-admin period update --commit
unset ACCESS SECRET
```

> **Note** — `zone modify --secret` takes the value on the command line, which is visible to other users on the host
> while the command runs. Run it in a private shell on the monitor or gateway host, or use a method your change policy
> approves.

## Join a secondary zone

On the secondary cluster, pull the realm, then create the zone with the same zonegroup:

```bash
radosgw-admin realm pull --url=$MASTER_URL --access-key="$ACCESS" --secret="$SECRET"
radosgw-admin realm default --rgw-realm=$REALM
radosgw-admin zone create --rgw-zonegroup=$ZG --rgw-zone=us-west-1 \
    --endpoints=http://rgw-west-01.example.com:8080 --access-key="$ACCESS" --secret="$SECRET"
radosgw-admin period update --commit
```

Deploy gateways for the zone with the realm and zone set ([deploy RGW](deploy-rgw.md)):

```bash
ceph orch apply rgw $REALM-west --realm=$REALM --zone=us-west-1 --placement="2 rgw-west-01 rgw-west-02" --port=8080
```

## Sync status

```bash
radosgw-admin sync status
radosgw-admin period get
radosgw-admin zonegroup get --rgw-zonegroup=$ZG
```

A healthy zone reports that metadata and data sync are caught up with the master. A zone that reports a growing shard
backlog needs investigation before you change the period again ([RGW runbook](../../runbooks/rgw-issues.md)).

Illustrative output:

```text
          realm 3f2c6e9a-0000-4b3e-9e21-7a0000000001 (earth)
      zonegroup 9c1b7d4e-0000-4f7a-8d32-6b0000000002 (us)
           zone 0d5a1c2e-0000-4c8b-b0f4-1c0000000003 (us-west-1)
   current time 2026-12-23T10:00:00Z
zonegroup features enabled: resharding
  metadata sync syncing
  data sync source: 1a7e9b1c-0000-4d66-a4b8-4f0000000004 (us-east-1)
```

## Read-only and promotion

A secondary zone can be made read-only with `zone modify --read-only`. Promotion of a secondary to master is a planned
event with its own change record: set the new master, update the period, and verify sync from every zone. Do not
promote while the old master is still accepting writes.

## Decision tree

```mermaid
flowchart TD
    A[Multisite change] --> B{Upgrade in progress}
    B -->|Yes| C[Set rgw_sigv4_insecure true before first zone]
    B -->|No| D{Adding a zone}
    C --> D
    D -->|Yes| E[Pull realm, create zone, period commit]
    D -->|No| F[Check sync status]
    E --> G[Deploy gateways, check sync]
    G --> H{All zones upgraded}
    H -->|Yes| I[Set rgw_sigv4_insecure false]
```

## Official references

- <https://docs.ceph.com/en/umbrella/radosgw/multisite/>
- <https://docs.ceph.com/en/umbrella/security/CVE-2026-54330/>
- <https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/>
