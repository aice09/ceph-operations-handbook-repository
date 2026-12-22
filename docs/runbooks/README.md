---
title: "Runbooks and troubleshooting index"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Runbooks and troubleshooting index

Start here during an incident. Find the health code or the symptom, then open the runbook. Before anything else:

```bash
ceph -s --connect-timeout 10
ceph health detail
ceph osd tree down
ceph osd dump | grep -E "^flags|ratio"
```

If the first command hangs, the monitors have no quorum: go to [monitor quorum loss](mon-quorum-loss.md).

```mermaid
flowchart TD
  A[Incident] --> B{ceph -s answers?}
  B -- no --> M[mon-quorum-loss]
  B -- permission denied --> AU[auth-failure]
  B -- yes --> C{Any PG inactive, down or incomplete?}
  C -- yes --> IN[inactive-pgs]
  C -- no --> D{OSD_FULL?}
  D -- yes --> F[full-cluster]
  D -- no --> E{OSDs down?}
  E -- one --> O1[osd-down]
  E -- a whole host --> H[host-failure]
  E -- several --> O2[multiple-osd-failures]
  E -- none --> G{Which service hurts?}
  G -- slow I/O --> S[slow-ops]
  G -- CephFS --> FS[cephfs-unavailable]
  G -- S3 or Swift --> R[rgw-unavailable]
```

## Rules for every incident

1. Look first, write down the time, save `ceph -s`, `ceph health detail` and `ceph osd tree`.
2. Stop automation that could make it worse: upgrades (`ceph orch upgrade pause`), cron jobs, other people.
3. Undoable steps before final ones. Reviving a disk or daemon beats every recovery tool.
4. No destructive command without its **STOP — CONFIRM** block and a second person.
5. `HEALTH_OK` is not proof. In our lab the cluster said `HEALTH_OK` after acknowledged writes had been thrown away with
   `ceph osd lost`, after 17 of 20 CephFS files had vanished from their directory, and with the only MDS dead.
   Check the data, not only the colour.

## By health code

