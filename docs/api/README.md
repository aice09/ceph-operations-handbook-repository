---
title: "Ceph APIs"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Ceph APIs

Ceph has three HTTP APIs. Two manage the cluster. One carries data. Keep them on separate networks and give them separate credentials.

| API | Type | Runs in | Path | Login | Page |
|---|---|---|---|---|---|
| Dashboard REST API | **Management** of the whole cluster | Active mgr | `https://MGR:8443/api/...` | Dashboard user, JWT token | [Use](dashboard-rest-api.md), [endpoints](dashboard-endpoints.md) |
| RGW Admin Ops API | **Management** of S3 users, quotas, buckets | Every RGW | `https://RGW/admin/...` | S3 key of a user with admin caps, signed requests | [Admin Ops](rgw-admin-ops.md) |
| S3 API | **Data** | Every RGW | `https://RGW/BUCKET/KEY` | S3 key, signed requests | [S3](s3-api.md) |

[Automation examples](automation-examples.md) has tested scripts.

## Which one to use

| Task | API |
|---|---|
| Health, capacity, OSD state for a tool | Dashboard REST API. For monitoring use [Prometheus](../monitoring/prometheus-grafana.md): it has history and needs no login |
| Create pools, RBD images, subvolumes from a portal | Dashboard REST API |
| Create S3 users and quotas from a portal | Admin Ops API. It works on all gateways and does not depend on the mgr |
| Read and write objects | S3 API, with an SDK |
| A script on an admin host | The CLI with `--format json`. It has more functions than the APIs |

The Swift API of RGW and the IAM/STS/SNS APIs are not covered here.

## Protect the management APIs

- Block `/admin` on the public load balancer. Admin Ops shares the port and the host name with S3, so a leaked key with admin caps works from everywhere otherwise. You can also run separate gateways with `rgw_enable_apis` without `admin` for clients.
- Open the dashboard port only to admin networks.
- Give each tool its own user with the smallest [role](dashboard-rest-api.md#roles) or [caps](rgw-admin-ops.md#prepare-a-user).
- Use TLS always. Passwords, tokens and new secret keys are in the bodies.
- Do not log request headers or bodies.

## Official references

- [Ceph RESTful API](https://docs.ceph.com/en/umbrella/mgr/ceph_api/)
- [Admin Ops](https://docs.ceph.com/en/umbrella/radosgw/adminops/)
- [S3 API](https://docs.ceph.com/en/umbrella/radosgw/s3/)
