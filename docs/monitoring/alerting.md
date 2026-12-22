---
title: "Alerting"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Alerting

Ceph ships its alert rules in `monitoring/ceph-mixin/prometheus_alerts.yml`. cephadm installs them with Prometheus. Names, severities and delays on this page are from the 21.2.2 file, which `promtool` accepts with 101 rules.

The rules are of two kinds. Most of them repeat a health check: `ceph_health_detail{name="OSD_DOWN"} == 1`. The rest calculate something from metrics, for example `CephPGImbalance`. For the first kind, `ceph health detail` always has more information than the alert.

## Critical: act now

| Alert | Condition | After | First action |
|---|---|---|---|
| `CephHealthError` | `HEALTH_ERR` | 5 m | `ceph health detail`, then [HEALTH_ERR](../runbooks/health-err.md) |
| `CephMonDownQuorumAtRisk` | One more lost monitor stops the cluster | 30 s | [Monitor quorum loss](../runbooks/mon-quorum-loss.md) |
| `CephMonDiskspaceCritical` | `MON_DISK_CRIT` | 1 m | Free space on the monitor host now. A full disk stops the monitor |
| `CephOSDDownHigh` | 10 % or more OSDs down | none | [Multiple OSD failures](../runbooks/multiple-osd-failures.md) |
| `CephOSDFull`, `CephPoolFull` | `OSD_FULL`, `POOL_FULL`. Writes are blocked | 1 m | [Full cluster](../runbooks/full-cluster.md) |
| `CephPGsInactive`, `CephPGUnavailableBlockingIO` | PGs do not serve I/O | 5 m, 1 m | [Inactive PGs](../runbooks/inactive-pgs.md) |
| `CephPGsDamaged` | Scrub found inconsistent data | 5 m | [HEALTH_ERR](../runbooks/health-err.md). Do not start `pg repair` before you know the cause |
| `CephPGRecoveryAtRisk`, `CephPGBackfillAtRisk` | No room to recover | 1 m | [Nearfull](../runbooks/nearfull.md) |
| `CephObjectMissing` | Unfound objects while all OSDs are up | 30 s | [HEALTH_ERR](../runbooks/health-err.md) |
| `CephFilesystemOffline`, `CephFilesystemDegraded`, `CephFilesystemFailureNoStandby` | No active MDS for a rank | 1 m | [MDS failure](../runbooks/mds-failure.md) |
| `CephFilesystemDamaged`, `CephFilesystemReadOnly` | Metadata damage or write errors | 1 m | [CephFS recovery](../storage/cephfs/recovery.md) |
| `CephMgrPrometheusModuleInactive`, `PrometheusJobMissing` | You are blind | 1 m, 30 s | `ceph mgr stat`, `ceph mgr services` |
| `CephMgrModuleCrash`, `CephDaemonCrash` | New crash report | 5 m, 1 m | `ceph crash ls-new`, `ceph crash info` |
| `CephadmDaemonFailed`, `CephadmUpgradeFailed` | `CEPHADM_FAILED_DAEMON`, `UPGRADE_EXCEPTION` | 30 s | `ceph orch ps`, `ceph orch upgrade status` |
| `CephDeviceFailurePredictionTooHigh` | Too many disks fail to evacuate them all | 1 m | [Multiple disk failures](../sop/osd/multiple-disk-failures.md) |
| `CephNodeRootFilesystemFull` | Less than 5 % free on `/` | 5 m | Clean logs and old container images |
| `CephCertificateError` (21.2) | `CEPHADM_CERT_ERROR` | 1 m | `ceph orch certmgr cert ls` |
| `CephRBDMirrorImagesNotInSync` and similar | Mirroring is behind | 1 m | [RBD mirroring](../storage/rbd/mirroring.md) |

## Warning: act today