| Health code | Runbook |
|---|---|
| `OSD_DOWN`, `OSD_HOST_DOWN`, `OSD_ROOT_DOWN` | [OSD down](osd-down.md), [host failure](host-failure.md) |
| `OSD_NEARFULL`, `OSD_BACKFILLFULL`, `POOL_NEARFULL`, `POOL_BACKFILLFULL` | [Nearfull](nearfull.md) |
| `OSD_FULL`, `POOL_FULL`, `OSD_OUT_OF_ORDER_FULL` | [Full cluster](full-cluster.md) |
| `PG_AVAILABILITY` | [Inactive PGs](inactive-pgs.md) |
| `PG_DEGRADED`, `OBJECT_UNFOUND`, `PG_RECOVERY_FULL`, `PG_BACKFILL_FULL`, `OBJECT_MISPLACED` | [Degraded PGs](degraded-pgs.md) |
| `PG_DAMAGED`, `OSD_SCRUB_ERRORS`, `OSD_TOO_MANY_REPAIRS` | [Health error](health-err.md#inconsistent-pgs) |
| `PG_NOT_SCRUBBED`, `PG_NOT_DEEP_SCRUBBED` | [Health warning](health-warn.md) |
| `SLOW_OPS`, `OSD_SLOW_PING_TIME_BACK`, `OSD_SLOW_PING_TIME_FRONT` | [Slow ops](slow-ops.md), [network partition](network-partition.md) |
| `MON_DOWN`, `MON_CLOCK_SKEW`, `MON_DISK_LOW`, `MON_DISK_CRIT`, `MON_DISK_BIG` | [Monitor quorum loss](mon-quorum-loss.md) |
| `MON_NETSPLIT` | [Network partition](network-partition.md) |
| `MGR_DOWN`, `MGR_MODULE_ERROR`, `RECENT_CRASH`, `RECENT_MGR_MODULE_CRASH` | [Health warning](health-warn.md) |
| `MDS_ALL_DOWN`, `MDS_DAMAGE`, `FS_DEGRADED`, `MDS_READ_ONLY` | [CephFS unavailable](cephfs-unavailable.md) |
| `MDS_INSUFFICIENT_STANDBY`, `MDS_SLOW_REQUEST`, `MDS_TRIM`, `MDS_CLIENT_LATE_RELEASE`, `FS_WITH_FAILED_MDS` | [MDS failure](mds-failure.md) |
| `AUTH_INSECURE_*`, `AUTH_EMERGENCY_CIPHERS_SET`, `AUTH_BAD_CAPS` | [Authentication failure](auth-failure.md), [key migration](../sop/upgrades/cephx-key-migration.md) |
| `BLUEFS_SPILLOVER`, `BLUESTORE_*`, `*_STALLED_READ_ALERT` | [BlueStore troubleshooting](../sop/osd/bluestore-troubleshooting.md) |
| `DEVICE_HEALTH`, `DEVICE_HEALTH_IN_USE`, `DEVICE_HEALTH_TOOMANY` | [SMART diagnostics](../sop/osd/smart-diagnostics.md) |
| `CEPHADM_HOST_CHECK_FAILED`, `CEPHADM_FAILED_DAEMON`, `CEPHADM_STRAY_DAEMON` | [Health warning](health-warn.md) |
| Anything else | [Health warning](health-warn.md) or [health error](health-err.md) |

## By symptom

| Symptom | Runbook |
|---|---|
| `ceph` commands hang | [Monitor quorum loss](mon-quorum-loss.md) |
| `RADOS permission denied`, `handle_auth_bad_method` | [Authentication failure](auth-failure.md) |
| Clients hang, no errors, no slow ops | [Inactive PGs](inactive-pgs.md) |
| `No space left on device`, or writes hang and reads work | [Full cluster](full-cluster.md) |
| `ceph pg ...`, `ceph fs status` or `ceph orch ...` hangs but `ceph osd tree` works | Manager down: [health warning](health-warn.md#mgr_down) |
| PGs stay `peering`, `activating`, `stale`, `unknown` | [Stuck PGs](stuck-pgs.md) |
| OSDs flap up and down | [Network partition](network-partition.md) |
| CephFS mount hangs | [MDS failure](mds-failure.md), [CephFS unavailable](cephfs-unavailable.md) |
| S3 returns 503 or refuses connections | [RGW unavailable](rgw-unavailable.md) |
| Somebody purged or zapped an OSD | [Accidental OSD removal](accidental-osd-removal.md) |
| Somebody deleted a pool | [Accidental pool deletion](accidental-pool-deletion.md) |
| Somebody deleted files, images or objects | [Accidental data deletion](accidental-data-deletion.md) |
| The room lost power | [Power failure](power-failure.md) |
| Everything is down | [Cluster outage](cluster-outage.md) |
| The site is gone, or you are planning for it | [Disaster recovery planning](disaster-recovery-planning.md) |

## Last-resort actions and where they are described

| Action | What is lost | Page |
|---|---|---|
| Edit the monmap | The removed monitors | [mon-quorum-loss](mon-quorum-loss.md#one-monitor-survives) |
| Rebuild the monitor store from OSDs | Config, client keys, FS map, dm-crypt keys, cephadm state | [mon-quorum-loss](mon-quorum-loss.md#no-monitor-survives) |
| `ceph osd lost` | Newest writes, silently | [inactive-pgs](inactive-pgs.md#last-resort-actions) |
| `mark_unfound_lost` | Listed objects or their latest version | [degraded-pgs](degraded-pgs.md#give-up-on-unfound-objects) |
| PG export and import | Nothing, if done in order | [inactive-pgs](inactive-pgs.md#last-resort-actions) |
| `ceph osd force-create-pg` | The whole PG | [inactive-pgs](inactive-pgs.md#last-resort-actions) |
| `cephfs-journal-tool journal reset` | Unflushed metadata | [cephfs-unavailable](cephfs-unavailable.md#damaged-journal) |
| Raise the full ratio | Safety margin of the OSDs | [full-cluster](full-cluster.md#raise-the-ratio-to-delete-data) |
