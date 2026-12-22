---
title: "Metrics guide with PromQL"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Metrics guide with PromQL

All queries on this page that use `ceph_` metrics without a note were run against a Prometheus server that scraped a 19.2.3 lab cluster. Threshold filters such as `> 0` were added afterwards. Metrics with the source **exporter** need `ceph-exporter` (see [Prometheus and Grafana](prometheus-grafana.md#two-exporters)). The source **mgr** is the manager module.

## Rules for reading Ceph metrics

1. Latency metrics are pairs, `_sum` in seconds and `_count`. The average is `rate(sum) / rate(count)`. Never divide the raw values: that is the average since the daemon started.
2. An average hides slow requests. For the slowest ones, use `ceph tell osd.N dump_historic_ops_by_duration`.
3. `NaN` from a division means that there was no traffic, not a fault.
4. Counters restart at 0 when a daemon restarts. `rate()` handles this, a plain subtraction does not.
5. Metadata is in separate metrics with the value 1. Join them: `* on (pool_id) group_left (name) ceph_pool_metadata`.
6. With several clusters in one Prometheus, add `cluster` to each `on (…)` and `by (…)`.

## Cluster health

| Question | PromQL | Source |
|---|---|---|
| Status: 0 OK, 1 WARN, 2 ERR | `ceph_health_status` | mgr |
| Which checks are active | `ceph_health_detail == 1` | mgr |
| Share of monitors in quorum | `sum(ceph_mon_quorum_status) / count(ceph_mon_quorum_status)` | mgr |
| Monitor elections in the last hour. More than a few mean a network or disk problem | `increase(ceph_mon_election_call[1h])` | exporter |
| Monitor commit latency, seconds | `rate(ceph_paxos_commit_latency_sum[5m]) / rate(ceph_paxos_commit_latency_count[5m])` | exporter |
| OSDs down | `count(ceph_osd_up == 0)` | mgr |
| Different versions running | `count(count by (ceph_version) (ceph_osd_metadata))` | mgr |

`count(ceph_osd_up == 0)` returns nothing, not 0, when all OSDs are up.

## OSD latency

| Question | PromQL | Source |
|---|---|---|
| Write latency by OSD | `rate(ceph_osd_op_w_latency_sum[5m]) / rate(ceph_osd_op_w_latency_count[5m])` | exporter |
| Read latency by OSD | `rate(ceph_osd_op_r_latency_sum[5m]) / rate(ceph_osd_op_r_latency_count[5m])` | exporter |
| Cluster average, weighted by load | `sum(rate(ceph_osd_op_w_latency_sum[5m])) / sum(rate(ceph_osd_op_w_latency_count[5m]))` | exporter |
| Write latency without the queue | `rate(ceph_osd_op_w_process_latency_sum[5m]) / rate(ceph_osd_op_w_process_latency_count[5m])` | exporter |
| Ten OSDs with the slowest commit, ms | `topk(10, ceph_osd_commit_latency_ms)` | mgr |
| Slow requests in the cluster | `ceph_healthcheck_slow_ops` | mgr |
| Slow requests by daemon | `ceph_daemon_health_metrics{type="SLOW_OPS"} > 0` | mgr |

How to read them:

| Pattern | Likely cause | Next step |
|---|---|---|
| One OSD is much slower than the others | Its disk | [SMART diagnostics](../sop/osd/smart-diagnostics.md) |
| All OSDs of one host are slow | Host network, controller, CPU, swap | `node_*` metrics of the host |
| All OSDs are slow, and the process latency is low | Queueing: too much load or recovery | [Recovery tuning](../sop/osd/recovery-backfill-tuning.md) |
| Write latency is high but `commit_latency_ms` is low | Replication waits for another OSD or the network | Compare the replicas in `ceph osd map` |

The write latency includes the wait for all replicas. So one slow disk raises the write latency of many healthy OSDs, but the commit latency of only one.

## PG states

| Question | PromQL | Source |
|---|---|---|
| PGs that do not serve I/O | `sum(ceph_pg_total) - sum(ceph_pg_active)` | mgr |
| Not clean, by pool name | `(ceph_pg_total - ceph_pg_clean) * on (pool_id) group_left (name) ceph_pool_metadata > 0` | mgr |
| Reduced redundancy | `sum(ceph_pg_degraded)`, `sum(ceph_pg_undersized)` | mgr |
| Stuck in peering | `sum(ceph_pg_peering) > 0` for more than a few minutes | mgr |
| Copies that are missing or in the wrong place | `ceph_num_objects_degraded`, `ceph_num_objects_misplaced` | mgr |
| Objects with no known good copy | `ceph_num_objects_unfound` | mgr |
| PGs on each OSD | `ceph_osd_numpg` | exporter |

`misplaced` is not a risk: all copies exist, some must move. `degraded` is: copies are missing.

## Capacity

| Question | PromQL | Source |
|---|---|---|
| Raw usage, ratio | `ceph_cluster_total_used_raw_bytes / ceph_cluster_total_bytes` | mgr |
| **Fullest OSD**, ratio. This decides when writes stop | `max(ceph_osd_stat_bytes_used / ceph_osd_stat_bytes)` | exporter |
| Imbalance | `max(ceph_osd_stat_bytes_used / ceph_osd_stat_bytes) - min(ceph_osd_stat_bytes_used / ceph_osd_stat_bytes)` | exporter |
| Fullest pools, ratio | `topk(5, ceph_pool_percent_used * on (pool_id) group_left (name) ceph_pool_metadata)` | mgr |
| Forecast of the raw ratio in 30 days | `predict_linear(ceph_cluster_total_used_raw_bytes[7d], 30 * 86400) / ceph_cluster_total_bytes` | mgr |
| Data in a pool before replication | `ceph_pool_stored` | mgr |

- `ceph_pool_percent_used` is a ratio (0 to 1), although the name says percent.
- `ceph_pool_max_avail` already contains the replication factor and the fullest OSD. It drops when one OSD fills up, even if the cluster has space.
- A forecast needs history. The same query gave the value 6754 in the lab, because it had only minutes of data. Do not alert on it before the full range is recorded.

## Recovery and backfill

| Question | PromQL | Source |
|---|---|---|
| Recovery traffic, bytes per second | `sum(rate(ceph_osd_recovery_bytes[5m]))` | exporter |
| Recovery operations per second | `sum(rate(ceph_osd_recovery_ops[5m]))` | exporter |
| The same from the manager | `sum(ceph_pool_recovering_bytes_per_sec)` | mgr |
| Backlog of PGs | `sum(ceph_pg_backfilling) + sum(ceph_pg_backfill_wait)` | mgr |
| **Blocked because of space** | `sum(ceph_pg_backfill_toofull) + sum(ceph_pg_recovery_toofull) > 0` | mgr |

If the backlog is not zero and the traffic is zero, recovery is blocked: check the flags (`norecover`, `nobackfill`) and the space. If client latency rises with the traffic, see [Recovery tuning](../sop/osd/recovery-backfill-tuning.md).

## BlueStore

| Question | PromQL | Source |
|---|---|---|
| Time of the RocksDB sync, the best sign of a slow DB device | `rate(ceph_bluestore_kv_sync_lat_sum[5m]) / rate(ceph_bluestore_kv_sync_lat_count[5m])` | exporter |
| Transaction commit | `rate(ceph_bluestore_txc_commit_lat_sum[5m]) / rate(ceph_bluestore_txc_commit_lat_count[5m])` | exporter |
| Wait for the data device | `rate(ceph_bluestore_state_aio_wait_lat_sum[5m]) / rate(ceph_bluestore_state_aio_wait_lat_count[5m])` | exporter |
| Metadata cache hit ratio | `rate(ceph_bluestore_onode_hits[5m]) / (rate(ceph_bluestore_onode_hits[5m]) + rate(ceph_bluestore_onode_misses[5m]))` | exporter |
| DB fill level | `ceph_bluefs_db_used_bytes / ceph_bluefs_db_total_bytes` | exporter |
| **DB spilled to the slow device** | `ceph_bluefs_slow_used_bytes > 0` | exporter |
| Memory against the target | `ceph_bluestore_pricache_mapped_bytes{ceph_daemon=~"osd.*"} / ceph_bluestore_pricache_target_bytes{ceph_daemon=~"osd.*"}` | exporter |
| Fragmentation, 0 to 1 | `ceph_bluestore_fragmentation_micros / 1e6` | exporter |

For an OSD without a separate DB device, the DB total is the size of the whole device and the fill level says nothing. A low onode hit ratio together with high read latency means that `osd_memory_target` is too small for the number of objects. See [BlueStore troubleshooting](../sop/osd/bluestore-troubleshooting.md).

## Client traffic

| Question | PromQL | Source |
|---|---|---|
| Write operations by pool | `rate(ceph_pool_wr[5m]) * on (pool_id) group_left (name) ceph_pool_metadata` | mgr |
| Read bytes by pool | `rate(ceph_pool_rd_bytes[5m]) * on (pool_id) group_left (name) ceph_pool_metadata` | mgr |
| Operations in progress | `sum(ceph_osd_op_wip)` | exporter |
| Per RBD image (needs `rbd_stats_pools`) | `topk(10, rate(ceph_rbd_write_ops[5m]))` | mgr, not run in the lab |

## RGW

| Question | PromQL | Source |
|---|---|---|
| Requests per second by gateway | `rate(ceph_rgw_req[5m])` | exporter |
| Error ratio | `rate(ceph_rgw_failed_req[5m]) / rate(ceph_rgw_req[5m])` | exporter |
| Waiting and active requests | `ceph_rgw_qlen`, `ceph_rgw_qactive` | exporter |
| PUT latency | `rate(ceph_rgw_op_put_obj_lat_sum[5m]) / rate(ceph_rgw_op_put_obj_lat_count[5m])` | exporter |
| GET bytes per second | `rate(ceph_rgw_op_get_obj_bytes[5m])` | exporter |
| Metadata cache hit ratio | `rate(ceph_rgw_cache_hit[5m]) / (rate(ceph_rgw_cache_hit[5m]) + rate(ceph_rgw_cache_miss[5m]))` | exporter |
| Busiest buckets (needs `rgw_bucket_counters_cache`) | `topk(10, rate(ceph_rgw_op_per_bucket_put_obj_ops[5m]))` | exporter, not run in the lab |

Failed requests include client errors such as 403 and 404. A high ratio can be a wrong client configuration, so look at the gateway log for 5xx codes. GET and PUT latency grows with the object size. Compare only buckets with similar objects.

## CephFS

| Question | PromQL | Source |
|---|---|---|
| Metadata requests per second | `rate(ceph_mds_server_handle_client_request[5m])` | exporter |
| Metadata reply latency | `rate(ceph_mds_reply_latency_sum[5m]) / rate(ceph_mds_reply_latency_count[5m])` | exporter |
| Clients | `ceph_mds_sessions_session_count` | exporter |
| Capabilities held by clients | `ceph_mds_caps` | exporter |
| Memory of the MDS, **in KiB** | `ceph_mds_mem_rss` | exporter |
| Cached inodes | `ceph_mds_inodes` | exporter |
| Journal segments. Steady growth means that trimming is behind | `ceph_mds_log_seg` | exporter |

File data does not pass through the MDS. Slow reads and writes with a normal metadata latency are an OSD problem.

## Network and hosts

These come from `node-exporter`. The expressions are taken from the shipped alerts and were not run in the lab.

| Question | PromQL |
|---|---|
| Dropped packets | `rate(node_network_receive_drop_total{device!="lo"}[5m]) + rate(node_network_transmit_drop_total{device!="lo"}[5m])` |
| Errors | `rate(node_network_receive_errs_total{device!="lo"}[5m])` |
| Bond lost a member | `node_bonding_slaves - node_bonding_active != 0` |
| Different MTU values | `count_values by (device) ("mtu", node_network_mtu_bytes)`, more than one line for a device means a mismatch |
| CPU idle ratio | `avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m]))` |

Ceph measures the heartbeat round trip itself. The result is the health checks `OSD_SLOW_PING_TIME_FRONT` and `OSD_SLOW_PING_TIME_BACK`. Details for each pair of OSDs:

```bash
OSD_ID=0
ceph tell "osd.$OSD_ID" dump_osd_network 0
```

## Health of the monitoring itself

| Question | PromQL | Source |
|---|---|---|
| Target is reachable | `up{job="ceph"}` | Prometheus |
| Collection time of the module by method | `rate(ceph_prometheus_collect_duration_seconds_sum[5m]) / rate(ceph_prometheus_collect_duration_seconds_count[5m])` | mgr |

## Find a metric

```bash
curl -s http://ceph-mon-01:9283/metrics | grep '^# HELP' | grep -i backfill
curl -s http://ceph-osd-01:9926/metrics | grep '^# HELP' | grep -i kv_sync
```

## Sources

- <https://docs.ceph.com/en/umbrella/mgr/prometheus/>
- <https://docs.ceph.com/en/umbrella/monitoring/>
- <https://docs.ceph.com/en/umbrella/radosgw/metrics/>
- <https://docs.ceph.com/en/umbrella/cephfs/metrics/>
