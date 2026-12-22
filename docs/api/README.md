---
title: "Ceph APIs: dashboard, RGW admin, S3, metrics and librados"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (restful mgr module removed in Tentacle)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Ceph APIs

Interfaces for automating and observing a cluster. Pick the page for the interface you need.

| Page | Interface | Use it for |
|---|---|---|
| [Dashboard REST API](dashboard-rest-api.md) | mgr `dashboard` module, `/api` | Cluster status and management through the dashboard |
| [RGW Admin Ops API](rgw-admin-ops-api.md) | RGW `/admin` entry point | Users, buckets, quotas and usage from the gateway |
| [S3 API](s3-api.md) | RGW S3 endpoint | Object clients and the feature support table |
| [Prometheus metrics](prometheus-metrics-api.md) | mgr `prometheus` module, ceph-exporter | Scraping metrics |
| [librados bindings](librados-bindings.md) | librados C, C++, Python | Writing a client against RADOS directly |
| [Automation examples](automation-examples.md) | Dashboard client and S3 smoke test in `examples/api` | Reporting, and checking a gateway after a change |

Runnable examples that read credentials from environment variables are in [examples/api](../../examples/api/README.md).

**Removed interface.** The `restful` mgr module was deprecated in 2020 and removed in Tentacle (20.2.0). Its own
replacement is the dashboard API on this page. Scripts that call `ceph restful` or the `restful` port will fail on
Tentacle and later. See the [Tentacle release notes](https://docs.ceph.com/en/umbrella/releases/tentacle/).

Related: [RGW](../storage/rgw/README.md), [security and CephX](../security/cephx-users-and-caps.md),
[monitoring](../monitoring/README.md), [cheatsheets](../cheatsheets/README.md).
