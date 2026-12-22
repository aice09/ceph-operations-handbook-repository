---
title: "Shipped Grafana dashboards and the cephadm monitoring stack"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (dashboard titles from monitoring/ceph-mixin/dashboards_out in the 21.2.2 tree)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Shipped Grafana dashboards and the cephadm monitoring stack

> **SAFE** — read-only reference. The deploy commands in the last section create monitoring daemons; they do not touch OSDs or data.

## The monitoring stack

cephadm can deploy a monitoring stack that the Ceph Dashboard uses: Prometheus (scraping the mgr `prometheus`
module), Alertmanager, Grafana, and node-exporter. Loki and Alloy are available for centralised logs
(see [logging](logging.md)). Source: `doc/cephadm/services/monitoring.rst`.

```mermaid
flowchart LR
    subgraph Ceph
        M[mgr prometheus module :9283]
        E[ceph-exporter daemons]
    end
    NE[node-exporter] --> P[Prometheus]
    M --> P
    E --> P
    P --> A[Alertmanager]
    P --> G[Grafana]
    G --> D[Shipped dashboards]
    A --> N[Notification receivers]
```

Deploy the stack with the orchestrator, one service at a time:

```bash
ceph orch apply prometheus
ceph orch apply grafana
ceph orch apply alertmanager
ceph orch apply node-exporter
```

`ceph orch apply grafana` appears in the upstream monitoring page. The other three names follow the same pattern;
check them against your release with `ceph orch ls` before you rely on them.

**UNVERIFIED** — the exact service names `prometheus`, `alertmanager` and `node-exporter` in `ceph orch apply`. Confirm
with `ceph orch apply --help` on a test cluster.

Security of the stack (TLS and credentials) is off by default. The cephadm setting `mgr/cephadm/secure_monitoring_stack`
turns it on, and `ceph orch prometheus set-credentials` and `ceph orch alertmanager set-credentials` change the
default `admin`/`admin` login. Do not leave the default credentials in place. See
[hardening](../security/hardening.md).

## Dashboard files shipped in ceph-mixin

The ceph-mixin (`monitoring/ceph-mixin/dashboards_out/`) ships 24 Grafana dashboards. The table gives the title Grafana
shows and the file name.

| Area | Title (as shown in Grafana) | File |
|---|---|---|
| Cluster | Ceph Cluster - Overview | `ceph-cluster.json` |
| Cluster | Ceph Cluster - Advanced | `ceph-cluster-advanced.json` |
| Cluster | Ceph - Multi-cluster | `multi-cluster-overview.json` |
| Cluster | Ceph Application - Overview | `ceph-application-overview.json` |
| OSDs | Ceph OSDs - Overview | `osds-overview.json` |
| OSDs | Ceph OSD - Device Overview | `osd-device-details.json` |
| Pools | Ceph Pools - Overview | `pool-overview.json` |
| Pools | Ceph Pool - Details | `pool-detail.json` |
| Hosts | Ceph Hosts - Overview | `hosts-overview.json` |
| Hosts | Ceph Host - Details | `host-details.json` |
| Hosts | Ceph - Node Exporter | `node-exporter.json` |
| Hardware | Ceph Hardware - Overview | `hardware.json` |
| Hardware | Ceph Hardware - Cluster-Wide Compression | `ceph-hardware-compression.json` |
| Filesystem | Ceph Filesystem - Overview | `cephfsdashboard.json` |
| Filesystem | Ceph - Filesystem Subvolume Overview | `cephfs-subvolume.json` |
| Object (RGW) | Ceph Object - Overview | `radosgw-overview.json` |
| Object (RGW) | Ceph Object - Instance Details | `radosgw-detail.json` |
| Object (RGW) | Ceph Object - Sync Overview | `radosgw-sync-overview.json` |
| Object (RGW) | Ceph Object - S3 Analytics | `rgw-s3-analytics.json` |
| Block (RBD) | Ceph Block - Overview | `rbd-overview.json` |
| Block (RBD) | Ceph Block - Details | `rbd-details.json` |
| NVMe-oF | Ceph NVMe-oF Gateways - Overview | `ceph-nvmeof.json` |
| NVMe-oF | Ceph NVMe-oF Gateways - Performance | `ceph-nvmeof-performance.json` |
| SMB | Ceph SMB - Overview | `smb-overview.json` |

Counts: 24 files, one per row above.

## Using the dashboards

1. Open Grafana and check the data source points at the Prometheus that scrapes the mgr module.
2. Start with **Ceph Cluster - Overview** for health, capacity and I/O, then drill down into the area dashboard.
3. Compare a dashboard's panels against the metric names in [metrics guide](metrics-guide.md) if a panel is empty. An
   empty panel usually means the metric is absent (module disabled, or the daemon type not deployed), not that the
   cluster is healthy.
4. Use the **Multi-cluster** dashboard only when several clusters report to the same Prometheus; every query uses the
   `cluster` label.

**UNVERIFIED** — which dashboards are provisioned automatically by cephadm in each release. The shipped files are
present in the 21.2.2 tree; whether your Grafana loads them depends on how it was deployed.

## Dashboard access from the Ceph Dashboard

The Ceph Dashboard (mgr `dashboard` module) embeds Grafana panels when Grafana is configured. Set the Grafana URL with
the dashboard settings in [dashboard](https://docs.ceph.com/en/umbrella/mgr/dashboard/). That page covers the
configuration keys; check them with `ceph dashboard get-grafana-api-url` on your release before use.

**UNVERIFIED** — the `ceph dashboard get-grafana-api-url` command name. Confirm against the dashboard command table
before use.

## Related

- [Alerts](alerts.md) for the rules that drive Grafana alert panels.
- [Metrics guide](metrics-guide.md) for the metric names used by the panels.
- [Logging](logging.md) for Loki and Alloy log dashboards.
