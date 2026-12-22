---
title: "Prometheus module, ceph-exporter and Grafana"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Prometheus module, ceph-exporter and Grafana

## Two exporters

| | Manager module `prometheus` | `ceph-exporter` |
|---|---|---|
| Runs | In the active manager, one for the cluster | One daemon on each host |
| Port | 9283 | 9926 |
| Gives | Health, capacity, pool and PG states, OSD up/in, metadata | Performance counters of the daemons on this host |
| Reads from | Cluster maps and manager data | Admin sockets of the local daemons |
| Examples | `ceph_health_status`, `ceph_pg_degraded`, `ceph_pool_stored` | `ceph_osd_op_w_latency_sum`, `ceph_bluestore_*`, `ceph_rgw_req` |
| Labelled counters (per bucket, per user, per CephFS client) | No | Yes |

**Why they are split.** Every daemon sends its counters to the manager. With many OSDs, the manager spends its time on formatting tens of thousands of time series, and the dashboard and the balancer suffer. `ceph-exporter` moves this work to the hosts. Since the split, the module option `exclude_perf_counters` is `true`.

The effect in the lab (19.2.3): the module exported 97 metric names with the default, and 610 with `exclude_perf_counters=false`.

**Symptom of a missing exporter:** capacity and health graphs work, but OSD latency and RGW graphs are empty. Fix it by deploying `ceph-exporter`, not by changing the option. If both sources export the same counter, sums in dashboards are doubled.

## Deploy with cephadm

```bash
ceph orch apply node-exporter
ceph orch apply ceph-exporter
ceph orch apply alertmanager
ceph orch apply prometheus --placement 'count:2'
ceph orch apply grafana
ceph orch ls --service_type prometheus
```

`cephadm bootstrap` does this unless you gave `--skip-monitoring-stack`. Two Prometheus servers scrape independently. They do not share data.

| Service | Default port |
|---|---|
| prometheus | 9095 (not 9090, because Cockpit uses it) |
| alertmanager | 9093, cluster port 9094 |
| grafana | 3000 |
| node-exporter | 9100 |
| ceph-exporter | 9926 |
| manager module | 9283 |
| loki | 3100 |

Set the retention in a service specification:

```yaml
service_type: prometheus
placement:
  count: 2
spec:
  retention_time: 90d
  retention_size: 200GB
```

The default is 15 days. That is too short for a capacity forecast, so set at least 90 days or write to long-term storage.

```bash
ceph orch apply -i prometheus.yaml --dry-run
ceph orch apply -i prometheus.yaml
```

> **UNVERIFIED** — The lab has no orchestrator. The `ceph orch` commands on this page were checked against the 19.2.8, 20.2.6 and 21.2.2 sources, not run.

### Protect the endpoints

The exporters and Prometheus have no login by default. Everybody on the network can read pool names, host names and versions. Turn on TLS and basic authentication for the whole stack:

```bash
ceph config set mgr mgr/cephadm/secure_monitoring_stack true
ceph orch prometheus set-credentials -i prom-credentials.json
ceph orch alertmanager set-credentials -i am-credentials.json
ceph orch reconfig prometheus
```

External tools that read Prometheus stop working until they use the new login.

### Grafana login

Set the admin password in the service specification. By default, anonymous users can view the graphs:

```yaml
service_type: grafana
placement:
  count: 1
spec:
  initial_admin_password: REPLACE_WITH_PASSWORD
  anonymous_access: false
```

cephadm creates no admin user without `initial_admin_password`. For an existing Grafana, run `ceph orch redeploy grafana` after you apply the specification. With `anonymous_access: false` the graphs in the Ceph dashboard need a Grafana login too.

## Use an existing Prometheus

cephadm offers HTTP service discovery, so that the target list follows the cluster:

