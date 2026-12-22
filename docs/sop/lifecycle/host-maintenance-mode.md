---
title: "Host maintenance mode"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Host maintenance mode

> **CAUTION** — entering maintenance stops every Ceph daemon on the host. The host's OSDs go down, and the PGs on them
> become degraded until the host returns. Clients see slower I/O or, if the redundancy is lower than planned, blocked I/O.

## 1. Purpose

Take one host out of service for a planned task (a kernel update, a disk swap, a chassis repair) in a controlled way.
Maintenance mode stops the daemons, disables the host's Ceph target so that a reboot does not restart them, and stops
data from moving during the window.

## 2. Scope

This page covers `ceph orch host maintenance enter` and `exit`. It covers a host that comes back. It does not cover:

- a host that is gone for good: use [remove a host](../removal/remove-host.md);
- rebooting several hosts in turn: use [rolling reboot](rolling-reboot.md), which explains the flag scoping;
- stopping the whole cluster: use the cluster-shutdown commands in the operations guide.

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/pybind/mgr/orchestrator/module.py` (`orch host maintenance enter` with `--force` and
`--yes-i-really-mean-it`; `orch host maintenance exit` with `--force` and `--offline`), `src/pybind/mgr/cephadm/module.py`
(`enter_host_maintenance`, `exit_host_maintenance`), and `doc/cephadm/host-management.rst`.

Maintenance mode is a cephadm feature. Package-based clusters use the scoped `noout` procedure in
[rolling reboot](rolling-reboot.md).

> **UNVERIFIED** — the behaviour of the `host-maintenance` cephadm subcommand in Squid 19.2.x and Tentacle 20.2.x. Check
> the release notes before using it there.

## 4. Deployment method

cephadm only.

## 5. Prerequisites

- The host is not the only host with the `_admin` label, and the cluster has more than one host. The orchestrator refuses
  maintenance on a single-node cluster unless the dangerous override is used (not used in this SOP).
- No upgrade is active or paused. The orchestrator refuses maintenance while an upgrade is in progress.
- `ceph orch host ok-to-stop` passes for the host. Its warnings are read and accepted.
- [Pre-maintenance check](../../../scripts/pre-maintenance-check.sh) returns go for the host.
- The planned window is written down with its end time.

## 6. Required privileges

`client.admin` in `cephadm shell`, on a host with the `_admin` label.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Another host fails during the window | Medium | Data unavailable if redundancy is one short | Check `ok-to-stop` and PG redundancy first; keep the window short |
| `noout` not set on the CRUSH node | Low | Data moves during the window | The orchestrator sets it; verify in step 3 |
| Host stays in maintenance after the task | Medium | Reduced capacity, `noout` stays set | Exit is in the change record with its time; check at end of window |
| Reboot re-enables daemons | Low | Confusing state | The target is disabled in maintenance; exit restores it |
| Forced entry on a host with running daemons | Low | Partial stops | Do not use the override flags |

## 8. Pre-operation health checks

```bash
HOST=ceph-osd-04
ceph orch host ls
ceph orch ps "$HOST"
ceph orch host ok-to-stop "$HOST"
ceph osd tree
ceph pg stat
```

`ok-to-stop` must succeed. `ceph pg stat` should show `active+clean` for all PGs; a few degraded PGs from a previous
event is a stop until the owner accepts the extra risk.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph orch host ok-to-stop "$HOST"` succeeded, and its output is in the change record.
> - [ ] `ceph pg stat` shows `active+clean`, or the degraded PGs are explained and accepted.
> - [ ] No upgrade is active or paused (`ceph orch upgrade status`).
> - [ ] The pre-maintenance check returned go for the host.
> - [ ] The window start and end are written in the change record, with the owner of each affected service.
> - [ ] Clients of the pools on this host were told of possible latency.
> - [ ] The exit command is ready to run at the end of the window.

### Step 1 — Enter maintenance

```bash
HOST=ceph-osd-04
ceph orch host maintenance enter "$HOST"
```

What the command does, from `enter_host_maintenance` in the cephadm module:

1. Runs the same daemon checks as `ceph orch host ok-to-stop`. A failed check stops the command. `--force` passes through
   to those checks so that warnings no longer stop it; alerts still do (`doc/cephadm/host-management.rst`).
2. If the host has NVMe-oF gateways, disables them first. The command fails if that cannot be done, unless the override is used.
3. Runs the cephadm `host-maintenance enter` step on the host. That step stops the cluster target and disables it, so a
   reboot does not start the daemons.
