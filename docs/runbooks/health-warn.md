---
title: "HEALTH_WARN"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# HEALTH_WARN

## Impact and data-loss risk

A warning means that something needs a person. It does not mean that the service is fine. PGs can be inactive and clients
blocked while the status is only `HEALTH_WARN`. Two of three OSDs down in a three-OSD lab gave exactly that, with a
warning in the status line and blocked I/O underneath. Read the code, not only the color.

Muting a code hides it from the status line. It does not change the cause.

## Decision tree

```mermaid
flowchart TD
  A[HEALTH_WARN] --> B{PG_AVAILABILITY listed}
  B -- yes --> I[Inactive PGs: treat as an outage]
  B -- no --> C{PG_DEGRADED or OSD_DOWN}
  C -- yes --> D{Degraded count falling}
  D -- yes --> W[Wait and watch]
  D -- no --> DG[Degraded recovery]
  C -- no --> E{OSD_NEARFULL or OSD_BACKFILLFULL}
  E -- yes --> N[Nearfull and full]
  E -- no --> F[Look up the code in the table below]
  F --> G{Understood and accepted}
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

`ceph health detail` gives the exact code and the objects behind it. `ceph log last` shows when the code was raised.

## Remediation

| Code | Action |
|---|---|
| `OSDMAP_FLAGS`, `OSD_FLAGS` | A flag such as `noout` was left on. Find who set it, then `ceph osd unset noout`, or `ceph osd unset-group noout osd.12` for named OSDs |
| `PG_NOT_DEEP_SCRUBBED`, `PG_NOT_SCRUBBED` | Scrubs are behind. Check that `noscrub` is not set, let recovery finish, then deep-scrub a few PGs at a time with `ceph pg deep-scrub PGID` |
| `POOL_APP_NOT_ENABLED` | `ceph osd pool application enable POOL rbd`, or `cephfs` or `rgw` for the pool's user |
| `TOO_FEW_OSDS` | Fewer OSDs than the default pool size. If OSDs were removed by mistake, see [accidental OSD removal](accidental-osd-removal.md) |
| `TOO_MANY_PGS`, `POOL_TOO_MANY_PGS` | Read `ceph osd pool autoscale-status` before changing `pg_num` |
| `LARGE_OMAP_OBJECTS` | Usually an RGW bucket index that needs resharding. The pool and object are named in the cluster log |
| `MON_CLOCK_SKEW` | Fix time synchronisation on the named monitor host. See [clock skew](clock-skew.md) |
| `CEPHADM_FAILED_DAEMON` | `ceph orch ps --daemon-type osd`, then `cephadm logs --name DAEMON`, then restart the daemon |
| `CEPHADM_HOST_CHECK_FAILED` | `ceph cephadm check-host HOST`. The usual causes are SSH, time synchronisation and the container engine |
| `CEPHADM_STRAY_DAEMON` | A daemon runs that cephadm did not create. Adopt it or remove it. Do not ignore it |
| `DAEMON_OLD_VERSION` | An upgrade stopped half way. Read `ceph orch upgrade status` |

### MGR_DOWN

No manager is active. Client I/O continues, but PG statistics, `ceph orch`, the dashboard, metrics and the balancer stop.
Commands that the manager answers wait instead of failing.

```bash
ceph mgr stat
systemctl list-units "ceph-*mgr*"
```

Restart the manager unit on its host. If a module keeps crashing the manager, disable that module with
`ceph mgr module disable NAME`. If no manager daemon is left, deploy one as described in the cephadm troubleshooting page.

### RECENT_CRASH

```bash
ceph crash ls-new
ceph crash info ID
ceph crash archive-all
```

Read each new report with `ceph crash info ID` before archiving it. Archiving only hides the warning.

### Mute

```bash
ceph health mute OSDMAP_FLAGS 4h
ceph health unmute OSDMAP_FLAGS
```

Always give a duration. A code can only be muted while it is raised. The mute ends early when the check clears, and
it also ends when the check gets worse, for example when a second OSD goes down. Add `--sticky` only if the mute must
outlast the code clearing.

## Validation

`ceph health detail` no longer lists the code. `ceph pg stat` reports the PGs as `active+clean` once recovery ends.
An application-level test passes.

## Escalation

Escalate when PGs are inactive, when the same warning returns after a fix, or when the fix needs a command marked
CRITICAL in its runbook.

## Official references

- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [Monitoring a Cluster](https://docs.ceph.com/en/umbrella/rados/operations/monitoring/)
- [Troubleshooting cephadm](https://docs.ceph.com/en/umbrella/cephadm/troubleshooting/)
