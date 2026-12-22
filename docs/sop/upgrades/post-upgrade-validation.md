---
title: "Post-upgrade validation"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Post-upgrade validation

> **CAUTION** — mostly read-only; writes small test objects to a test pool.

## 1. Purpose

Prove that the upgrade is complete and that clients work, before the window closes.

## 2. Scope

After any upgrade. Key rotation has its [own SOP](cephx-key-migration.md).

## 3. Applicable versions

Squid, Tentacle and Umbrella targets.

## 4. Deployment method

Any.

## 5. Prerequisites

The files saved by the [pre-upgrade checks](pre-upgrade-checks.md); an existing test pool with the `rbd` application.

## 6. Required privileges

`client.admin`, plus one real, restricted client identity per client type.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Declaring success on HEALTH_OK alone | High | Client failures found by users | Do step 3 |
| Test writes land in a production pool | Low | Clutter | Dedicated pool |

## 8. Pre-operation health checks

```bash
ceph orch upgrade status       # cephadm: not in progress
ceph -s
```

## 9. Procedure

### Step 1 — The upgrade is really finished

```bash
ceph versions
ceph osd dump | grep -E 'require_osd_release|^flags'
ceph mon dump | grep min_mon_release
ceph osd pool get noautoscale
```

One version, both floors on the new release, no leftover `noout` or `noautoscale`.

### Step 2 — Services

```bash
ceph orch ls
ceph orch ps | grep -v running
ceph fs status
ceph mgr services
ceph crash ls-new
```

Compare `max_mds`, `allow_standby_replay` and `ceph config dump` with the saved files:

```bash
ceph config dump -f json-pretty | diff config.json - && echo "config unchanged"
```

New defaults are not shown by that diff. For Umbrella, look at them directly:

```bash
ceph config get mon mon_target_pg_per_osd
ceph osd pool autoscale-status
```

### Step 3 — Real client operations

Use the clients' own identities, not `client.admin`.

```bash
POOL=ops-test
rados -p $POOL put probe /etc/hostname && rados -p $POOL get probe - && rados -p $POOL rm probe
rbd create --size 64M $POOL/probe && rbd info $POOL/probe && rbd trash mv $POOL/probe
```

| Client | Prove |
|---|---|
| RBD | A VM or host can map, write, **unmap and map again** |
| CephFS | A **new** mount, not only an existing one |
| RGW | PUT, GET, multipart upload and a presigned PUT, with the SDKs you use |
| Kubernetes | New PVC, attach, expand, snapshot ([workloads](../../kubernetes/ceph-csi/workloads.md)) |
| Mirroring, multisite | `rbd mirror pool status`, `radosgw-admin sync status` |

A new connection is what matters: existing sessions hide key and protocol problems.

### Step 4 — Monitoring

Dashboards show data with the new version, and a test alert arrives.

## 10. Expected output

Lab output (19.2.3):

```text
{
    "ceph version 19.2.3 (c92aebb279828e9c3c1f5d24613efca272649e62) squid (stable)": 3
}
```

## 11. Validation

| Check | Pass |
|---|---|
| Versions | One |
| PGs | All `active+clean` |
| Health | No new warnings, apart from known `AUTH_INSECURE_*` that key migration will clear |
| Clients | Every row of step 3 tested |
| Latency | Within the normal range for the hour ([metrics](../../monitoring/metrics-guide.md)) |

## 12. Rollback

None. See [downgrade limitations](downgrade-limitations.md).

## 13. Escalation

Any client failure: treat it as an incident now, while the people involved are still online.

## 14. Post-operation checks

- After 48 hours: `ceph crash ls-new`, scrub errors, slow ops, latency trend.
- Remove old images from hosts once you are sure that you will not redeploy a manager with them.
- Update your CMDB, runbook versions and client packages.

## 15. Official references

- <https://docs.ceph.com/en/latest/releases/>
- <https://docs.ceph.com/en/umbrella/rados/operations/monitoring/>
