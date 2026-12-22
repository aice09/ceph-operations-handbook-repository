---
title: "Troubleshooting index"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Troubleshooting index

Start from the health code or the symptom, then open the runbook. Every runbook has the same sections: impact and
data-loss risk, a decision tree, diagnosis, remediation, validation, escalation and references.

**Before any runbook:** run `ceph -s` and `ceph health detail`. `HEALTH_OK` does not authorise maintenance, and a
non-OK state does not authorise destructive recovery. Destructive steps sit behind a `STOP — CONFIRM` block in the runbook
that contains them.

## Symptom and health code to runbook

| Symptom or health code | Runbook | Class |
|---|---|---|
| `OSD_DOWN`, `OSD_HOST_DOWN`, `OSD_ROOT_DOWN`, OSD flapping | [OSD down](osd-down.md) | CAUTION |
| `PG_AVAILABILITY`, PGs `peering`, `stale`, `incomplete`, `down`, `inactive` | [Inactive PGs](inactive-pgs.md) | CRITICAL |
| `PG_DEGRADED`, `PG_RECOVERY_FULL`, `PG_BACKFILL_FULL`, `OBJECT_MISPLACED`, slow recovery | [Degraded recovery](degraded-recovery.md) | CAUTION |
| `PG_DAMAGED`, `OSD_SCRUB_ERRORS`, `active+clean+inconsistent` | [Inconsistent PGs](inconsistent-pgs.md) | CAUTION |
| `OBJECT_UNFOUND` | [Unfound objects](unfound-objects.md) | CRITICAL |
| `SLOW_OPS`, `BLUESTORE_SLOW_OP_ALERT`, `BLOCK_DEVICE_STALLED_READ_ALERT`, client latency | [Slow ops](slow-ops.md) | CAUTION |
| `OSD_NEARFULL`, `OSD_BACKFILLFULL`, `OSD_FULL`, `POOL_FULL`, `OSD_OUT_OF_ORDER_FULL` | [Nearfull and full](nearfull-full.md) | CAUTION |
| `MON_DOWN`, no quorum, `mon_status` shows `probing` or `electing` | [Monitor quorum loss](mon-quorum-loss.md) | CAUTION |
| Monitor log shows `Corruption`, monitor will not start, monmap damaged | [Monitor store recovery](mon-store-recovery.md) | CRITICAL |
| `MGR_DOWN`, `MGR_MODULE_ERROR`, `MGR_MODULE_DEPENDENCY` | [Manager failure](mgr-failure.md) | CAUTION |
| `AUTH_BAD_CAPS`, `AUTH_INSECURE_*`, `permission denied`, cannot authenticate | [Authentication failure](auth-failure.md) | CAUTION |
| `MON_CLOCK_SKEW`, elections or tickets failing on time | [Clock skew](clock-skew.md) | CAUTION |
| `MDS_SLOW_REQUEST`, `MDS_TRIM`, `MDS_ALL_DOWN`, `FS_DEGRADED`, `MDS_DAMAGE` | [CephFS and MDS issues](cephfs-mds-issues.md) | CRITICAL |
| RGW 500 errors, blocked requests, `radosgw` crash, multisite sync lag | [RADOS Gateway issues](rgw-issues.md) | CAUTION |
| `DEVICE_HEALTH`, `DEVICE_HEALTH_IN_USE`, `DEVICE_HEALTH_TOOMANY` | [Device health](../sop/osd/device-health.md) (SOP) | CAUTION |
| `BLUEFS_SPILLOVER`, `BLUEFS_LOW_SPACE` | [BlueStore DB and WAL](../sop/osd/bluestore-db-wal.md) (SOP) | CRITICAL |
| `OSD_FILESTORE`, upgrade blocked by FileStore | [FileStore to BlueStore](../sop/osd/filestore-to-bluestore.md) (SOP) | CRITICAL |
| Site, rack or room lost | [Total site loss](total-site-loss.md) | CRITICAL |
| "What do we have to restore from?" (planning, not an incident) | [Disaster recovery planning](disaster-recovery-planning.md) | CAUTION |

Health codes are from the health-check reference of the 21.2.2 documentation. A code that is not in this table is read in
the reference first, then in the most related runbook.

## Runbook order during an incident

1. Impact: which clients and services are affected? Record the time.
2. Health: `ceph -s`, `ceph health detail`, `ceph orch ps`.
3. Pick the runbook from the table. If several codes are raised, start with the monitors, then the OSDs, then the PGs.
4. Follow the decision tree. Stop at the first STOP block and get the gate agreed.
5. Record every command you run and its output. The post-incident review uses the record.

## All runbooks

- [OSD down](osd-down.md): daemon, host or subtree marked down, and when a restart is safe.
- [Inactive PGs](inactive-pgs.md): peering blocked, stale PGs, and the gated `osd lost` and `force-create-pg` options.
- [Degraded recovery](degraded-recovery.md): recovery throttles, pause flags and capacity blocks on degraded PGs.
- [Inconsistent PGs](inconsistent-pgs.md): scrub errors, reading shard errors, and when `pg repair` is safe.
- [Unfound objects](unfound-objects.md): candidate OSDs, and the gated `mark_unfound_lost revert|delete`.
- [Slow ops](slow-ops.md): finding the slow daemon, device or host behind blocked requests.
- [Nearfull and full](nearfull-full.md): balance, capacity, time-limited full ratios and quotas.
- [Monitor quorum loss](mon-quorum-loss.md): starting monitors, network, clock and disk checks.
- [Monitor store recovery](mon-store-recovery.md): backups (Umbrella only), rebuild from OSDs, monmap edits, all gated.
- [Manager failure](mgr-failure.md): active manager, module errors and missing dependencies.
- [Authentication failure](auth-failure.md): missing keys, narrow caps and key mismatches, without `client.admin` shortcuts.
- [Clock skew](clock-skew.md): time synchronisation on monitor hosts.
- [CephFS and MDS issues](cephfs-mds-issues.md): slow requests, roadblock settings, MDS restart and gated damage repair.
- [RADOS Gateway issues](rgw-issues.md): gateway start, blocked requests, crashes and multisite sync.
- [Disaster recovery planning](disaster-recovery-planning.md): backup methods, RPO and RTO, what to save, test restores.
- [Total site loss](total-site-loss.md): the recovery order after losing a whole site, with promotion as a decision.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/>
- <https://docs.ceph.com/en/umbrella/cephfs/troubleshooting/>
- <https://docs.ceph.com/en/umbrella/radosgw/troubleshooting/>
