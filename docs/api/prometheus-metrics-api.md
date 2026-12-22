---
title: "Prometheus metrics endpoints: mgr prometheus module and ceph-exporter"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Prometheus metrics endpoints: mgr prometheus module and ceph-exporter

> **CAUTION** — the prometheus module can be expensive on a large cluster: the scrape interval and the RBD stats pools
> set the load on the active mgr. Set the scrape interval to match Prometheus, and limit RBD stats to the pools that need
> them.

## Two sources of metrics

| Source | Runs on | Port | Default |
|---|---|---|---|
| `prometheus` mgr module | The active mgr | 9283 (`mgr/prometheus/server_port`) | Enabled with `ceph mgr module enable prometheus` |
| `ceph-exporter` daemon | Every host | 9926 (`exporter_http_port`, per the Umbrella option source) | Deployed by cephadm |

Since the `ceph-exporter` daemon exists, the `prometheus` module no longer exports the per-daemon performance counters by
default. Re-enable them with `exclude_perf_counters` set to `false` if your dashboards need them.

## Enable the mgr module

```bash
ceph mgr module enable prometheus
ceph config set mgr mgr/prometheus/server_addr 0.0.0.0
ceph config set mgr mgr/prometheus/server_port 9283
ceph config set mgr mgr/prometheus/scrape_interval 15
```

The module listens on all IPv4 and IPv6 addresses on the host by default. Limit `server_addr` to the monitoring network
when the mgr host is reachable from elsewhere. The 21.2.2 documentation says the scrape interval should match the
Prometheus configuration.

Other module options from the documentation:

| Option | Purpose |
|---|---|
| `rbd_stats_pools` | Pools whose RBD image stats are exported. Comma list or `*`. |
| `rbd_stats_pools_refresh_interval` | How often the pool list is rebuilt. |
| `cache` | Enable caching of metrics between scrapes. |
| `stale_cache_strategy` | `return` or `fail` when the cache is stale. |
| `standby_behaviour` | `default`, `error` or other values for standby mgrs. |
| `standby_error_status_code` | HTTP status returned by a standby when `standby_behaviour` is `error`. |
| `exclude_perf_counters` | `true` by default; set `false` to export daemon counters. |

```bash
ceph config set mgr mgr/prometheus/rbd_stats_pools "rbd-fast,rbd-archive"
ceph config set mgr mgr/prometheus/exclude_perf_counters false
```

## Scrape

Scrape the active mgr at its address and port. The `ceph` job in the Prometheus configuration uses the default metrics
path, `/metrics`:

```yaml
scrape_configs:
  - job_name: ceph
    static_configs:
      - targets: ['mgr-host-01:9283']
```

The mgr that is active answers. Standby mgrs answer according to `standby_behaviour`; a scrape against a standby can
return an error or an empty body, which is expected.

Check the endpoint directly:

```bash
MGR_HOST=mgr-host-01
curl -sS "http://$MGR_HOST:9283/metrics" | head -n 20
```

Illustrative output:

```text
# HELP ceph_health_status Cluster health status
# TYPE ceph_health_status untyped
ceph_health_status 0.0
```

Metric names are the Ceph counter names with `.`, `-` and `::` replaced by `_`, prefixed with `ceph_`. Every daemon
metric carries a `ceph_daemon` label such as `osd.0` or `mds.<name>`.

> **UNVERIFIED** — the exact set of metric names and labels in 21.2.2. The page
> [Prometheus module](https://docs.ceph.com/en/umbrella/mgr/prometheus/) documents the naming rule; the metric list
> itself is generated at runtime. Check `curl` output on a test cluster before writing alert rules.

## ceph-exporter

ceph-exporter runs on each host, reads the local daemon sockets (`exporter_sock_dir`, default `/var/run/ceph/`), and
serves metrics on `exporter_http_port` (default 9926) on `exporter_addr` (default `0.0.0.0`). Its settings are the
`exporter_*` options in `src/common/options/ceph-exporter.yaml.in`.

Cephadm's Prometheus configuration discovers ceph-exporter targets from the mgr service-discovery endpoint on port 8765
(`/sd/prometheus/sd-config?service=ceph-exporter`), as in the [monitoring service docs](https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/).

```bash
curl -sS "http://$OSD_HOST:9926/metrics" | grep -c '^ceph_'
```

Use ceph-exporter for per-daemon performance counters on large clusters. The mgr module stays responsible for cluster
state.

## Alerts and dashboards

The monitoring pages cover alert rules and Grafana dashboards: [alerts](../monitoring/alerts.md) and
[dashboards](../monitoring/dashboards.md).

## Official references

- <https://docs.ceph.com/en/umbrella/mgr/prometheus/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/>
- <https://docs.ceph.com/en/umbrella/mgr/dashboard/>