```yaml
global:
  scrape_interval: 15s
scrape_configs:
  - job_name: ceph
    honor_labels: true
    http_sd_configs:
      - url: https://10.10.10.11:8765/sd/prometheus/sd-config?service=mgr-prometheus
        basic_auth:
          username: REPLACE_WITH_SD_USER
          password_file: /etc/prometheus/ceph-sd-password
        tls_config:
          ca_file: /etc/prometheus/ceph-root-ca.crt
  - job_name: ceph-exporter
    honor_labels: true
    http_sd_configs:
      - url: https://10.10.10.11:8765/sd/prometheus/sd-config?service=ceph-exporter
        basic_auth:
          username: REPLACE_WITH_SD_USER
          password_file: /etc/prometheus/ceph-sd-password
        tls_config:
          ca_file: /etc/prometheus/ceph-root-ca.crt
```

Only the active manager answers. List all manager addresses, or use a load balancer.

For a package-based cluster, use static targets with **all** managers:

```yaml
global:
  scrape_interval: 15s
scrape_configs:
  - job_name: ceph
    honor_labels: true
    static_configs:
      - targets: ['ceph-mon-01:9283', 'ceph-mon-02:9283', 'ceph-mon-03:9283']
        labels:
          cluster: ceph
```

- `job_name` must be `ceph`. The shipped alerts test `up{job="ceph"}`.
- `honor_labels: true` keeps the `instance` label from Ceph. Without it, series change their name at each manager failover.
- The shipped alerts group by the label `cluster`. Set it on every job.
- A standby manager returns an empty page with status 200. That is normal.

Copy the rules from `monitoring/ceph-mixin/prometheus_alerts.yml` in the source tag of **your** release. See [Alerting](alerting.md).

## Module options

```bash
ceph config set mgr mgr/prometheus/scrape_interval 15
ceph config set mgr mgr/prometheus/rbd_stats_pools vms
ceph mgr module disable prometheus
ceph mgr module enable prometheus
curl -s http://ceph-mon-01:9283/metrics | grep -c '^ceph_'
```

Options are read when the module starts, so restart it as shown. Metrics are missing for about one scrape interval.

| Option | Default | Use |
|---|---|---|
| `scrape_interval` | 15 | Must equal the interval in Prometheus. It controls the cache |
| `cache` | true | Leave it on |
| `stale_cache_strategy` | `log` | What to do if collection takes longer than the interval: `log`, `fail` (HTTP 503) or `return` (old data) |
| `rbd_stats_pools` | empty | Per-image I/O for these pools. Many images make many series |
| `exclude_perf_counters` | true | Leave it. See above |
| `standby_behaviour` | `default` | `error` makes a standby return an HTTP error, for load balancer checks |

The documentation says that the default for a stale cache is a 503 answer. The source of all three releases and the lab say `log`.

## Large clusters

| Sign | Check | Action |
|---|---|---|
| Gaps in the graphs | `ceph_prometheus_collect_duration_seconds_sum`, manager log with "cache is stale" | Raise the interval in **both** places, for example to 30 |
| Manager memory grows | `rbd_stats_pools` | Reduce the pools |
| Prometheus memory grows | Series per job, RGW per-user and per-bucket counters | Limit the cache sizes of these counters |
| Too many counters from the exporter | `exporter_prio_limit` (default 5) | A higher value exports fewer counters. Dashboards can lose panels |

RGW counters for each user or bucket are off. Turn them on for `client.rgw` with a limited size:

```bash
ceph config set client.rgw rgw_user_counters_cache true
ceph config set client.rgw rgw_bucket_counters_cache true
ceph config set client.rgw rgw_bucket_counters_cache_size 1000
```

Restart the gateways one at a time.

## Grafana dashboards

cephadm installs the dashboards. For your own Grafana, import the JSON files from `monitoring/ceph-mixin/dashboards_out/` of the tag that matches your release. Dashboards from another release can use metrics that do not exist in yours, and then show empty panels, not errors.

## Sources

- <https://docs.ceph.com/en/umbrella/mgr/prometheus/>
- <https://docs.ceph.com/en/umbrella/monitoring/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/>
- <https://docs.ceph.com/en/umbrella/radosgw/metrics/>
