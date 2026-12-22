---
title: "RADOS Gateway issues (500 errors, blocked requests, sync lag)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RADOS Gateway issues (500 errors, blocked requests, sync lag)

> **CAUTION** — restarting a gateway drops its in-flight S3 and Swift requests. Restart one gateway behind the load
> balancer at a time, and check the rest of the zone first.

## Impact and data-loss risk

A gateway failure returns HTTP errors to S3 or Swift clients. Blocked requests usually mean that the RADOS layer under the
gateway is slow, so the fault is often an OSD or PG problem, not the gateway. The Ceph health codes do not have an
RGW-specific code for most gateway faults, so the signals are in the gateway's own status and logs. Multisite sync lag
does not lose data, but it can leave a secondary zone out of date.

## Decision tree

```mermaid
flowchart TD
  A[Client sees 500 or timeouts] --> B{Gateway daemon running}
  B -- no --> C[Start it. Check the log for the start failure]
  B -- yes --> D{Requests blocked in objecter}
  D -- yes --> E[Find the OSD or PG holding them. See slow ops or inactive PGs]
  D -- no --> F{Crash in the log}
  F -- yes --> G[Restart one gateway. Keep the crash log]
  F -- no --> H{Multisite lag}
  H -- yes --> I[Check sync status on the secondary zone]
  H -- no --> J[Check the front end and the load balancer]
  C --> V[Validation]
  E --> V
  G --> V
  I --> V
  J --> V
```

## Diagnosis

```bash
ceph orch ps --daemon-type rgw
ceph health detail
cephadm logs --name rgw.default.ceph-rgw-01.abcdef
```

Replace the daemon name with the one in `ceph orch ps`. The gateway's log shows start failures, crashes and the HTTP
status of recent requests.

To see whether requests are waiting on RADOS, query the gateway's admin socket on its host. The socket path depends on
the deployment; the troubleshooting guide uses `/var/run/ceph/client.rgw`:

```bash
cephadm shell --name rgw.default.ceph-rgw-01.abcdef -- ceph daemon /var/run/ceph/client.rgw objecter_requests
```

A request with an old `last_sent` time is waiting on an OSD. Find the OSD from its placement group:

```bash
ceph pg map 2.d2041a48
```

Then check that OSD as in [slow ops](slow-ops.md).

For a multisite deployment, check sync on the secondary zone:

```bash
radosgw-admin sync status
```

## Remediation

### R1 — Gateway not running

Read the log for the cause (bad configuration, port in use, missing keyring). Fix it, then restart:

```bash
ceph orch daemon restart rgw.default.ceph-rgw-01.abcdef
```

`Lab output (19.2.3)`: a `curl` probe of the gateway's port 8040 on a stopped gateway:

```text
curl: (7) Failed to connect to 127.0.0.1 port 8040 after 0 ms: Couldn't connect to server
```

The troubleshooting guide notes a stale admin socket from a different user can stop the daemon from starting. Remove the
stale socket on the host only after you confirm no gateway runs with it.

### R2 — Blocked requests

The gateway is waiting on RADOS. Fix the OSD or PG first. Do not restart the gateway to clear blocked requests. If the
gateway itself is stuck and the OSDs are healthy, restart one gateway after `ok-to-stop` on the load balancer side.

### R3 — Crash

Keep the crash report and the core file if one was written, then restart the gateway. Repeated crashes need a fix from the
release notes or a support request; do not change gateway settings to work around them without a test.

```bash
ceph crash ls-new
```

### R4 — Multisite sync lag

Check which zone and shard is behind in `radosgw-admin sync status`. A lagging sync usually recovers when the
upstream zone's load drops. Do not delete or re-create the zone to clear lag; the multisite SOP covers zone changes.

### R5 — Front end

If the gateway is healthy and the errors come from the front end (proxy or load balancer), check its logs and backends.
A 405 or a rejected request from an S3 client can be a client or a proxy configuration issue, not a Ceph fault.

## Validation

```bash
ceph orch ps --daemon-type rgw         # running
ceph health detail                     # no new codes from RGW-related OSD or PG faults
radosgw-admin sync status              # multisite: zones in sync
```

Make one S3 or Swift request from a test client to each gateway behind the balancer.

## Escalation

- Repeated crashes or gateways that will not start after a configuration check.
- Blocked requests that trace to an OSD or PG under [inactive PGs](inactive-pgs.md).
- Sync lag that grows instead of shrinking.

## Official references

- <https://docs.ceph.com/en/umbrella/radosgw/troubleshooting/>
- <https://docs.ceph.com/en/umbrella/radosgw/multisite/>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
