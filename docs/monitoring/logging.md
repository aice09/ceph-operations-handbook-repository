---
title: "Logging: daemon logs, the cluster log, audit channel and debug levels"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (options from the 21.2.2 option definitions and log-and-debug docs)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Logging: daemon logs, the cluster log, audit channel and debug levels

> **CAUTION** — raising debug levels increases log volume and can fill a disk and slow daemons. Every debug change below
> has a matching revert step. Set debug levels only on the daemon you are investigating, and revert them the same day.

## Where logs go

| Destination | Option | Default (21.2.2 options) | Notes |
|---|---|---|---|
| Daemon log file | `log_to_file` | true | Per-daemon file under `/var/log/ceph/<fsid>/` on cephadm hosts (**UNVERIFIED** path for cephadm; check the daemon's `ceph orch ps` output). |
| Standard error | `log_to_stderr` | true | Captured by the container runtime. |
| journald | `log_to_journald` | false | Enable only where journald is the collector. |
| Cluster log file | `mon_cluster_log_to_file` | true | Written by the monitors. |
| Cluster log file path | `mon_cluster_log_file` | `default=/var/log/ceph/$cluster.$channel.log cluster=/var/log/ceph/$cluster.log` | Per-channel paths. |
| Cluster log to syslog | `mon_cluster_log_to_syslog` | false | Off by default. |
| Health to cluster log | `mon_health_to_clog` | true | Health changes are written to the cluster log. |

Read the values in your cluster with `ceph config get <who> <option>`, and check what is in effect for one daemon
with `ceph config show <who>`. The cluster log is also available from the monitors:

```bash
ceph log last 50 info cluster
ceph log last 50 info audit
```

`ceph log last <num> <level> <channel>` is documented in [monitoring](https://docs.ceph.com/en/umbrella/rados/operations/monitoring/).

Follow new cluster log entries in real time with the watch flag. Stop it with Ctrl-C:

```bash
ceph -w
ceph -W audit
```

`ceph -W audit` is the audit channel. Audit entries record who ran which command; see
[audit and CVE tracking](../security/audit-and-cve-tracking.md).

## Health and cluster log in practice

```mermaid
flowchart LR
    D[Daemons] -->|clog messages| M[Monitors]
    M --> CL[Cluster log channel]
    M --> AU[Audit channel]
    CL -->|ceph -w| Op[Operator]
    AU -->|ceph -W audit| Op
    CL -->|mon_cluster_log_file| F[Files on mon hosts]
```

## Centralised logs

cephadm can deploy Loki and Alloy for centralised logs (`loki` and `alloy` services). The upstream monitoring page
describes them. Check the service names with `ceph orch ls` before you deploy them.

**UNVERIFIED** — the exact `ceph orch apply` commands for `loki` and `alloy` in your release. Confirm on a test cluster.

## Debug levels

Daemon debug levels are set with the config database. The upstream example uses `debug_osd` with a log level and a
gather level written as `N/M`:

```bash
ceph config set osd.0 debug_osd 10/10
```

Revert the change by removing the setting, not by writing the old value. Removing the setting puts the daemon back
on the default:

```bash
ceph config rm osd.0 debug_osd
ceph config help debug_osd
```

`ceph config help <option>` shows the option's default and description. Use it before you choose a level.

Some daemons accept the same change at runtime through `ceph tell`. Use this only on a single daemon:

```bash
ceph tell osd.0 config set debug_osd 0/5
```

**STOP — CONFIRM** — before you raise a debug level on a production daemon, confirm three things with the owner:
the disk has room for the log volume (check `df -h /var/log`), the daemon is the one under investigation, and
someone will revert the setting. Do not set `debug_*` on all daemons at once.

## Log hygiene

- Rotate and cap logs. Ceph does not remove the cluster log for you on every host; check logrotate or the host's
  equivalent for `/var/log/ceph`.
- Keep the audit channel. It is the record of configuration and authentication changes.
- Never paste secrets into a log, a ticket, or a chat. Logs can contain keys and config values, so redact before you share.

## Related

- [Metrics guide](metrics-guide.md), [alerts](alerts.md) (`CephDaemonCrash` uses the crash module; see
  [crash module](https://docs.ceph.com/en/umbrella/mgr/crash/)).
- [Config and auth cheatsheet](../cheatsheets/config-and-auth.md).
- [Log and debug troubleshooting](https://docs.ceph.com/en/umbrella/rados/troubleshooting/log-and-debug/).
