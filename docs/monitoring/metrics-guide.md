---
title: "Metrics guide: the ceph_* metrics used by the shipped dashboards and alerts"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (metric names checked against the 21.2.2 ceph-mixin dashboards and alert rules)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Metrics guide: the ceph_* metrics used by the shipped dashboards and alerts

> **SAFE** — read-only reference. Prometheus queries only.

This guide lists the metrics that the shipped Grafana dashboards and Prometheus alert rules use. Names were taken from
`monitoring/ceph-mixin/prometheus_alerts.yml` and `monitoring/ceph-mixin/dashboards_out/*.json` in the 21.2.2 tree. The
exporter source (`src/pybind/mgr/prometheus`) is not in this snapshot, so a metric that only appears in your own
queries is **UNVERIFIED** until you see it on `/metrics`.

Related: [alerts](alerts.md), [dashboards](dashboards.md), [capacity planning](capacity-planning.md).

## Where the metrics come from

| Source | Endpoint | Notes |
|---|---|---|
| `prometheus` mgr module | `http://<active-mgr>:9283/metrics` (default port 9283) | Cluster-level and per-daemon state. The module's `cache` option is on by default. |
| `ceph-exporter` daemon | Service discovery at `https://<mgr-ip>:8765/sd/prometheus/sd-config?service=ceph-exporter` | Per-daemon performance counters. With `ceph-exporter`, the mgr module stops exporting daemon perf counters by default (`exclude_perf_counters`). |
| node_exporter | Host metrics on each node | Names such as `node_filesystem_avail_bytes` and `node_network_*` are not ceph metrics but the node alerts use them. |

Set the mgr module options with `ceph config set mgr mgr/prometheus/<option> <value>`. The options named in the upstream
page are `server_addr`, `server_port`, `scrape_interval`, `cache`, `stale_cache_strategy` (`return` or `fail`),
`rbd_stats_pools`, `rbd_stats_pools_refresh_interval`, `exclude_perf_counters`, `standby_behaviour` and
`standby_error_status_code`. `rbd_stats_pools` takes a comma-separated list or `*`; it exposes RBD image metrics, so
keep the list short on large clusters.

The `scrape_interval` value should match the Prometheus scrape interval, because the cache is considered stale when
fetching the metrics takes longer than that interval (upstream page).

