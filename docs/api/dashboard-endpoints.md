---
title: "Dashboard REST API: endpoints and differences by release"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Dashboard REST API: endpoints and differences by release

Every path on this page comes from `openapi.yaml` of 19.2.8, 20.2.6 and 21.2.2. "Lab" means that the call was made against 19.2.3. Read [login, versions and errors](dashboard-rest-api.md) first.

The number of operations grows: 314 in 19.2.8, 415 in 20.2.6, 423 in 21.2.2. **No operation that exists in several of these releases changed its version number.** Fields can still be added.

## Setup for the examples

```bash
API=https://ceph-mon-01.example.com:8443
V1='Accept: application/vnd.ceph.api.v1.0+json'
V2='Accept: application/vnd.ceph.api.v2.0+json'
api() { curl -sS --fail-with-body --cacert ca.pem -K api.curl "$@"; }
```

`api.curl` holds the token; see [Log in](dashboard-rest-api.md#log-in).

## Health and capacity

| Call | Version | Releases | Lab |
|---|---|---|---|
| `GET /api/health/minimal` | 1.0 | 19, 20, 21 | Yes |
| `GET /api/health/full` | 1.0 | 19, 20, 21 | Yes |
| `GET /api/health/snapshot` | 1.0 | 20, 21 | No |
| `GET /api/health/get_cluster_capacity` | 1.0 | 19, 20, 21 | Yes |
| `GET /api/health/get_cluster_fsid` | 1.0 | 19, 20, 21 | Yes |
| `GET /api/summary` | 1.0 | 19, 20, 21 | Yes |

```bash
api -H "$V1" "$API/api/health/minimal" | jq '.health.status, (.health.checks[] | {type, severity, message: .summary.message})'
api -H "$V1" "$API/api/health/get_cluster_capacity"
```

```json
{
  "health": {
    "status": "HEALTH_WARN",
    "checks": [
      {
        "severity": "HEALTH_WARN",
        "summary": {"message": "too many PGs per OSD (346 > max 250)", "count": 96},
        "detail": [],
        "muted": false,
        "type": "TOO_MANY_PGS"
      }
    ],
    "mutes": []
  }
}
```

`health/full` returns the complete maps and is large. Do not poll it.

## Monitors

| Call | Version | Releases | Lab |
|---|---|---|---|
| `GET /api/monitor` | 1.0 | 19, 20, 21 | Yes |

```bash
api -H "$V1" "$API/api/monitor" | jq '{quorum: .mon_status.quorum, mons: [.mon_status.monmap.mons[] | {name, addr}], out: [.out_quorum[]?.name]}'
```

## OSDs

| Call | Version | Notes | Lab |
|---|---|---|---|
| `GET /api/osd` | **1.1** | `offset`, `limit`, `search`, `sort`. `limit=-1` returns all | Yes |
| `GET /api/osd/{svc_id}` | 1.0 | | No |
| `GET /api/osd/flags` | 1.0 | | Yes |
| `PUT /api/osd/flags` | 1.0 | Body `flags` is the **complete** list. A flag you leave out is removed | No |
| `GET /api/osd/safe_to_destroy?ids=0` | 1.0 | | Yes |
| `PUT /api/osd/{svc_id}/mark` | 1.0 | Body `action`: `in`, `out`, `down` or `lost`. `lost` gives up the data on the OSD | No |
| `POST /api/osd/{svc_id}/scrub?deep=false` | 1.0 | | No |
| `POST /api/osd`, `DELETE /api/osd/{svc_id}` | 1.0 | Creates or removes OSDs. Use the SOPs instead | No |

```bash
api -H 'Accept: application/vnd.ceph.api.v1.1+json' "$API/api/osd?limit=-1" | jq -r '.[] | [.osd, .up, .in, .osd_stats.num_pgs] | @tsv'
api -H "$V1" "$API/api/osd/safe_to_destroy?ids=0"
```

```json
{"safe_to_destroy": [], "active": [0], "missing_stats": [], "stored_pgs": [], "is_safe_to_destroy": false}
```

Without `limit`, you get only the first page. This is a common cause of wrong counts.

## Pools

| Call | Version | Notes | Lab |
|---|---|---|---|
| `GET /api/pool?attrs=pool_name,size&stats=true` | 1.0 | `attrs` makes the answer small | Yes |
| `GET /api/pool/{pool_name}` | 1.0 | | Yes |
| `POST /api/pool` | 1.0 | Task | Yes |
| `PUT /api/pool/{pool_name}` | 1.0 | Task | No |
| `DELETE /api/pool/{pool_name}` | 1.0 | **No confirmation.** Only `mon_allow_pool_delete` protects the pool | Yes |
| `GET /api/crush_rule` | **2.0** | | Yes |
| `GET /api/erasure_code_profile` | 1.0 | | Yes |

```bash
api -H "$V1" "$API/api/pool?attrs=pool_name,type,size,pg_num"
api -H "$V1" -H 'Content-Type: application/json' -X POST "$API/api/pool" -d '{"pool": "app-data", "pool_type": "replicated", "pg_num": 32, "size": 3, "application_metadata": ["rbd"]}'
```

```json
[
  {"pool_name": ".mgr", "type": "replicated", "size": 3, "pg_num": 1},
  {"pool_name": "ecpool", "type": "erasure", "size": 3, "pg_num": 1}
]
```

`openapi.yaml` describes the body of `POST /api/pool` only as `pool`. The other fields above worked in 19.2.3 but are not in the specification. Test them on your release.

## RBD

`image_spec` is `pool/image` or `pool/namespace/image`, with each `/` written as `%2F`.

| Call | Version | Notes | Lab |
|---|---|---|---|
| `GET /api/block/image?pool_name=P&limit=-1` | **2.0** | List of `{value: [images], pool_name}` for each pool | Yes |
| `GET /api/block/image/{image_spec}` | 1.0 | `omit_usage=true` is faster | Yes |
| `POST /api/block/image` | 1.0 | `pool_name`, `name`, `size` (bytes) are required. Task | Yes |
| `PUT /api/block/image/{image_spec}` | 1.0 | Resize, rename, mirroring. 21 adds `schedule_level` | No |
| `POST /api/block/image/{image_spec}/snap` | 1.0 | `snapshot_name`, `mirrorImageSnapshot` | Yes |
| `POST /api/block/image/{image_spec}/move_trash` | 1.0 | `delay` in seconds | No |
| `DELETE /api/block/image/{image_spec}` | 1.0 | See the warning | Yes |

> **Warning** — `DELETE` on an image also deletes its **snapshots**, protected ones too. The CLI `rbd rm` refuses that. In the lab, an image with a snapshot was gone after one call (`204`). The 21.2.2 source does the same. Use `move_trash` in tools.

```bash
api -H "$V1" -H 'Content-Type: application/json' -X POST "$API/api/block/image" -d '{"pool_name": "rbd-prod", "name": "vm-10", "size": 107374182400}'
api -H "$V2" "$API/api/block/image?pool_name=rbd-prod&limit=-1" | jq -r '.[].value[] | [.name, .size, .disk_usage] | @tsv'
api -H "$V1" -H 'Content-Type: application/json' -X POST "$API/api/block/image/rbd-prod%2Fvm-10/move_trash" -d '{"delay": 604800}'
```

## CephFS

| Call | Version | Notes | Lab |
|---|---|---|---|
| `GET /api/cephfs` | 1.0 | `fs_id` is `id` in this list | Yes |
| `GET /api/cephfs/{fs_id}` | 1.0 | | No |
| `GET /api/cephfs/{fs_id}/clients` | 1.0 | | Yes |
| `POST /api/cephfs` | 1.0 | `name`, `service_spec`. 20 and 21 add `data_pool`, `metadata_pool` | No |
| `GET /api/cephfs/subvolume/{vol_name}?group_name=G` | 1.0 | | Yes |
| `POST /api/cephfs/subvolume` | 1.0 | `vol_name`, `subvol_name`, options | No |
| `PUT /api/cephfs/subvolume/{vol_name}` | 1.0 | `subvol_name`, `size` | No |
| `DELETE /api/cephfs/subvolume/{vol_name}?subvol_name=S` | 1.0 | Deletes data. `retain_snapshots=true` keeps snapshots | No |

```bash
api -H "$V1" "$API/api/cephfs/subvolume/cephfs?group_name=teams" | jq '.[] | {name, quota: .info.bytes_quota, used: .info.bytes_used, state: .info.state}'
```

## RGW through the dashboard

These calls go from the mgr to a gateway with the dashboard's own system user. For S3 user management, the [Admin Ops API](rgw-admin-ops.md) has fewer parts that can fail.

| Call | Version | Notes | Lab |
|---|---|---|---|
| `GET /api/rgw/user` | 1.0 | 20 and 21 add `detailed` | Yes |
| `POST /api/rgw/user` | 1.0 | 20 and 21 add `account_id`, `account_root_user`, `account_policies` | No |
| `GET /api/rgw/bucket` | **1.1** | | Yes |

## Hosts, services, tasks, configuration

| Call | Version | Notes | Lab |
|---|---|---|---|
| `GET /api/host` | **1.3** | 20 and 21 add `include_service_instances` | Yes |
| `GET /api/service` | **2.0** | Needs an orchestrator | No |
| `GET /api/task?name=N` | 1.0 | | Yes |
| `GET /api/cluster_conf` | 1.0 | | No |
| `GET /api/user` | 1.0 | Allowed for `read-only` | Yes |

## Endpoints that are not version 1.0

The same in all three releases, unless the last column says more.

| Version | Endpoints |
|---|---|
| 2.0 | `GET /api/block/image`, `GET /api/crush_rule`, `GET /api/crush_rule/{name}`, `GET /api/service`, NFS export `POST`, `PUT`, `DELETE` |
| 1.3 | `GET /api/host` |
| 1.2 | `GET /api/host/{hostname}` |
| 1.1 | `GET /api/osd`, `GET /api/rgw/bucket` |
| 0.1 (experimental) | `GET` and `PUT /api/cluster`, `PUT /api/daemon/{daemon_name}`, `POST /api/host`, `PUT /api/host/{hostname}`, `GET /api/osd/settings`, `GET /api/nfs-ganesha/cluster`, `/api/feedback*`, `GET /api/hardware/summary` (20 and 21) |

Version 0.1 can change without notice.

## Changes between releases

| Step | Added | Removed |
|---|---|---|
| 19.2.8 to 20.2.6 | 107 operations: RGW 38, NVMe-oF 22, SMB 16, block 14, multi-cluster 9, others 8 | `DELETE /api/cluster/user/{user_entity}`; `GET`, `POST`, `PUT /api/rgw/roles`; `DELETE /api/rgw/roles/{role_name}`; one NVMe-oF listener `DELETE` |
| 20.2.6 to 21.2.2 | 12 operations: CephFS mirroring 5, certificates 3, Prometheus remote write 2, NVMe-oF key 1, SMB QoS 1 | 4 operations for role policies under RGW accounts |

Tools that use the removed calls must change before the upgrade.

### Compare two releases yourself

```python
import sys, yaml

def operations(path):
    paths = yaml.safe_load(open(path))["paths"]
    return {(m.upper(), p) for p, item in paths.items() for m in item if m in ("get", "post", "put", "delete")}

old, new = map(operations, sys.argv[1:3])
for sign, ops in (("-", old - new), ("+", new - old)):
    for method, path in sorted(ops, key=lambda o: o[1]):
        print(sign, method, path)
```

Give it the two `openapi.yaml` files from the Ceph source tags.

## Official references

- [Ceph RESTful API reference](https://docs.ceph.com/en/umbrella/mgr/ceph_api/)