| Alert | Condition | After | First action |
|---|---|---|---|
| `CephHealthWarning` | `HEALTH_WARN` | 15 m | [HEALTH_WARN](../runbooks/health-warn.md) |
| `CephMonDown` | A monitor is down, quorum is safe | 30 s | Restore it before any maintenance |
| `CephMonClockSkew` | Clocks differ | 1 m | `chronyc tracking` on all monitors |
| `CephMonDiskspaceLow` | `MON_DISK_LOW` | 5 m | Check the size of the monitor store |
| `CephOSDDown`, `CephOSDHostDown` | One OSD or a host | 5 m | [OSD down](../runbooks/osd-down.md), [Host failure](../runbooks/host-failure.md) |
| `CephOSDFlapping` | OSD goes up and down more than once a minute | none | Usually network. [Network troubleshooting](../networking/troubleshooting.md) |
| `CephOSDNearFull`, `CephPoolNearFull` | Above nearfull ratio (85 %) | 5 m | [Nearfull](../runbooks/nearfull.md) |
| `CephOSDBackfillFull`, `CephPoolBackfillFull` | Above 90 % | 1 m, none | [Nearfull](../runbooks/nearfull.md) |
| `CephSlowOps`, `CephDaemonSlowOps` | Requests older than 30 s | 30 s | [Slow operations](../runbooks/slow-ops.md) |
| `CephOSDTimeoutsPublicNetwork`, `CephOSDTimeoutsClusterNetwork` | Slow heartbeats | 1 m | [Network troubleshooting](../networking/troubleshooting.md) |
| `CephDeviceFailurePredicted`, `CephOSDReadErrors`, `CephOSDTooManyRepairs` | A disk is getting bad | 1 m, 30 s | [Identify the disk](../sop/osd/failed-disk-identification.md) |
| `CephPGsUnclean` | PGs not clean | 15 m | [Degraded PGs](../runbooks/degraded-pgs.md) |
| `CephPGNotScrubbed`, `CephPGNotDeepScrubbed` | Scrubs are late | 5 m | Give scrubs more time. Do not turn them off |
| `CephPGImbalance`, `CephPGsHighPerOSD` | PG distribution | 5 m, 1 m | `ceph balancer status`, `ceph osd pool autoscale-status` |
| `CephFilesystemInsufficientStandby`, `CephFilesystemMDSRanksLow` | No spare MDS | 1 m | Add an MDS |
| `CephNodeNetworkPacketDrops`, `CephNodeNetworkPacketErrors`, `CephNodeNetworkBondDegraded`, `CephNodeInconsistentMTU` | Host network | none | [Bonding, VLAN and MTU](../networking/bonding-vlan-mtu.md) |
| `CephadmPaused` | Orchestrator is paused | 1 m | `ceph orch resume` when the maintenance is over |
| `CephCertificateWarning` (21.2) | A certificate expires soon | 1 m | `ceph orch certmgr cert ls` |

### Differences between releases

| Group | 19.2.8 | 20.2.6 | 21.2.2 |
|---|---|---|---|
| Hardware (needs node-proxy) | `HardwareStorageError`, `HardwareMemoryError`, `HardwarePowerError` and three more | Replaced by `…Degraded` and `…Failed` pairs, for example `NVMeDriveFailed`, `PowerSupplyDegraded`, and temperature alerts | Same as 20.2.6 |
| Certificates | None | None | `CephCertificateError`, `CephCertificateWarning` |
| NVMe-oF | `NVMeoFSingleGatewayGroup` | `NVMeoFSingleGateway` | Same as 20.2.6 |

If your routes or silences match an alert **name**, check them at each upgrade.

## Shipped rules that do not work as you expect

Both were tested with `promtool test rules` against the 21.2.2 file.

| Alert | Problem | Do this |
|---|---|---|
| `CephPoolGrowthWarning` | The expression needs `predict_linear(ceph_pool_percent_used…) >= 95`, but the metric is a **ratio** from 0 to 1 (0.27 in the lab for a pool at 27 %). In the test, a pool that had grown to 96 % in two days did not raise it | Use `SitePoolFullIn5Days` below |
| `CephPGUnavailableBlockingIO` | The expression subtracts the `OSD_DOWN` series. If that series does not exist, there is no result and no alert. It also stays silent by design while `OSD_DOWN` is active | Rely on `CephPGsInactive`, or use `SitePGUnavailable` below |

## Add your own rules

Save this as `custom_alerts.yml`. `promtool` accepts it, and the capacity and PG rules fired in a rule test.

