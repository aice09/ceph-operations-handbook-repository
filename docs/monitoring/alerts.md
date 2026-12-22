---
title: "Shipped Prometheus alert rules: groups, meaning and first response"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (rules from monitoring/ceph-mixin/prometheus_alerts.yml in the 21.2.2 tree)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Shipped Prometheus alert rules

> **SAFE** — this page describes alert rules and first-response checks. The commands shown are read-only.

The ceph-mixin ships 101 alert rules in 17 groups in `monitoring/ceph-mixin/prometheus_alerts.yml`. Each rule has a
`for` duration (how long the condition must hold), a severity (`critical` or `warning`), and an expression. Most
expressions read `ceph_health_detail{name="<HEALTH_CHECK>"}`, so an alert fires when the matching health check is
raised. The health check itself is the authoritative description: see
[health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/) and run `ceph health detail`.

Metric names are listed in [metrics guide](metrics-guide.md). The rules use `cluster` as a label, so every rule works
in a multi-cluster Prometheus.

Before you respond to any alert, run the read-only checks in [cluster status](../cheatsheets/cluster-status.md):

```bash
ceph -s
ceph health detail
ceph orch ps
```

Do not run a command from [danger commands](../cheatsheets/danger-commands.md) as a response to an alert without
reading its STOP block first.

```mermaid
flowchart TD
    A[Alert fires] --> B{Which group?}
    B -->|cluster health, mon| C[ceph -s and ceph health detail]
    B -->|osd, pgs| D[ceph osd tree, ceph pg dump_stuck]
    B -->|mds| E[ceph fs status]
    B -->|nodes, hardware| F[Host checks on the affected node]
    B -->|pools| G[ceph df and pool quotas]
    B -->|nvmeof, rbdmirror, certmgr| H[Service-specific page]
    C --> I[Confirm with health detail; follow the check's own guidance]
    D --> I
    E --> I
    F --> I
    G --> I
    H --> I
```

## How to read the tables

- **For** is the `for:` value. Blank means the rule has no `for:` clause and fires immediately.
- **Sev** is the severity label on the rule.
- The first response column is a starting point. It is not a substitute for the health check text.

## cluster health (2 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephHealthError` | 5m | critical | `ceph_health_status == 2` | `ceph health detail`; work the listed checks, most severe first. |
| `CephHealthWarning` | 15m | warning | `ceph_health_status == 1` | Same as above; warnings often clear on their own during recovery. |

