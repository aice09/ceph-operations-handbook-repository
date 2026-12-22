---
title: "HEALTH_WARN"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# HEALTH_WARN

## Impact and data-loss risk

A warning means that something needs a person, not that service is fine. PGs can be inactive, and clients stuck, while the
status is only `HEALTH_WARN`: the lab showed exactly that with two of three OSDs down.

## Decision tree

```mermaid
flowchart TD
  A[HEALTH_WARN] --> B{PG_AVAILABILITY listed?}
  B -- yes --> I[inactive-pgs: treat as an outage]
  B -- no --> C{PG_DEGRADED or OSD_DOWN?}
  C -- yes --> D{Degraded count falling?}
  D -- yes --> W[Wait and watch]
  D -- no --> DG[degraded-pgs]
  C -- no --> E{OSD_NEARFULL?}
  E -- yes --> N[nearfull]
  E -- no --> F[Look the code up below]
  F --> G{Understood and accepted?}
  G -- yes --> M[Mute with an expiry]
  G -- no --> X[Escalate]
```

## Diagnosis

```bash
ceph health detail
ceph -s
ceph osd dump | grep ^flags
ceph crash ls-new
ceph log last 50
```

## Remediation

| Code | Action |
|---|---|
| `OSDMAP_FLAGS`, `OSD_FLAGS` | A flag such as `noout` was left on. Find its owner, then `ceph osd unset noout` or `ceph osd unset-group noout osd.12` |
| `PG_NOT_DEEP_SCRUBBED`, `PG_NOT_SCRUBBED` | Scrubs are behind. Check that `noscrub` is off, let recovery finish, then `ceph pg deep-scrub PGID` for a few PGs at a time |
| `POOL_APP_NOT_ENABLED` | `ceph osd pool application enable POOL rbd` (or `cephfs`, `rgw`) |
| `TOO_FEW_OSDS` | Fewer OSDs than the default pool size. In production it means OSDs were purged: [accidental removal](accidental-osd-removal.md) |
| `TOO_MANY_PGS`, `POOL_TOO_MANY_PGS` | Check `ceph osd pool autoscale-status` |
| `LARGE_OMAP_OBJECTS` | Usually an RGW bucket index that needs resharding; the pool and object are in the cluster log |
| `MON_CLOCK_SKEW` | Fix chrony on the named host; see [monitor quorum loss](mon-quorum-loss.md) |
| `CEPHADM_FAILED_DAEMON` | `ceph orch ps --daemon-type osd`, `cephadm logs --name DAEMON`, then restart it |
| `CEPHADM_HOST_CHECK_FAILED` | `ceph cephadm check-host HOST`: SSH, time sync, container engine |
| `CEPHADM_STRAY_DAEMON` | A daemon runs that cephadm did not create. Adopt or remove it; do not ignore it |
| `DAEMON_OLD_VERSION` | An upgrade stopped half way: `ceph orch upgrade status` |

### MGR_DOWN

No active manager. Client I/O continues, but PG statistics, `ceph orch`, the dashboard, metrics and the balancer stop.
Commands answered by the manager hang instead of failing:

With the manager stopped, the lab reported `MGR_DOWN: no active mgr` after about 35 seconds. `ceph osd tree` still worked, because the monitor
answers it. `ceph pg dump` and `ceph orch ls` hung until interrupted.

```bash
ceph mgr stat
systemctl list-units "ceph-*mgr*"
```

Restart the unit on its host. If a module keeps crashing the manager, disable it: `ceph mgr module disable NAME`. If no
manager daemon is left, deploy one by hand as described in the upstream cephadm troubleshooting page.

### RECENT_CRASH

```bash
ceph crash ls-new
ceph crash archive-all
```

Read each new report with `ceph crash info ID` **before** archiving. Archiving only hides the warning.

### Mute

```bash
ceph health mute OSDMAP_FLAGS 4h
ceph health unmute OSDMAP_FLAGS
```

Always give a duration. A code can only be muted while it is raised. The mute ends early when the check clears (unless you
add `--sticky`) or gets worse, for example when a second OSD goes down.

## Validation

`ceph health detail` no longer lists the code, `ceph pg stat` says all PGs are `active+clean`, and an application-level test
passes.

## Escalation

Escalate when PGs are inactive, when the same warning returns after a fix, or when you would need a command marked CRITICAL.

## Official references

- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [Monitoring a Cluster](https://docs.ceph.com/en/umbrella/rados/operations/monitoring/)
- [Troubleshooting](https://docs.ceph.com/en/umbrella/cephadm/troubleshooting/)