4. If the host has OSDs, sets the `noout` group on the CRUSH node named after the host, with
   `ceph osd set-group noout <short host name>`. Only this CRUSH subtree is marked.
5. Records the host status as `maintenance` in the orchestrator inventory and raises a health item while it lasts.

The CRUSH node name is the host's short name (the part before the first dot). If the CRUSH host bucket is named differently,
step 4 fails with a message; set `noout` by hand with the scoped command in [rolling reboot](rolling-reboot.md) and
record it.

### Step 2 — Do the task

Perform the work on the host. Do not start Ceph daemons by hand while the host is in maintenance; the exit step does that.

### Step 3 — Confirm the state during the window

```bash
HOST=ceph-osd-04
ceph orch host ls
ceph health detail | grep -A4 OSD_FLAGS
ceph osd tree
```

`ceph orch host ls` must show the host in maintenance. The `noout` group for the host must show as an `OSD_FLAGS` entry in `ceph health detail`. `ceph health detail` lists an `OSD_FLAGS` entry while a flag is set on a CRUSH node, and the entry goes away when the flag is unset (`doc/rados/operations/health-checks.rst`). If it does not, the window is not protected: stop the task and fix it first.

### Step 4 — Exit maintenance

```bash
HOST=ceph-osd-04
ceph orch host maintenance exit "$HOST"
```

Exit reverses the steps. From `exit_host_maintenance`: it enables and starts the cluster target, re-enables any NVMe-oF
gateways, and unsets `noout` for the host's CRUSH node. It refuses a host that is not in maintenance. It does not run the
ok-to-stop check, so run the checks in section 11 after it.

For a host that is permanently offline and is being removed, `exit` takes `--force` and `--offline`. That is a removal
step and belongs to [remove a host](../removal/remove-host.md).

### Step 5 — Wait for recovery

Wait until PGs return to `active+clean`. Do not end the window while recovery is still moving data across this host's
OSDs; that is a sign that one of the daemons did not return.

## 10. Expected output

```text
Illustrative output of ceph orch host maintenance enter ceph-osd-04
Daemons for Ceph cluster 5c5a50ae-272a-455d-99e9-32c6a013e694 stopped on host ceph-osd-04. Host ceph-osd-04 moved to maintenance mode
```

```text
Illustrative output of ceph orch host maintenance exit ceph-osd-04
Ceph cluster 5c5a50ae-272a-455d-99e9-32c6a013e694 on ceph-osd-04 has exited maintenance mode
```

## 11. Validation

```bash
HOST=ceph-osd-04
ceph orch host ls
ceph orch ps "$HOST"
ceph osd tree | grep -A3 "$HOST"
ceph pg stat
ceph -s
```

The host is listed with no maintenance status. Its daemons are running. `ceph -s` shows no `OSD_*` warning, and the
`noout` group for the host is gone.

## 12. Rollback

- **After step 1, before the task:** `ceph orch host maintenance exit "$HOST"` returns the host at once. Nothing else to undo.
- **If exit fails:** check `ceph orch ps "$HOST"` and `ceph osd tree`. If `noout` still shows, clear it with
  `ceph osd unset-group noout <short host name>` after the daemons are back.
- Maintenance has no data-loss rollback, because it does not remove anything.

## 13. Escalation

- Exit fails or a daemon does not restart: see [restart daemons](restart-daemons.md) and the [OSD down runbook](../../runbooks/osd-down.md).
- A second host is affected during the window: exit the first host if it is safe, and stop the window. Escalate to the
  change owner.
- Recovery does not end after exit: check [degraded recovery](../../runbooks/degraded-recovery.md).

## 14. Post-operation checks

- Record the exit time and the result in the change request.
- Run [post-maintenance-check.sh](../../../scripts/post-maintenance-check.sh) and wait for it to report normal.
- Confirm no `OSD_FLAGS` entry is left for the host: `ceph health detail | grep -A4 OSD_FLAGS`. `ceph health detail` lists an `OSD_FLAGS` entry while a flag is set on a CRUSH node, and the entry goes away when the flag is unset (`doc/rados/operations/health-checks.rst`).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/host-management/#maintenance-mode>
- <https://docs.ceph.com/en/umbrella/mgr/orchestrator/>
- <https://docs.ceph.com/en/umbrella/rados/operations/control/>
