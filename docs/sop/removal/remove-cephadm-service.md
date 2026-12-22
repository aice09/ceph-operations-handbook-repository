---
title: "Remove a cephadm service"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Remove a cephadm service

> **CAUTION** — deletes a service spec and its daemons. Whatever that service provides stops.

## 1. Purpose

Remove a cephadm-managed service (`rgw`, `mds`, `nfs`, `iscsi`, `ingress`, monitoring and so on) with all its daemons.

## 2. Scope

Services as listed by `ceph orch ls`. `mon` and `mgr` cannot be removed, only resized ([MON](remove-mon.md),
[MGR](remove-mgr.md)). Removing an `osd` service does not remove OSDs.

## 3. Applicable versions

All.

## 4. Deployment method

cephadm.

## 5. Prerequisites

A saved export of the spec, and a list of services that depend on this one.

| Service | Depends on it | What is lost |
|---|---|---|
| `mds.FS` | CephFS, and NFS on CephFS | File system offline; data kept |
| `rgw.*` | S3/Swift, NFS on RGW, multisite peers | Endpoint; data kept |
| `nfs.*` | NFS clients. Use `ceph nfs cluster rm`, which also removes its ingress | Export service; data kept |
| `ingress.*` | Everything behind the virtual IP | The virtual IP |
| `prometheus`, `alertmanager`, `grafana` | Dashboards and **alerting** | Metrics history (moved to `removed/`), alerts |
| `crash`, `ceph-exporter`, `node-exporter` | Crash reports, metrics | Visibility |
| `osd.*` | Nothing at once | Automatic OSD creation; OSDs continue as unmanaged |

## 6. Required privileges

`client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Dependent service fails | Medium | Outage of that protocol | Remove front ends (ingress) first and check dependencies |
| Spec cannot be recreated | Low | Longer rollback | Export before removal |
| Alerting is removed silently | Medium | Later failures go unnoticed | Have other alerting in place first |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
SERVICE=rgw.test
ceph orch ls --service_name="$SERVICE"
ceph orch ls --service_name="$SERVICE" --export > "$SERVICE-before.yaml"
ceph orch ps --service_name="$SERVICE"
```

## 9. Procedure

### Step 1 — Trial stop

Clients notice exactly what the removal will do, but it can be undone in seconds:

```bash
SERVICE=rgw.test
ceph orch stop "$SERVICE"
```

`ceph orch stop` acts on all daemons of the service at once. Never use it on an `osd` service of a live cluster.

### Step 2 — Remove

```bash
SERVICE=rgw.test
ceph orch rm "$SERVICE"
```

For NFS:

```bash
NFS_CLUSTER=files
ceph nfs export ls "$NFS_CLUSTER"
ceph nfs cluster rm "$NFS_CLUSTER"
```

For an OSD service, `ceph orch rm` first lists the OSDs that will remain and asks for `--force`. This is safe for the
OSDs. If you want them gone, use [remove-osd](remove-osd.md).

## 10. Expected output

Illustrative output:

```text
Removed service rgw.test
```

A wrong name gives `Invalid service 'rgw.tset'. Use 'ceph orch ls' to list available services.` The daemons vanish from
`ceph orch ps` within a minute or two, because the removal is asynchronous. While it runs, `ceph orch ls` can show the
service as deleting.

## 11. Validation

```bash
SERVICE=rgw.test
ceph orch ls
ceph orch ps --service_name="$SERVICE"
ceph auth ls 2>/dev/null | grep -E '^(client|mds)\.' 
ceph config dump
ceph health detail
```

## 12. Rollback

`ceph orch apply -i rgw.test-before.yaml`. Daemons get new names and keys. Prometheus starts with an empty database
unless you copy the old one back from `/var/lib/ceph/FSID/removed/`.

## 13. Escalation

If daemons do not disappear, check `ceph orch status`, `ceph log last 100 info cephadm`, and whether the host is online.
Do not delete files on the host by hand while the orchestrator still lists the daemon.

## 14. Post-operation checks

Remove leftovers that cephadm does not know about: DNS, certificates, users, pools, firewall rules, scrape targets.

## 15. Official references

- [Service management](https://docs.ceph.com/en/umbrella/cephadm/services/)
- [NFS module](https://docs.ceph.com/en/umbrella/mgr/nfs/)
- [cephadm operations](https://docs.ceph.com/en/umbrella/cephadm/operations/)
