---
title: "API automation examples"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (endpoints checked against the 21.2.2 OpenAPI file)"
deployment: "any"
verified: "2026-12-23"
---

# API automation examples

Two Python scripts in [examples/api](../../examples/api/README.md) show how to call the dashboard REST API and the RGW S3
API from your own tools. Both read credentials only from environment variables or from a file whose path is in an
environment variable. Neither prints a secret.

| Script | API | Needs | Changes state? |
|---|---|---|---|
| [`dashboard_client.py`](../../examples/api/dashboard_client.py) | Dashboard REST | `requests`, a dashboard user with the `read-only` role | No: it only reads |
| [`s3_smoke_test.py`](../../examples/api/s3_smoke_test.py) | RGW S3 | `boto3`, a test user on a test gateway | Yes: it creates and deletes two test buckets |

> **CAUTION** — run `s3_smoke_test.py` only against a test gateway. It creates buckets, writes objects, sets a bucket
> policy and deletes everything it made at the end.

## Cluster report with the dashboard client

```bash
export CEPH_DASHBOARD_URL=https://ceph-mon-01.example.com:8443
export CEPH_DASHBOARD_USER=api-monitor
export CEPH_DASHBOARD_PASSWORD_FILE=/etc/ceph-tools/api-monitor.pass   # mode 0600
export REQUESTS_CA_BUNDLE=/etc/ceph-tools/ca.pem
python3 examples/api/dashboard_client.py
```

The script logs in with `POST /api/auth`, reads `/api/health/minimal`, `/api/health/get_cluster_capacity`,
`/api/osd` (API version 1.1) and `/api/pool`, prints them, and logs out. The exit code is 0 for `HEALTH_OK`, 1 for
`HEALTH_WARN`, and 2 for `HEALTH_ERR` or an API failure.

Captured output, trimmed:

Lab output (19.2.3), trimmed:

```text
health    HEALTH_WARN
          POOL_APP_NOT_ENABLED: 1 pool(s) do not have an application enabled
          TOO_MANY_PGS: too many PGs per OSD (378 > max 250)
capacity  2.1% raw used of 0.03 TiB
osds      3 total, 3 up, 3 in
pool      .mgr replicated size=3 pg_num=1
pool      ecpool erasure size=3 pg_num=1
```

A wrong password gives an error and exit code 2. Captured output:

Lab output (19.2.3):

```text
error: POST /api/auth: HTTP 400: Invalid credentials
```

> **UNVERIFIED** — the response fields that the script reads from `get_cluster_capacity` (`total_bytes`,
> `total_used_raw_bytes`) and from the `/api/osd` list (`up`, `in`) are not described in the 21.2.2 OpenAPI file, which
> types those responses only as `object`. The capture above shows that they worked on 19.2.3. Check them on your release
> before you depend on the report.

## Use the client in your own tool

The `Dashboard` class logs in, sends the version header, raises an error with the server's text, waits for asynchronous
tasks (HTTP 202) and logs out when the block ends:

```python
from dashboard_client import Dashboard

with Dashboard(url, "provisioner", password) as api:
    api.call("POST", "/api/block/image", json={"pool_name": "rbd-prod", "name": "vm-10", "size": 100 * 2**30})
    images = api.call("GET", "/api/block/image", version="2.0", params={"pool_name": "rbd-prod", "limit": -1})
```

The `version` argument selects the media type. The versions in the table in
[dashboard REST API](dashboard-rest-api.md) must match.

## Rules for automation

1. **Read before you write.** Check whether the object exists and matches what you want. A timeout does not tell you
   whether a call worked.
2. **Limit retries.** Retry connection errors, HTTP 5xx and `SlowDown` with growing waits. Do not retry a failed login
   in a loop; repeated failures can lock the dashboard account.
3. **Set a timeout on every call.** The client sets 30 seconds by default. A cluster without quorum can leave a call
   hanging.
4. **Check health before a change.** Stop if the health report has checks your tool does not know. `HEALTH_OK` alone
   does not make a change safe.
5. **Never delete by default.** Move RBD images to the trash instead, and ask a person before a pool, user or bucket is
   deleted.
6. **Reuse the token** for the session, and log out at the end.
7. **Plan for a mgr failover.** The active mgr, and so its address, can change. Read the URL again with
   `ceph mgr services`, or use a proxy that checks for HTTP 200.
8. **Pin and test.** Before an upgrade, compare the endpoints in the OpenAPI files of the two releases and run your tool
   against a test cluster of the new release ([endpoints and versions](dashboard-rest-api.md)).
9. **Keep secrets in files with mode 0600 or in a secret store.** Never in arguments, code or logs.

## S3 smoke test

`s3_smoke_test.py` runs one check per S3 feature and prints `PASS` or `FAIL` for each. It uses the boto3 credential
chain, so set `AWS_PROFILE`, or `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, and the gateway address:

```bash
export S3_ENDPOINT=https://s3.example.com
export AWS_PROFILE=rgw-test
python3 examples/api/s3_smoke_test.py
```

It exits with 1 if any check failed. The checks cover basic objects with metadata and ranges, multipart upload,
presigned URLs, object tagging, a conditional `PUT`, versioning with delete markers, a lifecycle rule, a bucket policy
with a `Deny`, and object lock with a governance bypass.

> **UNVERIFIED** — this script was not run against a gateway for this page. Run it on a test gateway first. Some checks
> depend on the release: for example, the conditional `PUT` (`IfNoneMatch`) and the object-lock bypass need a gateway
> that supports them. Check the S3 support table in [S3 API compatibility](s3-api.md).

## Official references

- [Ceph RESTful API](https://docs.ceph.com/en/umbrella/mgr/ceph_api/)
- [Dashboard](https://docs.ceph.com/en/umbrella/mgr/dashboard/)
- [Admin operations](https://docs.ceph.com/en/umbrella/radosgw/adminops/)