## mon (5 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephMonDownQuorumAtRisk` | 30s | critical | `MON_DOWN` is raised and losing one more monitor would break quorum | Restore the monitor now. Check the host and `ceph orch ps --daemon-type mon`. |
| `CephMonDown` | 30s | warning | One or more monitors are out of quorum | Find the host; see [cephadm operations](https://docs.ceph.com/en/umbrella/cephadm/operations/). |
| `CephMonDiskspaceCritical` | 1m | critical | `MON_DISK_CRIT` | Free space on the monitor's store filesystem; the monitor store must not fill. |
| `CephMonDiskspaceLow` | 5m | warning | `MON_DISK_LOW` | Plan space on the monitor host; see the monitor configuration reference. |
| `CephMonClockSkew` | 1m | warning | `MON_CLOCK_SKEW` | Fix time sync (chrony or NTP) on the reported monitor hosts. |

## osd (16 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephOSDDownHigh` | none | critical | 10% or more of OSDs are down | Treat as a possible host, network or power event. Check `ceph osd tree` and host reachability. |
| `CephOSDHostDown` | 5m | warning | `OSD_HOST_DOWN` | Check the host. Do not set `noout` on a host without a plan. |
| `CephOSDDown` | 5m | warning | `OSD_DOWN` | `ceph osd tree down`; check the daemon with `ceph orch ps`. |
| `CephOSDNearFull` | 5m | warning | `OSD_NEARFULL` | `ceph osd df`; see [capacity planning](capacity-planning.md). |
| `CephOSDFull` | 1m | critical | `OSD_FULL` | Writes are blocked. Add capacity or free space first; never raise full ratios as a first step. |
| `CephOSDBackfillFull` | 1m | warning | `OSD_BACKFILLFULL` | Recovery to this OSD is blocked; see capacity planning. |
| `CephOSDTooManyRepairs` | 30s | warning | `OSD_TOO_MANY_REPAIRS` | Likely failing media. Check SMART and kernel logs for the OSD's device. |
| `CephOSDTimeoutsPublicNetwork` | 1m | warning | `OSD_SLOW_PING_TIME_FRONT` | Check the public network path and NIC errors. |
| `CephOSDTimeoutsClusterNetwork` | 1m | warning | `OSD_SLOW_PING_TIME_BACK` | Check the cluster network path and NIC errors. |
| `CephOSDInternalDiskSizeMismatch` | 1m | warning | `BLUESTORE_DISK_SIZE_MISMATCH` | Investigate the OSD's device size record; check the health detail for the OSD ID before any change. |
| `CephDeviceFailurePredicted` | 1m | warning | `DEVICE_HEALTH` | Plan replacement; see [cephadm operations](https://docs.ceph.com/en/umbrella/cephadm/operations/) for device handling. |
| `CephDeviceFailurePredictionTooHigh` | 1m | critical | `DEVICE_HEALTH_TOOMANY` | Several devices are predicted to fail. Escalate. |
| `CephDeviceFailureRelocationIncomplete` | 1m | warning | `DEVICE_HEALTH_IN_USE` | Data cannot be moved off the failing device yet. Check free space and recovery. |
| `CephOSDFlapping` | none | warning | OSDs mark each other down repeatedly (rate over 5m) | Network problem. Check the cluster and public paths; see the OSD heartbeat alerts. |
| `CephOSDReadErrors` | 30s | warning | `BLUESTORE_SPURIOUS_READ_ERRORS` | Check the device. Do not ignore repeated read errors. |
| `CephPGImbalance` | 5m | warning | PG count per OSD deviates from the device-class average | Check the balancer status (`ceph balancer status`); see [balancer](https://docs.ceph.com/en/umbrella/rados/operations/balancer/). |

## mds (7 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephFilesystemDamaged` | 1m | critical | `MDS_DAMAGE` | Stop and read [CephFS health messages](https://docs.ceph.com/en/umbrella/cephfs/health-messages/) and [disaster recovery](https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/) before any change. |
| `CephFilesystemOffline` | 1m | critical | `MDS_ALL_DOWN` | `ceph fs status`; check MDS daemons with `ceph orch ps --daemon-type mds`. |
| `CephFilesystemDegraded` | 1m | critical | `FS_DEGRADED` | `ceph fs status`; restore failed ranks. |
| `CephFilesystemMDSRanksLow` | 1m | warning | `MDS_UP_LESS_THAN_MAX` | Fewer active ranks than `max_mds`; check standby daemons. |
| `CephFilesystemInsufficientStandby` | 1m | warning | `MDS_INSUFFICIENT_STANDBY` | Add standby MDS daemons (see [CephFS cheatsheet](../cheatsheets/cephfs.md)). |
| `CephFilesystemFailureNoStandby` | 1m | critical | `FS_WITH_FAILED_MDS` | No standby left to take over a failed rank. Restore an MDS now. |
| `CephFilesystemReadOnly` | 1m | critical | `MDS_HEALTH_READ_ONLY` | Filesystem went read-only after a write error. Check the MDS log and the pool's health. |

## mgr (2 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephMgrModuleCrash` | 5m | critical | `RECENT_MGR_MODULE_CRASH` | `ceph crash ls`; read the crash, then archive it after review. |
| `CephMgrPrometheusModuleInactive` | 1m | critical | `up{job="ceph"} == 0` | The `prometheus` mgr module is not serving. Check the active mgr and port 9283. |

## pgs (9 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephPGsInactive` | 5m | critical | Some PGs are not active | `ceph pg dump_stuck inactive`; see [troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/). |
| `CephPGsUnclean` | 15m | warning | Some PGs are not clean | Usually recovery in progress; check `ceph -s` progress. |
| `CephPGsDamaged` | 5m | critical | `PG_DAMAGED` or `OSD_SCRUB_ERRORS` | Inconsistent objects. Manual intervention. Read the troubleshooting page before any repair. |
| `CephPGRecoveryAtRisk` | 1m | critical | `PG_RECOVERY_FULL` | OSDs too full to recover; see capacity planning. |
| `CephPGUnavailableBlockingIO` | 1m | critical | `PG_AVAILABILITY` with no OSD down cause | Client I/O is blocked. Check `ceph pg dump_stuck` and the OSDs in the acting set. |
| `CephPGBackfillAtRisk` | 1m | critical | `PG_BACKFILL_FULL` | Backfill blocked by space; add capacity. |
| `CephPGNotScrubbed` | 5m | warning | `PG_NOT_SCRUBBED` | Scrubs are behind. Check scrub settings and load; see the performance tuning page. |
| `CephPGsHighPerOSD` | 1m | warning | `TOO_MANY_PGS` | PG count per OSD is above the limit. Review pool PG counts. |
| `CephPGNotDeepScrubbed` | 5m | warning | `PG_NOT_DEEP_SCRUBBED` | Deep scrubs are behind; same review as not-scrubbed. |

## nodes (6 rules)

These rules use `node_*` metrics from node_exporter, so they need node_exporter on every host.

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephNodeRootFilesystemFull` | 5m | critical | Root filesystem has under 5% free | Free space on `/` on the node now. |
| `CephNodeNetworkPacketDrops` | none | warning | Drop ratio on a NIC | Check switch ports and NIC counters. |
| `CephNodeNetworkPacketErrors` | none | warning | Error ratio on a NIC | Check cabling and the NIC. |
| `CephNodeNetworkBondDegraded` | none | warning | A bond has fewer active slaves than configured | Check the bond and the failed link. |
| `CephNodeDiskspaceWarning` | none | warning | Predicted to run out of space within five days | Plan cleanup or expansion for the host filesystem. |
| `CephNodeInconsistentMTU` | none | warning | A NIC's MTU differs from the cluster median | Align MTU across hosts and switches. |

## pools (4 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephPoolGrowthWarning` | none | warning | Linear growth predicts 95% or more of capacity in five days | Plan capacity; see [capacity planning](capacity-planning.md). |
| `CephPoolBackfillFull` | none | warning | `POOL_BACKFILLFULL` | Free space in the pool's devices. |
| `CephPoolFull` | 1m | critical | `POOL_FULL` | Writes blocked. Check quotas (`ceph osd pool get-quota`) and capacity. |
| `CephPoolNearFull` | 5m | warning | `POOL_NEAR_FULL` | Check quotas and capacity. |

## healthchecks (2 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephSlowOps` | 30s | warning | `ceph_healthcheck_slow_ops > 0` | Find slow ops with `ceph health detail` and the daemon's `dump_ops_in_flight`. |
| `CephDaemonSlowOps` | 30s | warning | A daemon reports slow ops | Check that daemon's host and device. |

## cephadm (3 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephadmUpgradeFailed` | 30s | critical | `UPGRADE_EXCEPTION` | `ceph orch upgrade status`; read the error before resuming. See [cephadm operations](https://docs.ceph.com/en/umbrella/cephadm/operations/). |
| `CephadmDaemonFailed` | 30s | critical | `CEPHADM_FAILED_DAEMON` | `ceph orch ps`; check the daemon's host. |
| `CephadmPaused` | 1m | warning | `CEPHADM_PAUSED` | Orchestration is paused. Resume only after you know why it was paused. |

## hardware (16 rules)

These rules need the hardware monitoring module. They read `ceph_hardware_health` (categories `power`, `fans`,
`storage`, `memory`, `processors`, `network`) and `ceph_hardware_temperature_celsius`.

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `PowerSupplyDegraded` | 1m | warning | Power category = 1 | Check the PSU and its redundancy; plan replacement. |
| `PowerSupplyFailed` | 1m | critical | Power category = 2 | Replace the PSU; confirm redundancy is intact. |
| `CoolingDegraded` | 1m | warning | Fan category = 1 | Check the fan and airflow. |
| `CoolingFailed` | 1m | critical | Fan category = 2 | Check the chassis temperature and replace the fan. |
| `NVMeDriveDegraded` | 1m | warning | Storage category = 1 | Check the drive's SMART data; plan replacement. |
| `NVMeDriveFailed` | 1m | critical | Storage category = 2 | Replace the drive through the normal OSD replacement path. |
| `MemoryDegraded` | 1m | warning | Memory category = 1 | Check ECC logs; plan DIMM replacement. |
| `MemoryFailed` | 1m | critical | Memory category = 2 | Replace the DIMM; take the host out of service if needed. |
| `ProcessorDegraded` | 1m | warning | Processors category = 1 | Check the CPU and firmware logs. |
| `ProcessorFailed` | 1m | critical | Processors category = 2 | Escalate to hardware support. |
| `NetworkDegraded` | 1m | warning | Network category = 1 | Check the NIC and cable. |
| `NetworkFailed` | 1m | critical | Network category = 2 | Check the NIC; expect host network loss. |
| `MotherboardTemperatureHigh` | 1m | warning | Motherboard sensor above 60 °C | Check airflow and room temperature. |
| `DIMMTemperatureHigh` | 1m | warning | DIMM sensor above 80 °C | Check airflow. |
| `ProcessorTemperatureHigh` | 1m | warning | CPU sensor above 80 °C | Check airflow and heatsink. |
| `NVMeTemperatureHigh` | 1m | warning | NVMe sensor above 70 °C | Check airflow near the drive. |

## PrometheusServer (1 rule)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `PrometheusJobMissing` | 30s | critical | `absent(up{job="ceph"})` | The Ceph scrape job is missing. Check the Prometheus configuration and the mgr endpoint. |

## rados (1 rule)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephObjectMissing` | 30s | critical | `OBJECT_UNFOUND` with all OSDs up | Unfound objects. Do not run `mark_unfound_lost` without reading the STOP block in [danger commands](../cheatsheets/danger-commands.md). |

## generic (1 rule)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephDaemonCrash` | 1m | critical | `RECENT_CRASH` | `ceph crash ls`; review, then acknowledge with `ceph crash archive` or `ceph crash archive-all` after review. |

## rbdmirror (4 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephRBDMirrorImagesPerDaemonHigh` | 1m | critical | More than 100 images per rbd-mirror daemon | Add rbd-mirror daemons or split the load. |
| `CephRBDMirrorImagesNotInSync` | 1m | critical | Local and remote mirror snapshot timestamps differ | Check the peer link and the rbd-mirror status; see [RBD mirroring](https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/). |
| `CephRBDMirrorImagesNotInSyncVeryHigh` | 1m | critical | Many images out of sync on one daemon | Escalate; check the peer cluster. |
| `CephRBDMirrorImageTransferBandwidthHigh` | 1m | warning | Replay bandwidth above 80% of the expected rate | Review the replication network. |

## nvmeof (20 rules)

These rules apply only when NVMe-oF gateways are deployed. Each rule is a configuration or capacity signal.

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `NVMeoFSubsystemNamespaceLimit` | 1m | warning | A subsystem reached its namespace limit | Plan a new subsystem. |
| `NVMeoFMultipleNamespacesOfRBDImage` | 1m | warning | One RBD image is exposed by several namespaces | Review the namespace map. |
| `NVMeoFTooManyGateways` | 1m | warning | More than 32 gateways in the cluster | Review the gateway design. |
| `NVMeoFMaxGatewayGroupSize` | 1m | warning | More than 8 gateways in one group | Split the group. |
| `NVMeoFMaxGatewayGroups` | 1m | warning | More than 4 gateway groups | Review the design. |
| `NVMeoFSingleGateway` | 5m | warning | A group has one gateway (no HA) | Add a gateway to the group. |
| `NVMeoFHighGatewayCPU` | 10m | warning | Gateway busy CPU above 80% | Check load and sizing. |
| `NVMeoFGatewayOpenSecurity` | 5m | warning | A subsystem allows any host | Restrict hosts. Host security options are in the NVMe-oF gateway documentation (**UNVERIFIED** page path; the 21.2.2 tree has `doc/nvmeof/` without an index file). |
| `NVMeoFTooManySubsystems` | 1m | warning | 128 or more subsystems on a gateway | Split across gateways. |
| `NVMeoFTooManyNamespaces` | 1m | warning | 4096 or more namespaces on a gateway | Split across gateways. |
| `NVMeoFVersionMismatch` | 1h | warning | More than one gateway release active | Finish the rolling upgrade. |
| `NVMeoFHighClientCount` | 1m | warning | More than 128 hosts on one subsystem | Review the host count. |
| `NVMeoFMissingListener` | 10m | warning | A gateway has no listener for a subsystem | Add the listener. |
| `NVMeoFZeroListenerSubsystem` | 10m | warning | A subsystem has no listeners | Add a listener or remove the subsystem. |
| `NVMeoFHighHostCPU` | 10m | warning | Gateway host CPU high | Check host load. |
| `NVMeoFInterfaceDown` | 30s | warning | A listener interface is down | Check the NIC. |
| `NVMeoFInterfaceDuplex` | 30s | warning | A listener interface is not full duplex | Fix the speed and duplex settings on the switch and host. |
| `NVMeoFHighReadLatency` | 5m | warning | Average read latency at or above 10 ms | Check the backing devices. |
| `NVMeoFHighWriteLatency` | 5m | warning | Average write latency at or above 20 ms | Check the backing devices. |
| `NVMeoFHostKeepAliveTimeout` | 1m | warning | A host disconnected repeatedly in 24h | Check the host network. |

## certmgr (2 rules)

| Alert | For | Sev | Fires when | First response |
|---|---|---|---|---|
| `CephCertificateError` | 1m | critical | `CEPHADM_CERT_ERROR` | Renew or fix the certificate; see [certmgr](https://docs.ceph.com/en/umbrella/cephadm/certmgr/) and [encryption in transit](../security/encryption-in-transit.md). |
| `CephCertificateWarning` | 1m | warning | `CEPHADM_CERT_WARNING` | Plan the renewal before expiry. |

## Routing and silencing

- Route `critical` to the on-call channel and `warning` to a ticket queue.
- Silence a rule only with an expiry and a reason in the silence comment. Do not silence `CephHealthError`, `CephPGsInactive`
  or `CephOSDFull`.
- Test the chain after any change to `prometheus.yml` or Alertmanager; `PrometheusJobMissing` fires if the scrape job disappears.

## Installing the rules

The cephadm monitoring stack loads the shipped rules when Prometheus is deployed by cephadm (see
[dashboards](dashboards.md)). For a Prometheus you run yourself, load `monitoring/ceph-mixin/prometheus_alerts.yml` from
the Ceph release that matches your cluster. Check the rule file version against the release in use.

**UNVERIFIED** — whether cephadm loads these rules automatically in every release, and the exact file path inside
the cephadm container image. Verify on a test cluster before relying on it.

## Related

- [Metrics guide](metrics-guide.md), [dashboards](dashboards.md), [logging](logging.md).
- [Capacity planning](capacity-planning.md) for the full and nearfull rules.
- [Health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/) for the meaning of each check name.
