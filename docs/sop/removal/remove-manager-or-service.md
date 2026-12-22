---
title: "Remove a manager or service"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Remove a manager or service

> **CAUTION** — removing a service deletes its daemons and its service spec. Clients of that service (RGW, NFS, MDS,
> dashboards, ingress) lose access at once. The spec can be re-applied, so most of this is recoverable, but only if the
> spec was saved first. Removing the last manager, or any monitor, is refused unless forced, and must not be forced.

## 1. Purpose

Stop and remove the daemons of one orchestrator service (for example an RGW realm, an NFS export service, an MDS service
for a file system that is no longer used, or a standby manager), or remove one daemon that should not come back.

## 2. Scope

This page covers cephadm-managed services and single daemons. It does not cover:

- removing a whole CephFS file system, its pools or its data: use [remove CephFS](remove-cephfs.md);
- removing RGW zones, realms, users or buckets: use [remove RGW](remove-rgw.md);
- removing OSDs: use [remove an OSD](remove-osd.md). The `orch daemon rm` refusal for OSD daemons is the same guard.

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/pybind/mgr/orchestrator/module.py` (`orch rm`, `orch daemon rm`, `orch ls --export`,
`orch apply`) and `src/pybind/mgr/cephadm/module.py` (`service_action`, `daemon_action`). The procedure is in
`doc/cephadm/services/index.rst`.

> **UNVERIFIED** — the `unmanaged` spec field and the service names of Squid and Tentacle. Check `ceph orch ls` output
> on the target cluster.

## 4. Deployment method

cephadm only.

## 5. Prerequisites

- The spec of the service is saved to a file (step 1). Without it the service cannot be recreated with the same settings.
- The clients of the service are known and have been told. For RGW, see [RGW removal](remove-rgw.md).
- At least two managers remain after the change, if a manager is being removed. The orchestrator rejects the removal of the
  `mgr` and `mon` services without `--force`.
- For a manager, the removed daemon is not the active one. Fail over first with `ceph mgr fail` when needed.

## 6. Required privileges

`client.admin` in `cephadm shell` on a host with the `_admin` label.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| cephadm redeploys the daemon after `daemon rm` | High, for a managed service | The removal has no effect | Remove the service or set the spec to `unmanaged` first |
| Clients lose a service they still use | Medium | Application errors | Notify owners; check `ceph orch ls` and client inventories |
| The spec is lost with `orch rm` | Low | Long rebuild of settings | Export the spec first (step 1) |
| The last manager is removed | Low | No orchestrator, dashboard or module commands | Keep two managers; refuse without `--force` |
| The `--force` flag is used on a monitor or OSD daemon | Low | Quorum or data loss | Do not use `--force` on `mon` or `osd` daemons here |

## 8. Pre-operation health checks

```bash
SERVICE=rgw.myrgw
ceph orch ls
ceph orch ls --service_name "$SERVICE" --export
ceph orch ps --service_name "$SERVICE"
ceph mgr stat
ceph -s
```

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The spec was exported to a file, and the file was checked: `ceph orch ls --service_name SERVICE --export`.
> - [ ] Every client of the service has been identified and notified, with the planned time.
> - [ ] For a manager, at least two managers remain after the change and the one to remove is not active.
> - [ ] `ceph -s` shows no unexpected `HEALTH_WARN` or `HEALTH_ERR` that is not already in the change record.
> - [ ] The service name was checked against `ceph orch ls`, not typed from memory.
> - [ ] The rollback is understood: re-apply the saved spec.

### Step 1 — Save the spec

```bash
SERVICE=rgw.myrgw
ceph orch ls --service_name "$SERVICE" --export > "/root/spec-${SERVICE}-$(date +%Y%m%d).yaml"
```

Keep the file with the change record. The `--service_name` option is the filter; the first positional argument of
`orch ls` is the service type, so the full service name given positionally would match nothing and give an empty backup.
The spec may embed a certificate or key; check it before you store it outside the cluster.

### Step 2 — Stop placement (managed service)

To stop cephadm recreating daemons while you work, mark the service unmanaged. Keep the spec; only the flag changes.

```bash
SERVICE=rgw.myrgw
ceph orch ls --service_name "$SERVICE" --export > "/root/spec-${SERVICE}-unmanaged.yaml"
# edit the copy: add  unmanaged: true  at the top level of the spec, then:
ceph orch apply -i "/root/spec-${SERVICE}-unmanaged.yaml"
```

### Step 3 — Remove the service

```bash
SERVICE=rgw.myrgw
ceph orch rm "$SERVICE"
```

`orch rm` removes the service spec and all of its daemons. The orchestrator refuses `mgr` and `mon` without `--force`.
Do not add `--force` for those two services.

### Step 3b — Remove one daemon only

```bash
DAEMON=mds.cephfs-old.host2.abcdef
ceph orch daemon rm "$DAEMON"
```

For a managed service, cephadm deploys a replacement after a few seconds, unless step 2 set the service to unmanaged.
The orchestrator refuses `daemon rm` for `osd`, `mon` and `prometheus` daemons without `--force`; this page does not use
that flag.

### Step 4 — Confirm the service is gone

```bash
SERVICE=rgw.myrgw
ceph orch ls --service_name "$SERVICE"
ceph orch ps --service_name "$SERVICE"
```

Both commands must return no entries for the service.

## 10. Expected output

Lab output (19.2.3), two MGRs, `x` active:

```text
$ ceph mgr fail
$ ceph mgr stat
{
    "epoch": 15,
    "available": true,
    "active_name": "y",
    "num_standby": 0
}
```

```text
Illustrative output of ceph orch rm rgw.myrgw
Removed service rgw.myrgw
```

```text
Illustrative output of ceph orch rm mon
Error EINVAL: The mon and mgr services cannot be removed
```

The second line is the orchestrator's refusal, shaped after `src/pybind/mgr/orchestrator/module.py`.

## 11. Validation

```bash
ceph orch ls
ceph orch ps
ceph -s
ceph health detail
```

The service is absent from `ceph orch ls`. Its ports no longer listen on the hosts. Clients see the expected error, not a
hang.

## 12. Rollback

- **After step 2 (unmanaged only):** set the spec back to managed with `ceph orch apply -i` on the saved file, and
  remove `unmanaged: true`.
- **After step 3:** re-apply the saved spec: `ceph orch apply -i /root/spec-<service>-<date>.yaml`. The daemons are
  recreated. Any data the service held (for example RGW buckets in pools) is untouched by this removal and is still there.
- **After step 3b:** a managed daemon returns on its own. An unmanaged one needs `ceph orch daemon add`.

## 13. Escalation

- The service does not disappear after `orch rm`: check `ceph orch ps` for daemons still running and the cephadm log
  (`ceph -W cephadm`).
- A manager removal leaves no active manager: restore one with `ceph orch daemon add mgr <host>` and check
  `ceph mgr stat`.
- A client reports errors that were not expected: re-apply the saved spec and inform the owner.

## 14. Post-operation checks

- Update the service inventory and the DNS or load balancer entries that pointed at the service.
- Remove the spec file from the change record after the retention period.
- Run [cluster-health.sh](../../../scripts/cluster-health.sh).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/index/#removing-a-service>
- <https://docs.ceph.com/en/umbrella/cephadm/services/index/#removing-a-daemon-from-a-host-manually>
- <https://docs.ceph.com/en/umbrella/cephadm/services/index/#disabling-automatic-deployment-of-daemons>
- <https://docs.ceph.com/en/umbrella/mgr/orchestrator/>
