---
title: "Clock skew (MON_CLOCK_SKEW)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Clock skew (MON_CLOCK_SKEW)

> **CAUTION** — this runbook restarts time daemons and can step a clock. It does not change Ceph data. Do not raise the
> skew threshold to hide the warning.

## Impact and data-loss risk

Monitors use time to run Paxos. When monitor clocks differ by more than `mon_clock_drift_allowed` (default `0.05`
seconds in the 21.2.2 option table), the cluster raises `MON_CLOCK_SKEW`. Large skew makes elections and quorum unstable,
and it can cause authentication failures, because CephX tickets are time-based. Data is not lost by skew on its own, but
skew during a monitor failure makes that failure harder to recover from.

## Decision tree

```mermaid
flowchart TD
  A[MON_CLOCK_SKEW raised] --> B[Read the skew per monitor]
  B --> C{NTP or chrony synchronised on each monitor host}
  C -- no --> D[Start or fix chrony or ntpd on that host]
  C -- yes --> E{Skew still above the threshold}
  E -- yes --> F[Check the time source and the network path to it]
  E -- no --> G[Wait for the warning to clear]
  D --> V[Validation]
  F --> V
  G --> V
```

## Diagnosis

```bash
ceph health detail | grep MON_CLOCK_SKEW
ceph time-sync-status
```

`ceph time-sync-status` reports the skew each monitor sees. On each monitor host, check the time daemon:

```bash
chronyc tracking
chronyc sources -v
timedatectl status
```

Use `ntpq -p` instead if the host runs the legacy `ntpd`.

## Remediation

### R1 — Synchronise each monitor host

The troubleshooting guide recommends `chrony` or `ntpd`, with `iburst`, several peers, and internal NTP servers that
sync from external pools. Fix the daemon on the host that is out of sync:

```bash
systemctl restart chronyd
chronyc makestep
```

Run `chronyc makestep` only on a monitor that is clearly out of step, and during a quiet window, because it steps the clock.

### R2 — Fix the time source

If the hosts agree with each other but not with the time source, check the path to the NTP servers and the servers
themselves. Virtual machines are a common cause: the guide advises against VM-virtualised clocks for steady timekeeping.

### R3 — Do not change the threshold

`mon_clock_drift_allowed` exists for measurement, not for silencing the warning. Changing it hides a real problem.

## Validation

```bash
ceph time-sync-status                 # skew within the threshold on every monitor
ceph health detail | grep MON_CLOCK_SKEW   # nothing
chronyc tracking                      # on each monitor host: small offset
```

## Escalation

- Skew returns within a day after both hosts are synced: the time source or the network is unstable.
- Skew appears together with monitor elections or authentication failures: go to [mon quorum loss](mon-quorum-loss.md) or
  [auth failure](auth-failure.md).

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/>
