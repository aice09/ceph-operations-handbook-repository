---
title: "Monitoring and performance measurement"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Monitoring and performance measurement

| Page | Content |
|---|---|
| [Dashboard](dashboard.md) | Enable it, TLS, URL, link to Grafana and Prometheus, when it does not load |
| [Prometheus and Grafana](prometheus-grafana.md) | Manager module and `ceph-exporter`, deployment with cephadm, external Prometheus, scale limits |
| [Alerting](alerting.md) | Shipped alerts by severity, first action for each, Alertmanager receivers, own rules |
| [Metrics guide](metrics-guide.md) | PromQL for latency, PGs, capacity, recovery, BlueStore, RGW, CephFS, network |
| [Benchmarking](benchmarking.md) | `fio`, `rados bench`, `rbd bench`, `iperf3`, device tools, and how results mislead |

## How data flows

```mermaid
flowchart LR
    osd["OSD, MON, MDS, RGW daemons"] -->|"admin socket"| exp["ceph-exporter on each host :9926"]
    osd -->|"reports"| mgr["ceph-mgr prometheus module :9283"]
    node["Host CPU, disk, network"] --> ne["node-exporter :9100"]
    exp --> prom["Prometheus :9095"]
    mgr --> prom
    ne --> prom
    prom --> graf["Grafana :3000"]
    prom --> am["Alertmanager :9093"]
    graf --> dash["Dashboard :8443"]
    prom --> dash
    am --> dash
    am --> pager["E-mail, chat, pager"]
```

The ports are the cephadm defaults.

## What to watch, in order

1. Alerts of severity `critical`. Each needs a person now. See [Alerting](alerting.md).
2. `ceph health detail`. Alerts come from it, but the text has the names of the daemons.
3. Capacity trend. It is the only problem that gets worse while everything is green.
4. OSD latency by daemon. One slow disk slows down all PGs on it.
5. Scrub age and recovery backlog.

Monitoring depends on the manager. If all managers are down, the cluster continues to serve I/O but Prometheus loses the health metrics. The alert `CephMgrPrometheusModuleInactive` covers this case, so make sure that it can reach a person.

## Related pages

- [Performance diagnostics cheatsheet](../cheatsheets/performance.md)
- [Health and status cheatsheet](../cheatsheets/health-status.md)
- [Slow operations runbook](../runbooks/slow-ops.md)
- [Nearfull runbook](../runbooks/nearfull.md)
