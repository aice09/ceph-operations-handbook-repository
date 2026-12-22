---
title: "Daily and weekly operational checks"
doc_type: sop
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Daily and weekly operational checks

> **SAFE** — every script in this list is read-only: it sets no flags, changes no configuration and removes nothing.
> A green result does not authorise maintenance. Maintenance needs its own go / no-go check (see
> [pre-maintenance check](../../../scripts/pre-maintenance-check.sh)).

## 1. Purpose

Run the same short set of checks at a fixed time, every day and every week, so that problems show up as trends before
they become incidents: near-full OSDs, PGs that never return to `active+clean`, failing disks, expiring certificates and
growing crash lists.

## 2. Scope

This page is the schedule and the list of checks. It does not change anything on the cluster. Each check's failure has a
runbook or an SOP linked from section 9.

## 3. Applicable versions

The scripts call `ceph` read-only commands (`ceph -s`, `ceph health detail`, `ceph osd tree`, `ceph pg stat`,
`ceph orch ps`, `ceph config dump`) through the helpers in `scripts/lib.sh`. The command names were checked against the
Umbrella 21.2.2 command tables, which are the basis of the `tests/check_ceph_commands.py` checks. The `ceph orch` checks
apply only to cephadm clusters.

> **UNVERIFIED** — the JSON fields the scripts read on Squid and Tentacle clusters, and the exact output of each check.
> Run each script once on a test cluster of the release in use before a timer is trusted.

## 4. Deployment method

Any. The scripts are in `scripts/` of this repository. Run them from an admin host with the `ceph` client and a keyring for
`client.admin` or a read-only key (see section 6).

## 5. Prerequisites

- The admin host has `ceph`, `jq` and `timeout`; `scripts/lib.sh` checks for them and the script exits 3 if one is missing.
- The admin host can reach the monitors. `CEPH_TIMEOUT` sets how long a script waits (default 15 seconds).
- A log location exists. Set `LOG_FILE` to append each run's log lines to a file.
- The results go to the people on call. Set the destination in the change record, not in the scripts.

## 6. Required privileges

Use a dedicated key with read-only capabilities for the timer. This page does not list the exact capability strings: grant only what the `ceph` commands in the scripts need, and check the failure mode on a test cluster. Do not use `client.admin` in a timer if a read-only key is available.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A check hides a real problem by exiting 0 | Low | Missed warning | Read the output, not only the exit code, weekly |
| A timer runs during maintenance and floods alerts | Medium | Alert fatigue | Silence the destination during windows; keep the log |
| Credentials in the timer script | Low | Key exposure | Read the key from a file with restricted permissions |
| `collect-incident.sh` output shared outside | Medium | Host names and addresses leave the site | Read the note in the script header before sharing |

## 8. Pre-operation health checks

```bash
cd /opt/ceph-operations-handbook
bash scripts/cluster-health.sh; echo "exit $?"
```

The first run should be done by hand, to see the output before the timer is set up.

## 9. Procedure

> **SAFE** — nothing here changes the cluster. Read the output, act on what it says, and use the linked page for the action.

### Step 1 — Daily checks (every morning)

| Script | Looks at | Exit codes | Acts on |
|---|---|---|---|
| `scripts/cluster-health.sh` | status, health checks, quorum, OSD and PG counts, flags, recent crashes | 0 healthy, 1 warnings, 2 critical, 3 cannot check | [cluster health runbooks](../../runbooks/README.md) |
| `scripts/pg-health.sh` | PG states, stuck and inconsistent PGs, recovery progress | 0 clean, 1 moving data, 2 inactive, inconsistent or unfound, 3 cannot check | [inactive PGs](../../runbooks/inactive-pgs.md), [inconsistent PGs](../../runbooks/inconsistent-pgs.md) |
| `scripts/osd-inventory.sh` | every OSD: host, state, weights, use and version | 0 all up and in, 1 some down or out, 3 cannot check | [OSD down](../../runbooks/osd-down.md) |

Example timer job, daily at 07:10 (UTC), appending to a log file:

