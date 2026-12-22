---
title: "Upgrade failure recovery"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Upgrade failure recovery

> **CRITICAL** — the cluster runs mixed versions. A wrong move here can take down more daemons than the failure did.

## 1. Purpose

Get a stuck, interrupted or failed upgrade moving again, or into a safe holding state.

## 2. Scope

Failures during [cephadm](cephadm-upgrade.md) and [package-based](package-based-upgrade.md) upgrades. Failures that are
not about the upgrade belong to the [runbooks](../../runbooks/README.md).

## 3. Applicable versions

Any supported source and target.

## 4. Deployment method

cephadm and package-based; steps are marked.

## 5. Prerequisites

The state saved in the [pre-upgrade checks](pre-upgrade-checks.md), and the exact old and new image names.

## 6. Required privileges

`client.admin`, root on affected hosts.

## 7. Risk assessment

A mixed-version cluster is supported for the duration of an upgrade. It is safe to **pause and think**.

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Restarting more daemons to "fix" it | High | Inactive PGs | Pause first; `ok-to-stop` before each action |
| Reverting a daemon whose store was converted | Medium | Daemon will not start | Only managers may go back (step 5) |
| Destroying a failed OSD too early | Medium | Data loss if redundancy is already reduced | Gate in step 6 |

## 8. Pre-operation health checks

```bash
ceph orch upgrade pause                    # cephadm. Packages: stop working on hosts
ceph health detail
ceph versions
ceph orch upgrade status
ceph pg stat
```

If PGs are inactive, clients are blocked **now**: go to [inactive PGs](../../runbooks/inactive-pgs.md) first.

## 9. Procedure

```mermaid
flowchart TD
  A[Pause] --> B{PGs inactive?}
  B -- yes --> R[Inactive PGs runbook]
  B -- no --> C{UPGRADE_ code raised?}
  C -- yes --> D[Step 1 table]
  C -- no --> E{ceph orch answers?}
  E -- no --> F[Step 2: orchestrator]
  E -- yes --> G{One daemon failing?}
  G -- mgr or mon --> H[Step 3 and 5]
  G -- OSD --> I[Step 4]
  D --> J[Resume]
  F --> J
  H --> J
  I --> J
```

### Step 1 — Read the code

| Code | Meaning | Action |
|---|---|---|
| `UPGRADE_NO_STANDBY_MGR` | Only one manager | `ceph orch apply mgr 2`, wait, resume |
| `UPGRADE_FAILED_PULL` | A host cannot pull the image | Test the pull on that host: name, registry, login, proxy, disk space |
| `UPGRADE_OFFLINE_HOST` | A host is unreachable | Fix SSH or the host, `ceph cephadm check-host HOST`, resume |
| `UPGRADE_REDEPLOY_DAEMON` | A daemon could not be redeployed | Detail names it. Read its log (step 3) |
| `UPGRADE_KEY_ROTATION` | Rotating a daemon's CephX key failed | Check monitors all run the new version, then resume |
| `UPGRADE_BAD_TARGET_VERSION` | Target refused: jump too big, or a downgrade | [Decision matrix](decision-matrix.md) |
| `UPGRADE_INCOMPATIBLE_HOST_CPU` | Host below x86-64-v3 for Umbrella | Replace or drain that host. Do not disable the check with official images |
| `UPGRADE_OSD_NO_VERSION` | An OSD does not report a version | Usually a down OSD. Fix it first |
| `UPGRADE_EXCEPTION` | Unexpected error in cephadm | `ceph log last 50 debug cephadm`; report upstream |

After fixing the cause:

```bash
ceph orch upgrade resume
ceph -W cephadm
```

### Step 2 — Orchestrator does not answer (cephadm)

`Error ENOENT: Module not found`, or a status that never changes, usually means the cephadm module crashed.

```bash
ceph mgr module ls | head -40
ceph crash ls-new
ceph mgr fail                              # standby takes over; client I/O is not affected
ceph orch upgrade status
```

The upgrade state is stored in the monitors, so the new active manager continues where the last one stopped. The same
is true after a power cut or reboot: check status, then resume.

### Step 3 — A daemon does not start

On its host:

```bash
sudo cephadm ls | jq -r '.[] | [.name,.state,.version] | @tsv'
sudo cephadm logs --name osd.12 -- -n 200  # packages: journalctl -u ceph-osd@12 -n 200
```

| Log shows | Likely cause |
|---|---|
| `Illegal instruction`, exit code 132 | CPU too old for the image |
| Authentication errors, unknown key type | A pre-20.2.4 Tentacle daemon reading keys made by 19.2.6+. Change the target to the latest patch: `upgrade stop`, then `upgrade start` with the right image |
| `require_osd_release` in the monitor log | Skipped a release. The OSD's data is intact; return to a supported version |
| Assertion or backtrace | Bug. Keep the log and `ceph crash info ID`; search the tracker before doing anything else |

### Step 4 — OSDs crash after the upgrade

Stop at the first one. Do not let the upgrade reach the next failure domain.

```bash
ceph osd set noout                         # avoid a rebalance while you investigate
ceph osd tree down
ceph pg dump_stuck undersized
```

If all PGs are still active, you have time: gather logs and open an upstream report.

### Step 5 — Return managers to the old image

Only when **no monitor** has been upgraded. Managers keep no on-disk state that blocks this; monitors do.

```bash
OLD=quay.io/ceph/ceph:v19.2.8
ceph orch upgrade stop
ceph mon versions                          # must show only the old version
ceph orch ps --daemon-type mgr
ceph orch daemon redeploy mgr.ceph-mon-02.abcdef --image $OLD      # each standby first
ceph mgr fail
ceph orch daemon redeploy mgr.ceph-mon-01.ghijkl --image $OLD      # then the former active
ceph config set mgr container_image $OLD
```

### Step 6 — Rebuild one OSD that cannot be repaired

> **STOP — CONFIRM**
>
> - [ ] All PGs are `active+clean` or at least active with enough copies **without** this OSD.
> - [ ] `ceph osd safe-to-destroy` says it is safe.
> - [ ] The crash logs are saved.
> - [ ] The same crash is not expected on other OSDs. If it is, stop: rebuilding one by one will not help.

```bash
ceph osd safe-to-destroy 12
```

Then follow [recreate an OSD](../osd/recreate-osd.md).

## 10. Expected output

Illustrative output:

```text
HEALTH_WARN Upgrade: failed to pull target image
[WRN] UPGRADE_FAILED_PULL: Upgrade: failed to pull target image
```

## 11. Validation

`ceph orch upgrade status` progresses again, the code is gone from `ceph health detail`, and PGs are active. Then finish
the upgrade and run [post-upgrade validation](post-upgrade-validation.md).

## 12. Rollback

Managers only (step 5). For everything else, forward is the only direction: see
[downgrade limitations](downgrade-limitations.md).

## 13. Escalation

Escalate at once if monitors cannot form a quorum, if OSDs crash on more than one host, or if data looks inconsistent.
Collect evidence with [`scripts/collect-incident.sh`](../../../scripts/collect-incident.sh) before restarting anything
else.

## 14. Post-operation checks

```bash
ceph osd unset noout
ceph versions
```

Write a [postmortem](../../../templates/postmortem.md), and add the missed gate to your pre-upgrade checks.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/upgrade/>
- <https://docs.ceph.com/en/umbrella/cephadm/troubleshooting/>
- <https://docs.ceph.com/en/latest/releases/tentacle/>