```yaml
groups:
  - name: site-ceph
    rules:
      - alert: SiteCephCapacity70
        expr: ceph_cluster_total_used_raw_bytes / ceph_cluster_total_bytes > 0.70
        for: 1h
        labels:
          severity: warning
          type: site
        annotations:
          summary: "Cluster {{ $labels.cluster }} raw usage is {{ $value | humanizePercentage }}"
          description: "Order capacity now. Writes stop when the first OSD is full."
      - alert: SitePoolFullIn5Days
        expr: |
          predict_linear(ceph_pool_percent_used[2d], 5 * 86400)
          * on (cluster, pool_id, instance) group_left (name) ceph_pool_metadata > 0.95
        for: 1h
        labels:
          severity: warning
          type: site
        annotations:
          summary: "Pool {{ $labels.name }} is predicted to be full in 5 days"
      - alert: SiteOSDWriteLatencyHigh
        expr: |
          rate(ceph_osd_op_w_latency_sum[5m])
          / rate(ceph_osd_op_w_latency_count[5m]) > 0.1
        for: 15m
        labels:
          severity: warning
          type: site
        annotations:
          summary: "{{ $labels.ceph_daemon }} average write latency is {{ $value | humanizeDuration }}"
      - alert: SitePGUnavailable
        expr: ceph_health_detail{name="PG_AVAILABILITY"} == 1
        for: 5m
        labels:
          severity: critical
          type: site
        annotations:
          summary: "PGs are not available and block I/O"
```

```bash
promtool check rules custom_alerts.yml
ceph config-key set mgr/cephadm/services/prometheus/alerting/custom_alerts.yml -i "$PWD/custom_alerts.yml"
ceph orch reconfig prometheus
```

Do not edit the shipped file. The next reconfiguration replaces it.

Latency thresholds depend on the hardware. Measure your own normal value first, then set the threshold to about three times that value. 100 ms suits hard disks. For NVMe it is far too high.

## Send alerts to people

For a webhook, a specification is enough:

```yaml
service_type: alertmanager
placement:
  count: 3
spec:
  user_data:
    default_webhook_urls:
      - https://alerts.example.com/ceph
```

```bash
ceph orch apply -i alertmanager.yaml
ceph orch reconfig alertmanager
```

`default_webhook_urls` works in all three releases. The key `webhook_urls`, which the current documentation shows, is not read by 19.2.8.

For e-mail, Slack or PagerDuty, override the template. Start from `alertmanager.yml.j2` of **your** release and keep the existing blocks, or the dashboard loses its alerts:

```bash
ceph config-key set mgr/cephadm/services/alertmanager/alertmanager.yml -i "$PWD/alertmanager.yml.j2"
ceph orch reconfig alertmanager
```

An overridden template is not updated by a Ceph upgrade. Compare it with the new default after each upgrade.

## Prove that it works

An alert path that was never tested does not exist. Do this after each change of the receivers:

1. Send a test alert to Alertmanager.

   ```bash
   AM=http://ceph-mon-01:9093
   curl -sS -XPOST "$AM/api/v2/alerts" -H 'Content-Type: application/json' \
     -d '[{"labels":{"alertname":"SiteTest","severity":"critical","cluster":"ceph"},"annotations":{"summary":"Test, please confirm"}}]'
   ```

2. A person confirms that the message arrived.
3. Check that something **outside** the Ceph cluster watches Prometheus and Alertmanager. If they run on the cluster hosts, a power failure takes them away together.

## Silence during maintenance

Use an Alertmanager silence with an end time and a limited match, and mute the health check in Ceph with a time to live:

```bash
ceph health mute OSDMAP_FLAGS 2h
ceph health
ceph health unmute OSDMAP_FLAGS
```

Lab output (19.2.3)

```text
HEALTH_OK (muted: OSDMAP_FLAGS(9m))
```

A muted check makes the status `HEALTH_OK`. Never read a status without the text in the brackets.

## Sources

- <https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://github.com/ceph/ceph/blob/v21.2.2/monitoring/ceph-mixin/prometheus_alerts.yml>
