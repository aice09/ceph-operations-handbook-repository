---
title: "RGW maintenance"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# RGW maintenance

> **CAUTION** — restarts object gateways. With a load balancer and draining, clients see no errors; without one they do.

## 1. Purpose

Restart or reconfigure gateways while S3 and Swift stay available.

## 2. Scope

Gateway daemons and their ingress. Outage: [RGW issues](../../runbooks/rgw-issues.md). Removal:
[remove-rgw](../removal/remove-rgw.md).

## 3. Applicable versions

All. A stopping gateway finishes running requests for up to `rgw_exit_timeout_secs` (the cephadm RGW documentation uses 120 s) and
refuses new ones. A change of this value in the service spec takes effect only after a redeploy.

## 4. Deployment method

Orchestrator commands for cephadm; the package-based unit is `ceph-radosgw@rgw.HOST`.

## 5. Prerequisites

Two or more gateways behind a load balancer with health checks, and spare capacity for one missing gateway.

## 6. Required privileges

`client.admin`, and access to the load balancer.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Long uploads are cut | Medium | Clients retry parts | Drain; raise `rgw_exit_timeout_secs` for very large parts |
| The balancer still sends traffic | Medium | Connection errors | Mark the back end as draining first |
| Multisite falls behind | Low | Replication lag | Restart one sync gateway at a time; check `sync status` |
| Bad configuration hits all gateways | Medium | Full S3 outage | Change one daemon, test it, then the others |

## 8. Pre-operation health checks

Run the [pre-maintenance check](../../../scripts/pre-maintenance-check.sh) and confirm `ok-to-stop`, redundancy, capacity and clients. `HEALTH_OK` alone is not enough.

```bash
ceph orch ps --daemon-type rgw
ceph orch ls ingress
radosgw-admin sync status
radosgw-admin reshard list
for H in ceph-rgw-01 ceph-rgw-02; do
  curl -sS -o /dev/null -w "$H %{http_code}\n" "http://$H.example.com:8080/"
done
```

All gateways must answer 200.

## 9. Procedure

### For each gateway

1. Set the back end to drain in the load balancer. Wait until its request rate is zero. With the cephadm `ingress`
   service the HAProxy health check removes a stopped back end.
2. Restart it:

   ```bash
   RGW=rgw.main.ceph-rgw-01.abcdef
   ceph orch daemon restart "$RGW"
   ```

   Package-based, on the host:

   ```bash
   systemctl restart "ceph-radosgw@rgw.$(hostname -s)"
   ```

3. Test the gateway directly, not through the balancer:

   ```bash
   curl -sS -o /dev/null -w '%{http_code}\n' http://ceph-rgw-01.example.com:8080/
   ceph orch ps --daemon-type rgw
   ```

4. Put it back into the balancer, watch the error rate for a few minutes, then take the next one.

### Ingress (HAProxy and keepalived)

Restart the host that does **not** hold the virtual IP first. When the holder restarts, the address moves and open TCP
connections break; clients retry.

```bash
ceph orch ps --daemon-type haproxy
ceph orch ps --daemon-type keepalived
```

Do not use `ceph orch restart rgw.main` on a production service. It handles all daemons of the service without waiting for
your load balancer.

## 10. Expected output

Lab output (19.2.3). An anonymous request to a healthy gateway returns 200 and an empty list:

```text
<?xml version="1.0" encoding="UTF-8"?><ListAllMyBucketsResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Owner><ID>anonymous</ID></Owner><Buckets></Buckets></ListAllMyBucketsResult>
```

In the lab a new gateway process could not start until the old one had ended its shutdown (`failed to lock pidfile …
another process locked it`). `systemd` and cephadm wait for this by themselves.

## 11. Validation

```bash
ceph -s | grep rgw
radosgw-admin sync status
```

The gateway count is back, sync is caught up, and an upload, download and delete through the public name succeed.

## 12. Rollback

Revert the configuration (`ceph config rm client.rgw.main OPTION`, or re-apply the old spec) and restart the changed
gateway. Leave the others alone until it works.

## 13. Escalation

If every gateway fails after a change, the cause is shared: pools, PGs, configuration or period. Go to
[RGW issues](../../runbooks/rgw-issues.md).

## 14. Post-operation checks

Compare 4xx/5xx rates and latency with the day before. Check `radosgw-admin gc list` and lifecycle progress the next day.

## 15. Official references

- [cephadm RGW service: draining on shutdown](https://docs.ceph.com/en/umbrella/cephadm/services/rgw/)
- [RGW configuration](https://docs.ceph.com/en/umbrella/radosgw/config-ref/)
- [Multisite](https://docs.ceph.com/en/umbrella/radosgw/multisite/)
