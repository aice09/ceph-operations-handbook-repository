---
title: "Restart Ceph daemons"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Restart Ceph daemons

> **CAUTION** — a restart stops one daemon and starts it again. An OSD restart makes its PGs degraded for as long as it is
> down. A restart of a whole service restarts every daemon of that service at once, which the upstream documentation
> warns against for OSDs.

## 1. Purpose

Restart one daemon, or one service, to pick up a configuration change that needs a restart, to clear a stuck daemon, or
to load a new image or certificate.

## 2. Scope

This page covers restarting daemons with the orchestrator and with systemd. It does not cover:

- a host reboot: see [rolling reboot](rolling-reboot.md);
- redeploying a daemon with a new image: see the [upgrade](../upgrades/cephadm-upgrade.md) section;
- a daemon that must be removed: see [removal](../removal/README.md).

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/pybind/mgr/orchestrator/module.py` (`orch` service actions `start`, `stop`, `restart`,
`redeploy`, `reconfig`; `orch daemon` actions `start`, `stop`, `restart`, `reconfig`, and `orch daemon redeploy`), and
`src/pybind/mgr/cephadm/module.py` (`daemon_action`, `service_action`), `doc/cephadm/operations.rst` (systemd unit names and
the OSD restart warning), `doc/rados/operations/operating.rst` (package unit names).

> **UNVERIFIED** — the unit names for `ceph-mgr@` and `ceph-mds@` on package-based clusters are not written in the checked
> documentation. Check `systemctl list-units 'ceph-*'` on the host.

## 4. Deployment method

cephadm for the orchestrator commands. systemd names are given for both cephadm and package-based clusters.

## 5. Prerequisites

- The daemon's role is known from `ceph orch ps` (cephadm) or `ceph osd tree` and `ceph mon stat` (package-based).
- For an OSD, `ceph osd ok-to-stop <id>` passes. For a monitor, quorum survives the stop.
- The restart is needed: the option requires a restart, or the daemon is stuck. Check with `ceph config help <option>`.

## 6. Required privileges

`client.admin` for `ceph orch`. Root on the host for `systemctl` and `cephadm unit`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| OSD restart with another OSD in the same failure domain | Medium | Inactive PGs | `ok-to-stop` first; one OSD at a time |
| Monitor restart without quorum margin | Low | Cluster stall | Quorum check before the restart |
| Service-wide restart of OSDs | Medium | Data unavailable | Do not restart the OSD service; restart daemons one by one |
| Restart with `--force` skips the check | Low | Data unavailability | Do not use `--force` for OSD or mon in this SOP |
| Stop without start | Low | Daemon stays down | Follow with start or check `ceph orch ps` |

## 8. Pre-operation health checks

```bash
DAEMON=osd.12
ceph orch ps --daemon_type osd | head -5
ceph orch ps | grep "$DAEMON"
ceph osd ok-to-stop 12
ceph pg stat
```

`ok-to-stop` returns success only when the restart is safe. `ceph pg stat` should show `active+clean`.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The daemon name was read from `ceph orch ps`, not typed from memory.
> - [ ] For an OSD: `ceph osd ok-to-stop` succeeds, and no other daemon in its failure domain is down.
> - [ ] For a monitor: `ceph quorum_status` lists every monitor, and the restart leaves a majority.
> - [ ] The reason for the restart is in the change record.
> - [ ] The restart is one daemon at a time. A service-wide restart is approved separately.

### Step 1 — Restart one daemon with the orchestrator

```bash
DAEMON=osd.12
ceph orch daemon restart "$DAEMON"
```

Without `--force`, cephadm runs the ok-to-stop check for the daemon before it restarts it, and refuses if the check fails.
The message lists the reasons. `--force` bypasses that check; do not use it for OSDs or monitors in this SOP.

### Step 2 — Restart with systemd (cephadm host, when the orchestrator is unavailable)

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
DAEMON=osd.12
ssh ceph-osd-01 sudo systemctl restart "ceph-${FSID}@${DAEMON}.service"
```

When the orchestrator does not answer, use `cephadm unit` on the host, which runs the same unit operation:

```bash
DAEMON=osd.12
ssh ceph-osd-01 sudo cephadm unit --name "$DAEMON" restart
```

Use `cephadm unit` only when the orchestrator is down. It skips the ok-to-stop check that `ceph orch daemon restart` makes.

### Step 3 — Restart a package-based daemon

```bash
OSD_ID=12
ssh ceph-osd-01 sudo systemctl restart "ceph-osd@${OSD_ID}"
```

Monitor and gateway units are named `ceph-mon@<name>` and `ceph-radosgw@<name>`, as in the documentation.

### Step 4 — Restart a whole service (approved separately)

```bash
SERVICE=rgw.myrgw
ceph orch restart "$SERVICE"
```

The restart is applied to every daemon of the service. Do not use this for `osd.<service>` (the upstream documentation
warns that parallel OSD restarts can cause data unavailability). For OSDs, restart one at a time with step 1.

### Step 5 — Wait and check

Wait for the daemon to report `running` in `ceph orch ps`, then run section 11.

## 10. Expected output

```text
Illustrative output of ceph orch daemon restart osd.12
Scheduled to restart osd.12 on host 'ceph-osd-01'
```

```text
Illustrative output of ceph orch ps --daemon_type osd after the restart
NAME    HOST         PORTS  STATUS          REFRESHED  AGE  VERSION
osd.12  ceph-osd-01         running (2m)    1m ago     3M   21.2.2
```

## 11. Validation

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
ceph orch ps | grep osd.12
ceph osd tree | grep "osd.12"
ceph -s
ceph pg stat
journalctl -u "ceph-${FSID}@osd.12.service" --since "-10min" | tail -20
```

The daemon is `running` and `up`, and `ceph pg stat` returns to `active+clean`. The journal shows a clean start, with no
repeated crash.

## 12. Rollback

A restart cannot be undone; the daemon comes back on its own. If it does not:

- check `ceph orch ps` for the state and `ceph -W cephadm` for the cephadm log;
- start it with `ceph orch daemon start osd.12`, or with systemd;
- if it keeps failing, leave it stopped with the OSD flags as they are and follow [OSD down](../../runbooks/osd-down.md).

## 13. Escalation

- The daemon stays down after two starts: [OSD down](../../runbooks/osd-down.md) or [mgr failure](../../runbooks/mgr-failure.md).
- PGs go inactive after an OSD restart: [inactive PGs](../../runbooks/inactive-pgs.md).
- The restart was for a stuck mon or quorum change: [monitor quorum loss](../../runbooks/mon-quorum-loss.md).

## 14. Post-operation checks

- Look for any new crash or health warning that appeared after the restart, and record it in the change request.
- Confirm the configuration change took effect with `ceph config show <daemon>`.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/index/>
- <https://docs.ceph.com/en/umbrella/rados/operations/operating/>
