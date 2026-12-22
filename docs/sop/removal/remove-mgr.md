---
title: "Remove a MGR"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Remove a MGR

> **CAUTION** — removes a manager. If it is the active one, the dashboard, metrics and orchestrator pause during failover.

## 1. Purpose

Remove a manager daemon while a standby stays available.

## 2. Scope

One MGR of several. Failing over or restarting is in [MON and MGR maintenance](../lifecycle/mon-mgr-maintenance.md).

## 3. Applicable versions

All.

## 4. Deployment method

Path A for cephadm, Path B for package-based clusters.

## 5. Prerequisites

At least one other MGR in standby. Know who uses the dashboard and the Prometheus endpoint of this host by address.

## 6. Required privileges

`client.admin`; root on the host for Path B.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| No MGR left | Low | Client I/O continues, but `ceph orch`, metrics, balancer, PG statistics and `safe-to-destroy` stop working | Keep two or more |
| cephadm needs a MGR to manage itself | Low | The orchestrator cannot repair the problem | Never remove the last MGR |
| Dashboard URL changes | Medium | Bookmarks and monitoring break | Use a load balancer or `mgmt-gateway` |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
ceph mgr stat
ceph mgr services
ceph orch ps --daemon-type mgr
```

`num_standby` must be at least 1.

## 9. Procedure

### Step 1 — Make another MGR active

```bash
ceph mgr fail
sleep 15
ceph mgr stat
```

### Path A — cephadm

```bash
ceph orch ls mgr --export > mgr-spec-before.yaml
ceph orch apply mgr --placement="ceph-mon-01,ceph-mon-02"
```

`ceph orch rm mgr` is refused: the `mon` and `mgr` services cannot be removed, only resized.

### Path B — package-based

On the MGR host:

```bash
systemctl disable --now "ceph-mgr@$(hostname -s)"
```

From an admin host:

```bash
MGR=ceph-mon-03
ceph auth rm "mgr.$MGR"
ceph config dump | grep "mgr.$MGR" || true
```

Then delete `/var/lib/ceph/mgr/ceph-NAME` on the old host. It holds only a keyring.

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

## 11. Validation

```bash
ceph mgr stat
ceph mgr module ls
ceph -s
```

`available` is `true`, there is still a standby, and `MGR_MODULE_ERROR` is absent. In the lab both MGRs shared one IP,
so the new active MGR raised `Module 'dashboard' has failed: Timeout('Port 8130 not free on 0.0.0.0.')`. Expect the
same when two MGRs run on one host.

## 12. Rollback

Re-apply the saved spec, or deploy a new MGR. No data is lost: MGR state lives in the MONs.

## 13. Escalation

If no MGR becomes active within a few minutes (`MGR_DOWN`), read `ceph log last 50 info cluster` and the MGR journal,
and follow [HEALTH_WARN](../../runbooks/health-warn.md).

## 14. Post-operation checks

- Prometheus still scrapes the active MGR, and the Grafana panels have no gap.
- Update firewall rules, dashboard bookmarks and API clients.

## 15. Official references

- [ceph-mgr administrator's guide](https://docs.ceph.com/en/umbrella/mgr/administrator/)
- [cephadm MGR service](https://docs.ceph.com/en/umbrella/cephadm/services/mgr/)
