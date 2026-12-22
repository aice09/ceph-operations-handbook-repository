---
title: "Manager failure (MGR_DOWN, MGR_MODULE_ERROR, MGR_MODULE_DEPENDENCY)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Manager failure (MGR_DOWN, MGR_MODULE_ERROR, MGR_MODULE_DEPENDENCY)

> **CAUTION** — a manager failover is non-disruptive to I/O, but it stops metrics, the dashboard, the orchestrator and
> the balancer until a manager is active. Restart a manager only after the other managers are confirmed on standby.

## Impact and data-loss risk

Client I/O does not depend on the manager. Without an active manager, `ceph orch` commands fail, metrics stop, the
balancer and autoscaler stop making changes, and cephadm cannot deploy or repair daemons. There is no direct data risk;
the risk is that a fault in the orchestrator or a module goes unnoticed while the cluster changes.

## Decision tree

```mermaid
flowchart TD
  A[MGR_DOWN or module error] --> B{An active manager exists}
  B -- no --> C[Check each manager daemon]
  C --> D{Daemon running}
  D -- no --> E[Start the manager daemon on its host with cephadm unit]
  D -- yes --> F[Read the manager log]
  B -- yes --> G{MGR_MODULE_ERROR}
  G -- yes --> H[Disable or restart the failing module]
  G -- no --> I{MGR_MODULE_DEPENDENCY}
  I -- yes --> J[Install the missing Python dependency on the manager image]
  E --> V[Validation]
  F --> V
  H --> V
  J --> V
```

## Diagnosis

```bash
ceph health detail
ceph mgr stat
ceph mgr module ls
cephadm ls | grep -E '"name"|"fsid"'          # on each manager host, as root
```

Read the manager's log on its host:

```bash
cephadm logs --fsid $CEPH_FSID --name mgr.ceph-mon-01.abcdef
```

Replace the daemon name with the one that `cephadm ls` lists on that host. Module errors name the module in
`ceph health detail`; the message gives the Python exception.

## Remediation

### R1 — No active manager

Restart a standby manager on its own host, one at a time (`cephadm unit` runs `systemctl <command>` for the daemon):

```bash
cephadm unit --fsid $CEPH_FSID --name mgr.ceph-mon-01.abcdef restart
ceph mgr stat
```

If the active manager is stuck, fail it over (this makes a standby active; it does not stop the cluster):

```bash
ceph mgr fail
```

### R2 — Module error

Read the exception in `ceph health detail`. Disable the module while you fix its configuration, then enable it again:

```bash
MODULE=balancer
ceph mgr module disable $MODULE
ceph mgr module enable $MODULE
```

Some modules keep their state in the config database. Check the module's own settings before re-enabling it.

### R3 — Missing dependency

`MGR_MODULE_DEPENDENCY` means a module needs a Python package that the manager image does not have. Install it through a
new manager image, not by hand in the running container. Pin the image as the upgrade SOP describes.

## Validation

```bash
ceph mgr stat                                  # an active manager with the expected name
ceph orch ps --daemon-type mgr                 # all managers running (once an active manager exists)
ceph health detail | grep -E "MGR_"            # nothing
ceph orch ls                                   # the orchestrator answers
```

## Escalation

- No manager can be started, or the failover repeats.
- A module error returns after the module is re-enabled.
- An upgrade left managers on mixed images: go to [upgrade failure recovery](../sop/upgrades/upgrade-failure-recovery.md).

## Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/mgr/index/>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
