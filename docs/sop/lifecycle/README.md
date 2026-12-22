---
title: "Lifecycle operations"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Lifecycle operations

Routine work on a running cluster: taking hosts out of service, rebooting, restarting daemons, changing configuration,
adding capacity, renewing certificates, and the checks that run every day and every week. Work that deletes anything is in
[removal](../removal/README.md).

> **CAUTION** — none of these procedures is authorised by `HEALTH_OK` alone. Check `ok-to-stop`, redundancy, capacity and
> the clients of the affected pools before each one, using the [pre-maintenance check](../../../scripts/pre-maintenance-check.sh).

```mermaid
flowchart TD
  A[Planned change] --> B{What changes}
  B -- one host, short task --> C[Host maintenance mode]
  B -- many hosts --> D[Rolling reboot]
  B -- one daemon --> E[Restart daemons]
  B -- options --> F[Configuration changes]
  B -- capacity --> G[Scale out]
  B -- certificates --> H[Certificate renewal]
  C --> I[Pre-maintenance check]
  D --> I
  E --> I
  G --> I
  I -- no-go --> J[Fix the gap first]
  I -- go --> K[Run the change in its window]
  K --> L[Post-maintenance check]
  M[Every day and week] --> N[Daily and weekly checks]
```

| Order | Page | Class | Use it for |
|---|---|---|---|
| 1 | [Host maintenance mode](host-maintenance-mode.md) | CAUTION | One host down for a short planned task (cephadm) |
| 2 | [Rolling reboot](rolling-reboot.md) | CAUTION | Reboot every host in turn with scoped `noout` |
| 3 | [Restart daemons](restart-daemons.md) | CAUTION | One daemon, or one service, with `ceph orch` or systemd |
| 4 | [Central configuration changes](configuration-changes.md) | CAUTION | `ceph config`, legacy file assimilation, `config-key` rules |
| 5 | [Scale out](scale-out.md) | CAUTION | Add hosts and OSDs, throttle the backfill |
| 6 | [Certificate renewal](certificate-renewal.md) | CAUTION | cephadm certmgr, dashboard and RGW certificates |
| 7 | [Daily and weekly checks](daily-weekly-checks.md) | SAFE | Read-only scripts on a schedule |
| 8 | [Shut down the whole cluster](cluster-shutdown.md) | CRITICAL | Planned stop of every daemon, in order |
| 9 | [Start the whole cluster](cluster-startup.md) | CAUTION | Bring a planned shutdown back, then open to clients |
| 10 | [Recover after a power failure](power-failure-recovery.md) | CAUTION | Uncontrolled stop: count disks before any repair |
| 11 | [Recover after a network failure](network-failure-recovery.md) | CAUTION | Hosts that lost contact, flapping OSDs |
| 12 | [MDS maintenance](mds-maintenance.md) | CAUTION | Restart MDS daemons, take one file system down |
| 13 | [RGW maintenance](rgw-maintenance.md) | CAUTION | Restart gateways without client errors |

Related: [OSD flags and weights](../osd/osd-flags-and-weights.md) for the individual `noout` and `norebalance` flags,
[upgrades](../upgrades/README.md) for changing Ceph versions, and the [runbooks index](../../runbooks/README.md) when a
check fails.
