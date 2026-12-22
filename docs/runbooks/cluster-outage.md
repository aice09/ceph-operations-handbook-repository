---
title: "Total cluster outage"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Total cluster outage

## Impact and data-loss risk

No client can do I/O. The data is almost always intact, because Ceph stops rather than serve data it cannot vouch for.
Loss happens during hasty recovery: a forced change, a deleted PG, or a second failure caused by a restart storm.

Assign one incident lead, one person who runs the commands, and one person who writes the log with times.

## Decision tree

```mermaid
flowchart TD
  A[All services down] --> B{Power, network, DNS and NTP fine}
  B -- no --> C[Power failure or network partition]
  B -- yes --> D{Monitor quorum}
  D -- no --> E[Monitor quorum loss]
  D -- yes --> F{Pause or full flags set}
  F -- pause --> G[Unset the pause flag]
  F -- full --> H[Nearfull and full]
  F -- no --> I{OSDs up}
  I -- no --> J[Multiple OSD failures]
  I -- yes --> K{PGs active}
  K -- no --> L[Inactive PGs]
  K -- yes --> M[CephFS, RGW and authentication]
```

## Diagnosis

Work from the bottom layer up. Do not look at a layer before the one below it is healthy.

| Layer | Check | Healthy when |
|---|---|---|
| 1. Site | Power, switches, `chronyc tracking`, DNS | Hosts reach each other on both networks |
| 2. Monitors | `ceph -s --connect-timeout 10` | A majority of monitors is in quorum |
| 3. Manager | `ceph mgr stat` | An active manager is reported |
| 4. Flags | `ceph osd dump \| grep ^flags` | No `pauserd`, `pausewr`, `noup` or `noin` |
| 5. OSDs | `ceph osd stat` | All OSDs are up |
| 6. PGs | `ceph pg stat` | All PGs are active |
| 7. Services | `ceph fs status`, and a client test against RGW | A client write and read pass |

```bash
ceph -s --connect-timeout 10
ceph mgr stat
ceph osd stat
ceph osd dump | grep ^flags
ceph pg dump_stuck inactive
ceph log last 200
ceph orch upgrade status
```

Ask what changed in the last hour: upgrades, key rotation, firewall rules, certificates, configuration changes, or
mass automation. Most total outages start with one of these.

## Remediation

1. Freeze changes. The flags stop data movement while the cause is found:

```bash
ceph osd set noout
ceph osd set norebalance
ceph orch upgrade pause
```

2. If somebody left the cluster paused, for example for a shutdown, unset the pause flag:

```bash
ceph osd unset pause
```

3. Fix the lowest broken layer with its runbook, then check the next layer up.
4. If all daemons fail alike after a change, undo that change first. OSDs that assert at start after an upgrade point to a
   software problem. Destroy nothing. Get the backtrace with `ceph crash info ID`.
5. Bring clients back in groups. A thousand clients that reconnect at once can cause the next outage.
6. Remove the flags once the cluster is healthy:

```bash
ceph osd unset norebalance
ceph osd unset noout
```

If the site itself is lost, or the repair will take longer than the recovery time objective, decide early whether to fail over.
See [disaster recovery planning](disaster-recovery-planning.md) and [total site loss](total-site-loss.md).

## Validation

```bash
ceph -s
ceph osd dump | grep ^flags
ceph pg stat
ceph fs status
```

Test each service with a real write and read, and ask the application owners to confirm.

## Escalation

Escalate at once. Total outages are never handled alone. Give the support team the output of the diagnosis block, the
log of the monitor leader and the timeline.

## Official references

- [Troubleshooting Monitors](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Troubleshooting cephadm](https://docs.ceph.com/en/umbrella/cephadm/troubleshooting/)
