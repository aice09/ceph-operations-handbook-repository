---
title: "Dashboard REST API"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (endpoints checked against the 21.2.2 OpenAPI file)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Dashboard REST API

> **CAUTION** — the API can change cluster state, including pool, OSD and user operations. Give each automation its own
> dashboard user with the smallest role, and use `POST` and `PUT` only where a change is intended.

## Enable the API

The API is served by the `dashboard` mgr module:

```bash
ceph mgr module enable dashboard
ceph mgr services
```

`ceph mgr services` prints the dashboard URL. The module serves HTTPS; the certificate is set with
`ceph dashboard create-self-signed-cert` or `ceph dashboard set-ssl-certificate` (see the
[dashboard page](https://docs.ceph.com/en/umbrella/mgr/dashboard/)). Do not disable certificate checks in automation;
point the client at the CA instead.

## Authentication

The token comes from `POST /api/auth`. The body takes `username` and `password`, and an optional `ttl` in hours. The
password is read from a file and sent on standard input, so it never appears in the process list:

```bash
DASH_URL=https://dashboard.example.com:8443      # copy the dashboard URL from: ceph mgr services
DASH_USER=automation
DASH_PASS_FILE=/root/dashboard-automation.pass   # mode 600
TOKEN=$(python3 - "$DASH_USER" "$DASH_PASS_FILE" <<'PY' | curl -sS -X POST "${DASH_URL%/}/api/auth" \
    -H "Accept: application/vnd.ceph.api.v1.0+json" \
    -H "Content-Type: application/json" \
    --data-binary @- | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])'
import json, sys
print(json.dumps({"username": sys.argv[1], "password": open(sys.argv[2]).read().strip(), "ttl": 1}))
PY
)
```

The response includes `token`, `permissions`, `pwdExpirationDate`, `sso` and `pwdUpdateRequired`. Pass the token on each
request:

```bash
curl -sS -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.ceph.api.v1.0+json" "${DASH_URL%/}/api/health/minimal"
```

End a session with `POST /api/auth/logout`. Check a token with `POST /api/auth/check`.

The example in [examples/api/dashboard-api.sh](../../examples/api/dashboard-api.sh) uses the same pattern.

## Versioned media type

Every endpoint is versioned through the `Accept` header:

```text
Accept: application/vnd.ceph.api.v1.0+json
```

The upstream docs state that the server answers `415 Unsupported Media Type` when it cannot serve the requested major
version. The 21.2.2 OpenAPI file lists `application/vnd.ceph.api.v1.0+json` on the auth and most other endpoints.

## Endpoints in the 21.2.2 OpenAPI file

The file is `src/pybind/mgr/dashboard/openapi.yaml` in the Umbrella 21.2.2 tree. It defines about 300 paths. The top
level groups are:

| Group | Examples |
|---|---|
| `/api/auth` | `/api/auth`, `/api/auth/check`, `/api/auth/logout` |
| `/api/health` | `/api/health/minimal`, `/api/health/full`, `/api/health/get_cluster_fsid` |
| `/api/cluster` | `/api/cluster`, `/api/cluster/upgrade` (start, pause, resume, status) |
| `/api/osd` | `/api/osd`, `/api/osd/{svc_id}`, `/api/osd/{svc_id}/destroy` |
| `/api/pool` | Pool list and management |
| `/api/monitor` | Monitor status |
| `/api/host` | Host inventory |
| `/api/cephfs` | File systems, subvolumes, snapshot schedules, mirror |
| `/api/block` | RBD images, trash, mirroring, groups |
| `/api/crush_rule`, `/api/erasure_code_profile` | CRUSH rules and EC profiles |
| `/api/user`, `/api/role` | Dashboard users and roles |
| `/api/perf_counters`, `/api/prometheus` | Performance counters and Prometheus integration |
| `/api/task`, `/api/summary` | Background tasks and cluster summary |

Read the schema for an endpoint in the file before you call it. The file lists the request body and the response
schema per method.

```bash
grep -n '^  /api/osd:' -A3 src/pybind/mgr/dashboard/openapi.yaml
```

## Example calls

```bash
# Read: minimal health (GET)
curl -sS -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.ceph.api.v1.0+json" \
    "${DASH_URL%/}/api/health/minimal"

# Read: pools (GET)
curl -sS -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.ceph.api.v1.0+json" \
    "${DASH_URL%/}/api/pool"
```

The `/api/health/minimal` schema in the 21.2.2 OpenAPI file includes top-level objects such as `client_perf`, `df` and `fs_map`. Read the full schema with `grep -n "/api/health/minimal" -A80 src/pybind/mgr/dashboard/openapi.yaml` before writing a parser.

## Selected endpoints and their versions (21.2.2)

Each row was checked against `openapi.yaml` in the 21.2.2 tree: the path and method exist, and the version is one of the
media types that the operation's responses declare. The version is part of the `Accept` header, for example
`application/vnd.ceph.api.v1.1+json` for `GET /api/osd`. Use the version from this table, not the default `v1.0`, when
the table gives another one.

| Method and path | Version | Notes from the specification |
|---|---|---|
| `GET /api/health/minimal` | 1.0 | |
| `GET /api/health/full` | 1.0 | Large response; do not poll it |
| `GET /api/health/snapshot` | 1.0 | |
| `GET /api/health/get_cluster_capacity` | 1.0 | |
| `GET /api/health/get_cluster_fsid` | 1.0 | |
| `GET /api/summary` | 1.0 | |
| `GET /api/monitor` | 1.0 | |
| `GET /api/osd` | 1.1 | |
| `GET /api/osd/{svc_id}` | 1.0 | |
| `GET /api/osd/flags`, `PUT /api/osd/flags` | 1.0 | `PUT` replaces the flag list |
| `GET /api/osd/safe_to_destroy` | 1.0 | |
| `PUT /api/osd/{svc_id}/mark` | 1.0 | Mark an OSD `in`, `out`, `down` or `lost` |
| `POST /api/osd/{svc_id}/scrub` | 1.0 | |
| `POST /api/osd`, `DELETE /api/osd/{svc_id}` | 1.0 | Creates or removes OSDs; use the OSD SOPs instead |
| `GET /api/pool`, `GET /api/pool/{pool_name}` | 1.0 | |
| `POST /api/pool` | 1.0 | The specification names only the `pool` property of the body |
| `PUT /api/pool/{pool_name}`, `DELETE /api/pool/{pool_name}` | 1.0 | |
| `GET /api/crush_rule` | 2.0 | |
| `GET /api/erasure_code_profile` | 1.0 | |
| `GET /api/block/image` | 2.0 | |
| `GET /api/block/image/{image_spec}` | 1.0 | |
| `POST /api/block/image` | 1.0 | Required body fields: `name`, `pool_name`, `size` |
| `PUT /api/block/image/{image_spec}` | 1.0 | |
| `POST /api/block/image/{image_spec}/snap` | 1.0 | |
| `POST /api/block/image/{image_spec}/move_trash` | 1.0 | |
| `DELETE /api/block/image/{image_spec}` | 1.0 | |
| `GET /api/cephfs`, `GET /api/cephfs/{fs_id}`, `GET /api/cephfs/{fs_id}/clients` | 1.0 | |
| `POST /api/cephfs` | 1.0 | |
| `GET`, `POST /api/cephfs/subvolume`, `PUT`, `DELETE /api/cephfs/subvolume/{vol_name}` | 1.0 | `DELETE` takes `subvol_name`, `group_name` and `retain_snapshots` as query parameters |
| `GET`, `POST /api/rgw/user` | 1.0 | |
| `GET /api/rgw/bucket` | 1.1 | |
| `GET /api/host` | 1.3 | |
| `GET /api/host/{hostname}` | 1.2 | |
| `GET /api/service` | 2.0 | |
| `GET /api/task` | 1.0 | |
| `GET /api/cluster_conf` | 1.0 | |
| `GET /api/user` | 1.0 | |

> **UNVERIFIED** — the specification does not say whether `DELETE /api/block/image/{image_spec}` also removes the image's
> snapshots, and how the server handles protected snapshots. Test on a scratch image before you automate image deletion.
> Use `move_trash` in automation, which keeps the image for a delay.

The release-to-release changes in the operation count (for example 314, 415 and 423 operations in 19.2.8, 20.2.6 and
21.2.2) were not re-counted for this page. The 19.2.8 and 20.2.6 specifications are not in the source set used here.

## Writes

Methods `POST`, `PUT` and `DELETE` change state. Before you automate a write:

1. Find the endpoint and its schema in the OpenAPI file.
2. Run the same request against a test cluster.
3. Record the change in the change request, and keep the request body in the record.

## Restful module (removed)

The `restful` module (`ceph restful ...`, its own `/api/...` server and key) was removed in Tentacle. Upstream directs
users to the dashboard API. The `zabbix` module was removed in the same release. Migrate scripts to the dashboard API or
to Prometheus ([metrics](prometheus-metrics-api.md)).

## Official references

- <https://docs.ceph.com/en/umbrella/mgr/ceph_api/>
- <https://docs.ceph.com/en/umbrella/mgr/dashboard/>
- <https://docs.ceph.com/en/umbrella/releases/tentacle/>
