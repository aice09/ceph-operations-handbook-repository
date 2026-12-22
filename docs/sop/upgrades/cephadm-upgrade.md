---
title: "Upgrade a cephadm cluster"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Upgrade a cephadm cluster

> **CAUTION** — restarts every daemon. Clients see short pauses. A completed major upgrade **cannot be undone**.

## 1. Purpose

Move a cephadm cluster to a new container image, for a patch or a major release, without a full outage.

## 2. Scope

Patch, major and staggered upgrades. For packages use [package-based upgrade](package-based-upgrade.md); for Rook follow
the Rook documentation, because Rook owns the image version.

## 3. Applicable versions

To any maintained release on a [supported path](decision-matrix.md). CRUSH-bucket scoping needs Umbrella managers.

## 4. Deployment method

cephadm.

## 5. Prerequisites

- [Pre-upgrade checks](pre-upgrade-checks.md) passed today.
- At least two managers.
- All hosts can pull the image. Pin a full version, never `v20` or `latest`.

## 6. Required privileges

`client.admin`, from a `cephadm shell` or a host with the `_admin` label.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| OSD restarts slow client I/O | High | Latency spikes | Quiet window; staggered upgrade |
| CephFS drops to one active MDS | Certain when `max_mds` > 1 | Metadata slowdown | Quiet window, or `fail_fs` (brief full CephFS outage instead) |
| Host offline halfway | Medium | Upgrade pauses | Fix the host, then resume |
| S3 clients break on stricter SigV4 | Medium | 403 errors | Upgrade RGW last and watch one gateway |
| Regression in the new release | Low | No way back after a major upgrade | Staging run; tested backups |

## 8. Pre-operation health checks

```bash
ceph -s
ceph orch host ls
ceph orch ps | grep -v running
ceph orch upgrade status
```

`HEALTH_OK` is not enough: every gate in the pre-upgrade checks must have passed.

## 9. Procedure

### Step 1 — Set the target

```bash
IMAGE=quay.io/ceph/ceph:v20.2.6
ceph orch upgrade check --image $IMAGE
```

### Step 2 — PG autoscaler

Splitting PGs during an upgrade can add a day on large clusters.

- Umbrella cephadm pauses and resumes the autoscaler itself (`mgr/cephadm/pg_autoscale_during_upgrade`).
- Squid and Tentacle cephadm do not. Pause it by hand:

```bash
ceph osd pool set noautoscale
```

### Step 3 — Choose how CephFS is handled

By default cephadm shrinks each filesystem to one active MDS. On a busy multi-rank filesystem that one MDS may not cope.
The alternative fails the filesystem, upgrades all MDS at once and brings it back: a short full outage of CephFS.

```bash
ceph config set mgr mgr/orchestrator/fail_fs true      # optional
```

### Step 4a — Upgrade everything

```bash
ceph orch upgrade start --image $IMAGE
```

### Step 4b — Or upgrade in stages

Recommended for major upgrades: you can stop and look between stages. The order is enforced: mgr, mon, crash, osd, mds,
rgw, then the rest. Wait for each stage to finish before starting the next.

```bash
ceph orch upgrade start --image $IMAGE --daemon-types mgr
ceph orch upgrade start --image $IMAGE --daemon-types mon,crash
ceph orch upgrade start --image $IMAGE --daemon-types osd --hosts ceph-osd-01    # canary host
ceph orch upgrade start --image $IMAGE --daemon-types osd
ceph orch upgrade start --image $IMAGE --daemon-types mds
ceph orch upgrade start --image $IMAGE --daemon-types rgw --limit 1              # canary gateway
ceph orch upgrade start --image $IMAGE                                           # everything left
```

The last, unrestricted command matters. It upgrades the remaining daemon types and performs the closing steps.

With Umbrella managers, OSDs can go one failure domain at a time:

```bash
ceph orch upgrade start --image $IMAGE --daemon-types osd --crush_bucket_type rack --crush_bucket_name rack-a
```

### Step 5 — Watch

```bash
ceph orch upgrade status
ceph -W cephadm            # live log, Ctrl-C to leave
ceph versions
ceph health detail
```

Pause and resume at any time. `stop` abandons the run but leaves already upgraded daemons on the new version:

```bash
ceph orch upgrade pause
ceph orch upgrade resume
ceph orch upgrade stop
```

### Step 6 — Close out

```bash
ceph osd pool unset noautoscale                        # only if you set it
ceph config rm mgr mgr/orchestrator/fail_fs            # only if you set it
```

What cephadm does for you: sets `require_osd_release` when all OSDs run the new major release, rotates mon, mgr, OSD and
MDS keys to `aes256k`, and sets `auth_service_cipher`. It does **not** rotate client keys. Continue with
[CephX key migration](cephx-key-migration.md), then [validation](post-upgrade-validation.md).

## 10. Expected output

Illustrative output of `ceph orch upgrade status`:

```json
{
  "target_image": "quay.io/ceph/ceph@sha256:0000",
  "in_progress": true,
  "which": "Upgrading all daemon types on all hosts",
  "services_complete": ["mgr", "mon"],
  "progress": "18/45 daemons upgraded",
  "message": "Currently upgrading osd daemons",
  "is_paused": false
}
```

`HEALTH_WARN` with `OSD_DOWN` or `PG_DEGRADED` that comes and goes is normal. cephadm mutes the `AUTH_INSECURE_*`
warnings while it runs.

## 11. Validation

```bash
ceph versions                                   # a single version under "overall"
ceph orch upgrade status                        # in_progress false
ceph osd dump | grep require_osd_release        # the new release
ceph pg stat                                    # all active+clean
```

## 12. Rollback

- **Before any monitor has moved:** stop, then redeploy the managers with the old image
  ([procedure](upgrade-failure-recovery.md#step-5--return-managers-to-the-old-image)).
- **After that, major upgrade:** none. Go forward to a fixed version, or restore into a new cluster. See
  [downgrade limitations](downgrade-limitations.md).

## 13. Escalation

Paused more than 30 minutes with an `UPGRADE_*` code you cannot clear, PGs inactive, or client errors that continue
after a daemon has restarted: run `ceph orch upgrade pause` and go to [failure recovery](upgrade-failure-recovery.md).

## 14. Post-operation checks

- Update `cephadm` and `ceph-common` on hosts to the matching release.
- Compare `ceph config dump` with the copy saved before.
- Watch latency, scrub errors and `ceph crash ls-new` for 48 hours.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/upgrade/>
- <https://docs.ceph.com/en/latest/releases/>
- <https://docs.ceph.com/en/latest/security/CVE-2026-54330/>
