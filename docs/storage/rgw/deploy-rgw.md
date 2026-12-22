---
title: "Deploy RGW with cephadm"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Deploy RGW with cephadm

> **CAUTION** — applying a new RGW service starts daemons on the chosen hosts and binds their ports. An existing port
> conflict stops the new daemon, and a bad placement can leave a zone with no gateway. Apply with `--dry-run` first.

## Applicable versions

All three series use `ceph orch apply rgw`. The gateway settings are kept in the monitor configuration database, not
in `ceph.conf`, so the daemons start with defaults until the settings are set.

## Pre-checks

```bash
ceph orch ls rgw
ceph orch host ls
ss -ltn | grep -E ':(80|443|8000|8080)\b' || echo "ports free on this host"
```

Run the port check on each target host through your normal remote shell. A port already in use on any target host is a
blocker.

## Deploy a simple service

Two daemons, placed on named hosts, on the default port:

```bash
ceph orch apply rgw foo --placement="2 rgw-host-01 rgw-host-02" --dry-run
ceph orch apply rgw foo --placement="2 rgw-host-01 rgw-host-02"
ceph orch ls rgw --refresh
```

With no placement, cephadm chooses hosts. Always set placement explicitly in production so that the hosts are the ones
you monitor and load-balance.

## Designated gateways with labels

```bash
ceph orch host label add rgw-host-01 rgw
ceph orch host label add rgw-host-02 rgw
ceph orch apply rgw foo --placement='label:rgw count-per-host:2' --port=8000
```

`count-per-host:2` runs two daemons on each labelled host, on consecutive ports starting at 8000.

## Service specification

The same service as a YAML spec, which can be stored in version control:

```yaml
service_type: rgw
service_id: foo
placement:
  label: rgw
  count_per_host: 2
networks:
- 10.10.10.0/24
spec:
  rgw_frontend_port: 8000
```

```bash
RGW_SPEC=/root/rgw-foo.yaml
ceph orch apply -i $RGW_SPEC --dry-run
ceph orch apply -i $RGW_SPEC
```

`networks` binds the daemons to one subnet. The frontend port key is `rgw_frontend_port`, as in the upstream example.

## Realm and zone

For a multisite zone, pass the realm and zone to `ceph orch apply rgw`:

```bash
ceph orch apply rgw foo --realm=earth --zone=us-east-1 --placement="2 rgw-host-01 rgw-host-02" --port=8080
```

Create the realm, zonegroup and zone first ([multisite](multisite.md)).

## Gateway options

Set frontend options in the configuration database for the `client.rgw` section, or pass them in the spec. Options
that change behaviour across all gateways belong in `client.rgw`:

```bash
ceph config set client.rgw rgw_dns_name rgw.example.com
ceph config get client.rgw rgw_dns_name
```

`rgw_dns_name` is defined in `src/common/options/rgw.yaml.in` (21.2.2). It is used for virtual-hosted-style bucket names.

## Verify

```bash
ceph orch ps --daemon-type rgw
curl -sS -o /dev/null -w '%{http_code}\n' http://rgw-host-01:8000/
```

> **UNVERIFIED** — the HTTP status and body of an anonymous request to the root on 21.2.2. Confirm on a lab gateway before using the check as a gate.

## Decision tree

```mermaid
flowchart TD
    A[Deploy RGW] --> B{Multisite zone}
    B -->|Yes| C[Create realm and zone first]
    B -->|No| D[Single zone spec]
    C --> E[Apply with realm and zone]
    D --> F[Apply with label or host placement]
    E --> G[Check orch ps and HTTP response]
    F --> G
```

## Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/rgw/>
- <https://docs.ceph.com/en/umbrella/radosgw/config-ref/>
- <https://docs.ceph.com/en/umbrella/mgr/orchestrator/>
