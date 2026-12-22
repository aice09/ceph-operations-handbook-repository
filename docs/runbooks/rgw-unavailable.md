---
title: "Object Gateway unavailable"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Object Gateway unavailable

## Impact and data-loss risk

S3 and Swift requests fail or hang. The gateways are stateless; buckets and objects are in RADOS. Risk of loss: none, unless
somebody deletes pools or zones while trying to repair.

## Decision tree

```mermaid
flowchart TD
  A[S3 errors] --> B{Direct request to one RGW works?}
  B -- yes --> C[Load balancer, VIP, DNS, TLS]
  B -- refused --> D[Daemon down: restart, read its log]
  B -- hangs --> E{PGs inactive or OSDs full?}
  E -- yes --> F[Fix RADOS]
  E -- no --> G[Slow index: resharding, large omap]
  B -- 403 --> H{All users?}
  H -- one user --> I[User key, policy, clock]
  H -- all --> J[RGW cephx key or zone config]
  B -- 503 SlowDown --> K[Too many concurrent requests]
```

## Diagnosis

```bash
RGW=ceph-rgw-01:8080
curl -sS -o /dev/null -w '%{http_code}\n' http://$RGW/
curl -sS -o /dev/null -w '%{http_code}\n' http://$RGW/swift/healthcheck
ceph orch ps --daemon-type rgw
ceph health detail
radosgw-admin sync status
```

In the lab a running gateway answered 200. A stopped one gave:

`Lab output (19.2.3)`

```text
curl: (7) Failed to connect to 127.0.0.1 port 8040 after 0 ms: Couldn't connect to server
```

> Two weak signals, both seen in the lab. Seconds after the gateway stopped, `ceph -s` still said `rgw: 1 daemon active` with
> `HEALTH_OK`. And with all cluster I/O paused, an anonymous request to `/` still returned 200. A load-balancer check on `/` does not
> prove that storage works. Monitor with a real PUT and GET of a small object.

## Remediation

1. **Daemon down.** `ceph orch restart rgw.SERVICE`, or on the host `cephadm unit --name rgw.X restart`. If it exits at once, read
   `cephadm logs --name rgw.X`. `failed to fetch mon config` with `handle_auth_bad_method` means a missing or wrong key:
   [authentication failure](auth-failure.md).
2. **Port or certificate.** `ss -ltnp | grep radosgw`, and
   `openssl s_client -connect ceph-rgw-01:443 -servername s3.example.com </dev/null`.
3. **Pools.** The gateway needs `.rgw.root` and the zone pools. Check them:

```bash
ceph osd pool ls | grep rgw
radosgw-admin zone get
radosgw-admin period get
```

4. **Ingress.** `ceph orch ls ingress`, and test each backend directly.
5. **Buckets that hang.** `LARGE_OMAP_OBJECTS`, or a reshard in progress:

```bash
BUCKET=example-bucket
radosgw-admin bucket stats --bucket=$BUCKET
radosgw-admin bucket limit check
radosgw-admin reshard list
```

6. **Clock.** Signatures fail when client and gateway differ by more than 15 minutes (`RequestTimeTooSkewed`).
7. **Site down, multisite in place.** Fail over: [disaster recovery planning](disaster-recovery-planning.md#object-storage).

## Validation

```bash
export AWS_ENDPOINT_URL=https://s3.example.com
aws s3 cp /etc/hostname s3://healthcheck/probe
aws s3 cp s3://healthcheck/probe -
```

## Escalation

Escalate when `radosgw-admin` hangs although PGs are active, or when bucket listings lack objects that can still be read by name.

## Official references

- [Troubleshooting](https://docs.ceph.com/en/umbrella/radosgw/troubleshooting/)
- [Multi-Site](https://docs.ceph.com/en/umbrella/radosgw/multisite/)
- [RGW Service](https://docs.ceph.com/en/umbrella/cephadm/services/rgw/)
