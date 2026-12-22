# Change request: TITLE

| Field | Value |
|---|---|
| ID | CHG-YYYY-NNN |
| Requested by / owner | |
| Cluster, FSID | |
| Ceph version (`ceph versions`) | |
| Class (highest of any step) | SAFE / CAUTION / CRITICAL |
| Window (start, end, timezone) | |
| SOP followed | link to `docs/sop/...` |

## What and why

One paragraph: the change, the reason, and what happens if it is not done.

## Impact

| Who | What they notice | For how long |
|---|---|---|
| RBD / VMs | | |
| CephFS clients | | |
| S3 users | | |
| Kubernetes (ceph-csi) | | |

## Go / no-go evidence

Attach output, not a summary. `HEALTH_OK` alone is not enough.

- [ ] `scripts/pre-maintenance-check.sh` result: GO / REVIEW (reasons for each WARN below)
- [ ] `ceph osd ok-to-stop` / `ceph mon ok-to-stop` for everything that will stop
- [ ] PGs `active+clean`; no recovery running
- [ ] Capacity survives the change (`scripts/capacity-report.sh`)
- [ ] Backups of affected data are recent and a restore was tested
- [ ] Rehearsed on a staging cluster (date):

## Plan

| # | Step | Command or SOP section | Expected result | Who |
|---|---|---|---|---|
| 1 | | | | |

## Rollback

What can be undone, how, and the point after which it cannot (for example `require-osd-release`, deleting a pool).

## Approvals

| Role | Name | Decision | Date |
|---|---|---|---|
| Storage owner | | | |
| Application owner(s) | | | |
| Change manager | | | |