```bash
REPO=/opt/ceph-operations-handbook
LOG=/var/log/ceph-ops/daily.log
export LOG_FILE="$LOG" CEPH_TIMEOUT=30
bash "$REPO/scripts/cluster-health.sh"
bash "$REPO/scripts/pg-health.sh"
bash "$REPO/scripts/osd-inventory.sh"
```

Run the three scripts in order and keep each exit code. A non-zero code from any of them is an item for the on-call operator.

### Step 2 — Weekly checks (every Monday)

| Script | Looks at | Exit codes | Acts on |
|---|---|---|---|
| `scripts/capacity-report.sh` | raw and per-pool capacity, fullest OSDs, imbalance, whether the largest host could fail | 0 fine, 1 nearfull or no room for a host failure, 2 backfillfull or full, 3 cannot check | [nearfull and full](../../runbooks/nearfull-full.md), [capacity planning](../../monitoring/capacity-planning.md) |
| `scripts/osd-diagnostics.sh OSD_ID` | one OSD: daemon, host, disk and network view, run when an alert names an OSD (read-only) | 0 up and fine, 1 something to look at, 2 OSD down, 3 cannot check | [osd diagnostics](../../runbooks/osd-down.md) |
| `scripts/pool-inventory.sh` | pools: redundancy, PGs, rule, use, quota, application, risky settings | 0 nothing risky, 1 warnings, 2 a pool can lose data on one failure, 3 cannot check | [pools and CRUSH](../../storage/pools-and-crush.md) |
| `scripts/disk-inventory.sh` | devices mapped to daemons, with wear and predicted life | 0 done, 1 a device is predicted to fail soon, 3 cannot check | [replace a failed disk](../osd/replace-failed-disk.md), [device health](../osd/device-health.md) |

```bash
REPO=/opt/ceph-operations-handbook
LOG=/var/log/ceph-ops/weekly.log
export LOG_FILE="$LOG" CEPH_TIMEOUT=30
bash "$REPO/scripts/capacity-report.sh"
bash "$REPO/scripts/pool-inventory.sh"
bash "$REPO/scripts/disk-inventory.sh"
```

### Step 3 — Certificates and configuration (weekly, by hand)

These are not scripted in this repository. Check them with the commands below and record the result.

```bash
ceph orch certmgr cert ls --filter-by "status=expiring"
ceph orch certmgr cert check
ceph config dump > "/root/config-dump-weekly-$(date +%Y%m%d).txt"
```

Compare the dump with last week's file. A change that nobody recorded is an item to investigate.

### Step 4 — Around a maintenance window

Before any planned work, run [pre-maintenance-check.sh](../../../scripts/pre-maintenance-check.sh) for the host or OSDs.
After the work, run [post-maintenance-check.sh](../../../scripts/post-maintenance-check.sh), which waits for recovery with
`--wait`:

```bash
bash scripts/post-maintenance-check.sh --wait 600
```

### Step 5 — For an incident

Run [collect-incident.sh](../../../scripts/collect-incident.sh) once, into a directory for the incident. It makes one
archive and does not change the cluster.

## 10. Expected output

```text
Illustrative output of cluster-health.sh
OK    status HEALTH_OK; quorum 3 of 3; 45 OSDs up, 45 in; 256 PGs active+clean
WARN  1 new crash report(s): ceph crash ls-new
```

The exit status is 1 in that case. The line shape is what the script prints; the wording can vary by version.

## 11. Validation

```bash
bash scripts/cluster-health.sh; echo "exit $?"
tail -n 20 /var/log/ceph-ops/daily.log
```

The log has one line per run with the finish status. A run with no log line means the timer did not run.

## 12. Rollback

Nothing to roll back: the checks change nothing. To stop a timer, disable it. Keep the logs.

## 13. Escalation

- A script exits 3 (cannot check) on two runs in a row: the monitors or the keyring are the likely cause. Check
  `ceph -s` by hand, then [mon quorum loss](../../runbooks/mon-quorum-loss.md) if quorum is the problem.
- A script exits 2 (critical): follow the linked runbook at once.
- Warnings repeat for a week without an owner: raise them in the weekly review.

## 14. Post-operation checks

- Review the logs weekly. Archive them with the change records.
- Update the schedule when the cluster changes, for example after adding a host.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/monitoring/>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
- <https://docs.ceph.com/en/umbrella/cephadm/certmgr/>
