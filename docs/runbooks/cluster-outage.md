---
title: "Total cluster outage"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Total cluster outage

## Impact and data-loss risk

No client can do I/O. The data is almost always intact: Ceph stops rather than serve wrong data. Loss happens during hasty recovery.
Assign one incident lead, one person who types, and one who writes the log.

## Decision tree

```mermaid
flowchart TD
  A[All services down] --> B{Power, network, DNS, NTP fine?}
  B -- no --> C[power-failure or network-partition]
  B -- yes --> D{Quorum?}
  D -- no --> E[mon-quorum-loss]
  D -- yes --> F{Flags pause or full?}
  F -- pause --> G[Unset pause]
  F -- full --> H[full-cluster]
  F -- no --> I{OSDs up?}
  I -- no --> J[multiple-osd-failures]
  I -- yes --> K{PGs active?}
  K -- no --> L[inactive-pgs]
  K -- yes --> M[CephFS, RGW, authentication]
```

## Diagnosis

Work from the bottom to the top. Do not look at a layer before the one below is healthy.

| Layer | Check | Healthy when |
|---|---|---|
| 1. Site | Power, switches, `chronyc tracking`, DNS | Hosts reach each other on both networks |
| 2. Monitors | `ceph -s --connect-timeout 10` | A majority is in quorum |
| 3. Manager | `ceph mgr stat` | `available` is true |
| 4. Flags | `ceph osd dump \| grep ^flags` | No `pauserd,pausewr`, `noup` or `noin` |
| 5. OSDs | `ceph osd stat` | All are up |
| 6. PGs | `ceph pg stat` | All are active |
| 7. Services | `ceph fs status`, `curl` to RGW | Client test passes |

```bash
ceph -s --connect-timeout 10
ceph osd stat
ceph osd dump | grep ^flags
ceph pg dump_stuck inactive
ceph log last 200
ceph orch upgrade status
```

What changed in the last hour? Upgrades, key rotation, firewall rules, certificates, configuration, mass automation.

## Remediation

1. Freeze changes:

```bash
ceph osd set noout
ceph osd set norebalance
ceph orch upgrade pause
```

2. If somebody left the cluster paused (`ceph osd set pause`, used for shutdowns):

```bash
ceph osd unset pause
```

3. Fix the lowest broken layer with its runbook, then check the next one.
4. If all daemons fail alike after a change, undo the change. All OSDs asserting at start after an upgrade is a software problem: do not
   destroy anything, and get the backtrace from `ceph crash info ID`.
5. Bring clients back in groups: a thousand clients that reconnect at once can cause the next outage.
6. Remove the flags:

```bash
ceph osd unset norebalance
ceph osd unset noout
```

If the site itself is lost, or the repair will take longer than the RTO, decide early on a
[failover](disaster-recovery-planning.md).

## Validation

```bash
ceph -s
ceph osd dump | grep ^flags
ceph pg stat
ceph fs status
```

Test each service with a real write and read, and ask the application owners to confirm.

## Escalation

Escalate at once: total outages are never handled alone. Give support the output of the diagnosis block, the log of the monitor leader and the
timeline.

## Official references

- [Troubleshooting Monitors](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Troubleshooting](https://docs.ceph.com/en/umbrella/cephadm/troubleshooting/)
