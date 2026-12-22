---
title: "Dashboard REST API: login, versions, errors"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Dashboard REST API: login, versions, errors

The mgr module `dashboard` serves this API next to the web interface. To install the dashboard, see [Ceph Dashboard](../monitoring/dashboard.md). For paths, see [Endpoints](dashboard-endpoints.md).

## Find the active mgr

```bash
ceph mgr services
```

```json
{"dashboard": "https://10.10.10.11:8443/"}
```

Only the active mgr serves the API. By default a standby answers with a redirect to the active one. A client that follows a redirect can turn a POST into a GET, so do not follow it blindly: read `Location` and use that host, or put a load balancer in front that checks for HTTP 200. The cephadm [mgmt-gateway](https://docs.ceph.com/en/umbrella/cephadm/services/mgmt-gateway/) does this.

## Create a user for the tool

```bash
umask 077
openssl rand -base64 24 > api-monitor.pass
ceph dashboard ac-user-create api-monitor -i api-monitor.pass read-only
```

The output contains the password **hash**. Do not log it. See [Dashboard accounts](../security/dashboard-accounts.md).

## Log in

```bash
API=https://ceph-mon-01.example.com:8443
umask 077
jq -n --arg u api-monitor --rawfile p api-monitor.pass '{username: $u, password: ($p | rtrimstr("\n"))}' > login.json
TOKEN=$(curl -sS --fail-with-body --cacert ca.pem -X POST "$API/api/auth" -H 'Accept: application/vnd.ceph.api.v1.0+json' -H 'Content-Type: application/json' -d @login.json | jq -r .token)
printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" > api.curl
rm login.json
```

The file `api.curl` keeps the token out of the process list. The answer, with the permissions of the role:

```json
{
  "token": "REPLACE_WITH_TOKEN",
  "username": "apiadmin",
  "permissions": {"cephfs": ["create", "delete", "read", "update"], "osd": ["create", "delete", "read", "update"]},
  "pwdExpirationDate": null,
  "sso": false,
  "pwdUpdateRequired": false
}
```

Then call an endpoint:

```bash
curl -sS --fail-with-body --cacert ca.pem -K api.curl -H 'Accept: application/vnd.ceph.api.v1.0+json' "$API/api/health/get_cluster_capacity"
```

```json
{"total_avail_bytes": 31678414848, "total_bytes": 32212254720, "total_used_raw_bytes": 533839872}
```

Never use `curl -k`. It sends the password to anyone who answers.

## Token lifetime

| Action | How |
|---|---|
| Default | 8 hours (28800 s), from the `exp` field of the token |
| Read or change it | `ceph dashboard get-jwt-token-ttl`, `ceph dashboard set-jwt-token-ttl 3600` |
| Shorter for one login | Field `ttl` in the login body, in **hours**. Tentacle and later |
| Check a token | `POST /api/auth/check?token=...`. The token gets into logs this way. Better call a cheap endpoint and look for 401 |
| Revoke | `POST /api/auth/logout` with body `{}` |

There is no refresh. Log in again after a 401. Reuse one token for many calls: each login costs a bcrypt check and writes to the monitor's store.

`curl -X POST` without a body gets `411 Length Required`. Add `-d '{}'`.

```bash
curl -sS --cacert ca.pem -K api.curl -X POST -H 'Accept: application/vnd.ceph.api.v1.0+json' -H 'Content-Type: application/json' -d '{}' "$API/api/auth/logout"
```

```json
{"redirect_url": "#/login"}
```

## Version header

**Every request needs** `Accept: application/vnd.ceph.api.vMAJOR.MINOR+json`. The version belongs to the endpoint, not to the Ceph release. Most are `1.0`; the [endpoint page](dashboard-endpoints.md#endpoints-that-are-not-version-10) lists the others.

| You send | Endpoint is 1.1 | Endpoint is 2.0 |
|---|---|---|
| `v1.0` | 200 | 415 |
| `v1.1` | 200 | 415 |
| `v1.2` | 415 | 415 |
| `v2.0` | 415 | 200 |

The major number must match, and your minor number must not be higher than the server's. The response names the version in `Content-Type`.

```json
{"status": "415 Unsupported Media Type", "detail": "Incorrect version: endpoint is '2.0', client requested '1.0'", "request_id": "7fdb6f0a-7243-4de9-a36b-983db208b31d"}
```

Without the header, or with `Accept: application/json`, 19.2.3 answers `415 ... Unable to find version in request header`. The Umbrella specification also lists `application/json` as a response type, but the check in the 21.2.2 source is the same. Always send the versioned header.

## Roles

Authorization is by scope (`osd`, `pool`, `rbd-image`, ...) and permission (`read`, `create`, `update`, `delete`).

| Role | Use for |
|---|---|
| `read-only` | Reports and inventory. It can also read the user list |
| `block-manager` | RBD images, mirroring, iSCSI |
| `pool-manager`, `cephfs-manager`, `rgw-manager` | One service each |
| `cluster-manager` | Hosts, OSDs, monitors, configuration |
| `administrator` | Do not give this to tools |

For less, make a [custom role](../security/dashboard-accounts.md#custom-role). A `read-only` user that tried `POST /api/pool` got:

```json
{"status": "403 Forbidden", "detail": "You don't have permissions to access that resource", "request_id": "b5a1c45c-5550-45cb-80d9-1c600e7ea85c"}
```

## Slow operations: 202 and tasks

Creating pools and images, and many deletions, run as tasks. If a task needs more than about 5 seconds, the API returns **202** and the task continues. The lab got 202 for a new pool and for a new image:

```json
{"name": "pool/create", "metadata": {"pool_name": "api-pool"}}
```

202 is not success. Poll `GET /api/task?name=pool/create` and find the entry with the same `metadata` in `finished_tasks`. Then check `success` and `exception`:

```json
{
  "name": "rbd/delete",
  "metadata": {"image_spec": "api-pool/img1"},
  "duration": 0.008,
  "success": false,
  "exception": {"detail": "(404, 'Image not found')", "code": 404, "status": 404}
}
```

Finished tasks are kept for 60 seconds (the newest 10 stay longer), so poll every few seconds. Also, all tasks are lost if the mgr fails over. After a timeout, read the object itself (`GET /api/pool/NAME`) before you try again.

## Errors

| HTTP | Seen in the lab (19.2.3) | What to do |
|---|---|---|
| 400 at `/api/auth` | `"code": "invalid_credentials"` | Wrong user, wrong password or a disabled account. It is **not** 401. Do not retry: 10 failures lock the account (`ACCOUNT_LOCKOUT_ATTEMPTS`) |
| 400 elsewhere | `{"detail": "[errno 2] RBD image not found ...", "component": "rbd", ...}` | Ceph refused the operation. Read `detail` |
| 401 | `You are not authorized to access that resource` | No token, expired or logged out. Log in once |
| 403 | `You don't have permissions ...` | Role |
| 404 | `The path 'No such pool' was not found.` | Object or path does not exist |
| 411 | `Client must specify Content-Length` | Send a body |
| 415 | See above | Version header |
| 500 | `The server encountered an unexpected condition ...` | Often a **missing field in the body** or a broken token. Compare with `openapi.yaml`, then look in the mgr log |
| 202 | Task body | Poll |

Successful status codes: 200 (read), 201 (created), 204 (deleted, empty body).

Some create calls repeat without an error. A second `POST /api/pool` with the same name returned 201 with `null`. Do not use the status code to find out if you created the object.

## API documentation in the dashboard

The interactive documentation is at `/docs` of the dashboard, and the specification at `/docs/openapi.json`. The specification of your release is in the Ceph source: `src/pybind/mgr/dashboard/openapi.yaml`.

## Official references

- [Ceph RESTful API](https://docs.ceph.com/en/umbrella/mgr/ceph_api/)
- [Dashboard](https://docs.ceph.com/en/umbrella/mgr/dashboard/)
