---
title: "Remove an RGW daemon or service"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Remove an RGW daemon or service

> **CAUTION** — removes S3/Swift endpoints. Buckets and objects stay in RADOS.

## 1. Purpose

Take object gateways out of service without failing client requests.

## 2. Scope

Gateway daemons and their load balancer entries. Deleting the zone and its data is in [remove-rgw-zone](remove-rgw-zone.md).

## 3. Applicable versions

All. A stopping gateway finishes running requests for up to `rgw_exit_timeout_secs` (120 s with cephadm) and refuses
new ones, so the load balancer must notice it quickly.

## 4. Deployment method

Path A for cephadm, Path B for package-based clusters.

## 5. Prerequisites

- Remaining gateways can carry the full load.
- You know the endpoints in DNS, load balancers, applications and, for multisite, in the zone and zonegroup.
- At least one remaining gateway runs garbage collection, lifecycle and, for multisite, sync threads.

## 6. Required privileges

`client.admin`; admin access to the load balancer; root on the host for Path B.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Client errors during removal | Medium | Failed or retried requests | Remove from the load balancer first, wait, then stop |
| Last gateway of a zone removed | Low | S3/Swift down; multisite sync stops and falls behind | Keep two or more |
| Multisite endpoint list is stale | Medium | Sync retries against a dead endpoint | Update zone endpoints and commit the period |
| Background work stops | Low | Deleted space is not freed | Keep a gateway with GC and lifecycle threads |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
ceph orch ls rgw
ceph orch ps --daemon-type rgw
ceph orch ls ingress
radosgw-admin sync status
radosgw-admin zonegroup get
curl -sS -o /dev/null -w '%{http_code}\n' http://ceph-rgw-01.example.com:8080/
```

An anonymous request to `/` returns 200 on a healthy gateway.

## 9. Procedure

### Step 1 — Drain at the load balancer

Set the back end to drain and watch its request rate fall to zero. With the cephadm `ingress` service, HAProxy follows
the daemon list of the RGW service, so go to step 2.

### Step 2 — Remove

Path A, shrink the service:

```bash
SERVICE=rgw.main
ceph orch ls rgw --export > rgw-spec-before.yaml
ceph orch apply rgw main --placement="ceph-rgw-01,ceph-rgw-02" --dry-run
```

`ceph orch apply rgw` on the command line builds a new spec. If the current one sets realm, zone, port, SSL or other
fields, edit the exported YAML instead and apply that:

```bash
ceph orch apply -i rgw-spec-new.yaml --dry-run
ceph orch apply -i rgw-spec-new.yaml
```

Path A, remove the whole service. Remove the ingress in front of it first:

```bash
ceph orch rm ingress.rgw.main
ceph orch rm rgw.main
```

Path B, on the gateway host:

```bash
systemctl disable --now "ceph-radosgw@rgw.$(hostname -s)"
```

Then from an admin host:

```bash
RGW=client.rgw.ceph-rgw-03
ceph auth rm "$RGW"
ceph config dump | grep "$RGW" || true
```

### Step 3 — Correct the multisite endpoints, if the zone lists them

```bash
ZONE=us-east
radosgw-admin zone modify --rgw-zone="$ZONE" --endpoints=http://ceph-rgw-01.example.com:8080,http://ceph-rgw-02.example.com:8080
radosgw-admin period update --commit
```

## 10. Expected output

Illustrative output:

```text
Removed service rgw.main
```

cephadm also removes the daemon keys and the `rgw_realm`, `rgw_zone` and `rgw_frontends` settings of the service.
The pools stay: `ceph osd pool ls` is unchanged.

## 11. Validation

```bash
ceph orch ps --daemon-type rgw
ceph -s
radosgw-admin sync status
radosgw-admin bucket list | head
```

`ceph -s` shows the reduced gateway count, and an application can still write and read an object through the public name.

## 12. Rollback

Re-apply `rgw-spec-before.yaml`. No object data was touched.

## 13. Escalation

Rising 5xx rates or sync lag after the change: put the gateway back, then follow
[RGW unavailable](../../runbooks/rgw-unavailable.md).

## 14. Post-operation checks

Remove DNS records, certificates, load balancer back ends, firewall rules and monitoring targets of the old gateway.

## 15. Official references

- [cephadm RGW service](https://docs.ceph.com/en/umbrella/cephadm/services/rgw/)
- [Multisite](https://docs.ceph.com/en/umbrella/radosgw/multisite/)
- [RGW configuration](https://docs.ceph.com/en/umbrella/radosgw/config-ref/)