Full mgr module reference: [prometheus module](https://docs.ceph.com/en/umbrella/mgr/prometheus/).

## Health

| Metric | Meaning |
|---|---|
| `ceph_health_status` | Overall status. The shipped alerts use `== 1` for WARNING and `== 2` for ERROR. The value for OK (0) is inferred from those rules. |
| `ceph_health_detail{name="<CHECK>"}` | One series per active health check, with the check name in the label (for example `OSD_DOWN`, `PG_AVAILABILITY`, `MON_DISK_LOW`). Use it for alerts; health check names are listed in [health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/). |
| `ceph_healthcheck_slow_ops` | Count of slow ops across OSDs. |
| `ceph_daemon_health_metrics{type="SLOW_OPS", ceph_daemon=...}` | Per-daemon health metrics; used for daemon slow ops. |

## Monitors

| Metric | Meaning |
|---|---|
| `ceph_mon_quorum_status` | 1 when the monitor is in quorum. |
| `ceph_mon_metadata` | One series per monitor, with host and version labels. Used to count monitors. |

## OSDs

| Metric | Meaning |
|---|---|
| `ceph_osd_up`, `ceph_osd_in` | 1 when the OSD is up or in. |
| `ceph_osd_metadata` | One series per OSD: host, device class, hostname labels used for joins. |
| `ceph_osd_numpg` | PGs on the OSD (used by the PG imbalance alert). |
| `ceph_osd_stat_bytes`, `ceph_osd_stat_bytes_used` | Capacity and used bytes per OSD. |
| `ceph_osd_apply_latency_ms`, `ceph_osd_commit_latency_ms` | Latency per OSD. |
| `ceph_osd_perf_commit_latency_seconds`, `ceph_osd_perf_apply_latency_seconds` | Latency as exported by the perf path. |
| `ceph_osd_op_r`, `ceph_osd_op_w`, `ceph_osd_op_r_out_bytes`, `ceph_osd_op_w_in_bytes` | Operation counters and bytes (rate them). |
| `ceph_osd_op_r_latency_sum`, `ceph_osd_op_r_latency_count` (and `_w_`) | Latency sum and count: average = sum / count over a range. |
| `ceph_osd_recovery_ops` | Recovery operations in flight. |

## Placement groups

| Metric | Meaning |
|---|---|
| `ceph_pg_total` | Total PGs. |
| `ceph_pg_active`, `ceph_pg_clean`, `ceph_pg_peering`, `ceph_pg_peered`, `ceph_pg_creating` | State counts. |
| `ceph_pg_degraded`, `ceph_pg_undersized`, `ceph_pg_inconsistent`, `ceph_pg_incomplete`, `ceph_pg_down`, `ceph_pg_stale` | Problem states. |
| `ceph_pg_remapped`, `ceph_pg_backfill`, `ceph_pg_backfill_toofull`, `ceph_pg_wait_backfill`, `ceph_pg_recovering` | Movement and recovery states. |
| `ceph_pg_scrubbing`, `ceph_pg_deep`, `ceph_pg_repair` | Scrub activity. |
| `ceph_pg_forced_recovery`, `ceph_pg_forced_backfill` | PGs with forced priority. |
| `ceph_unclean_pgs` | Used by dashboards for the unclean count. |

`ceph_pg_backfill_unfound` does not appear in the shipped rules or dashboards. Do not build alerts on it without
checking the exporter.

## Pools and capacity

| Metric | Meaning |
|---|---|
| `ceph_pool_metadata` | One series per pool; joins other pool metrics on `pool_id`. |
| `ceph_pool_stored`, `ceph_pool_stored_raw` | Logical and raw bytes stored. |
| `ceph_pool_bytes_used`, `ceph_pool_raw_bytes_used` | Bytes used by the pool, before and after replication. |
| `ceph_pool_percent_used` | Percent of the pool's available capacity used (the growth alert predicts this). |
| `ceph_pool_max_avail`, `ceph_pool_available_bytes` | Space still available to the pool. |
| `ceph_pool_objects`, `ceph_pool_dirty` | Object count and dirty objects. |
| `ceph_pool_rd`, `ceph_pool_wr`, `ceph_pool_rd_bytes`, `ceph_pool_wr_bytes` | Pool I/O. Rate them. |
| `ceph_pool_quota_bytes`, `ceph_pool_quota_objects` | Quotas configured on the pool. |
| `ceph_pool_compress_bytes_used`, `ceph_pool_compress_under_bytes` | Compression result. |
| `ceph_cluster_total_bytes`, `ceph_cluster_total_used_bytes` | Cluster raw capacity and usage. |
| `ceph_cluster_by_class_total_used_bytes` | Used bytes per device class. |

## Daemons, hosts and orchestration

| Metric | Meaning |
|---|---|
| `ceph_version` | Version label per daemon. Use it to confirm an upgrade. |
| `ceph_mgr_status`, `ceph_mgr_metadata` | Manager state and metadata. |
| `ceph_mds_metadata`, `ceph_fs_metadata` | Filesystem and MDS metadata. |
| `ceph_rgw_metadata` | RGW instance metadata. |
| `ceph_cephadm_daemon_status` | cephadm's view of each daemon. |
| `ceph_disk_occupation`, `ceph_disk_occupation_human` | Maps each OSD to its host device; use it to join device metrics. |
| `ceph_hosts` | Host count. |

## Hardware (from the mgr hardware monitoring)

| Metric | Meaning |
|---|---|
| `ceph_hardware_health{category="power\|fans\|storage\|memory\|processors\|network"}` | 0 healthy, 1 degraded, 2 failed (the alert rules use 1 and 2). |
| `ceph_hardware_temperature_celsius{sensor_name=...}` | Sensor temperatures. |
| `ceph_hardware_fan_rpm`, `ceph_hardware_storage_capacity_bytes`, `ceph_hardware_firmware_info` | Hardware detail. |
| `ceph_extblkdev_dev_phy_util`, `ceph_extblkdev_dev_phy_size`, `ceph_extblkdev_dev_log_util` | Device utilisation as used by the compression dashboard. |

Hardware monitoring needs the hardware module configured for the host. See
[hardware monitoring](https://docs.ceph.com/en/umbrella/hardware-monitoring/).

## RGW

| Metric | Meaning |
|---|---|
| `ceph_rgw_req`, `ceph_rgw_failed_req` | Requests and failed requests. |
| `ceph_rgw_get`, `ceph_rgw_put` (operation counters, as used by the RGW dashboards) | Operation counts. |
| `ceph_rgw_op_put_obj_bytes`, `ceph_rgw_op_get_obj_bytes`, `ceph_rgw_op_put_obj_lat_sum` | Bytes and latency per operation. |
| `ceph_rgw_op_per_user_*`, `ceph_rgw_op_per_bucket_*` | Per-user and per-bucket operation counters; the cardinality is high on large clusters. |
| `ceph_rgw_sync_delta_sync_delta`, `ceph_data_sync_from_zone_*` | Multisite sync. |

**UNVERIFIED** — `ceph_rgw_req_count` and `ceph_bluestore_commit_lat` appear in some third-party references but not in the
shipped dashboards or alerts. Do not use them without checking `/metrics`.

## RBD and CephFS

| Metric | Meaning |
|---|---|
| `ceph_rbd_read_ops`, `ceph_rbd_write_ops`, `ceph_rbd_read_bytes`, `ceph_rbd_write_bytes` | Per-image I/O (only for pools in `rbd_stats_pools`). |
| `ceph_rbd_read_latency_sum`, `ceph_rbd_read_latency_count`, `ceph_rbd_write_latency_*` | Latency per image. |
| `ceph_rbd_mirror_*` (for example `ceph_rbd_mirror_snapshot_image_local_timestamp`) | Mirroring state used by the rbdmirror alerts. |
| `ceph_mds_inodes`, `ceph_mds_caps`, `ceph_mds_sessions_session_count` | MDS load. |
| `ceph_mds_reply_latency_sum`, `ceph_mds_reply_latency_count` | MDS request latency. |
| `ceph_mds_mem_rss`, `ceph_mds_mem_heap` | MDS memory. |
| `ceph_mds_subvolume_metrics_*` | Subvolume usage and performance. |

## Example queries

Per-pool used percent with a threshold:

```text
ceph_pool_percent_used > 85
```

Average OSD read latency over five minutes:

```text
rate(ceph_osd_op_r_latency_sum[5m]) / rate(ceph_osd_op_r_latency_count[5m])
```

Monitors out of quorum:

```text
count by (cluster) (ceph_mon_quorum_status == 0)
```

## Related

- [Alerts](alerts.md) for how these metrics drive the shipped rules, and [dashboards](dashboards.md).
- [Logging](logging.md), [performance tuning](performance-tuning.md), [capacity planning](capacity-planning.md).
- [Prometheus API](../api/prometheus-metrics-api.md) in this handbook.
