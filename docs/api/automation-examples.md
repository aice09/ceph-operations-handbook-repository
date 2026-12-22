---
title: "API automation examples"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# API automation examples

Both scripts were run against 19.2.3.

| Script | API | Needs |
|---|---|---|
| [`dashboard_client.py`](../../examples/api/dashboard_client.py) | Dashboard REST | `requests`, a `read-only` user |
| [`s3_smoke_test.py`](../../examples/api/s3_smoke_test.py) | S3 | `boto3`, a test user |

## Cluster report

```bash
export CEPH_DASHBOARD_URL=https://ceph-mon-01.example.com:8443
export CEPH_DASHBOARD_USER=api-monitor
export CEPH_DASHBOARD_PASSWORD_FILE=/etc/ceph-tools/api-monitor.pass
export REQUESTS_CA_BUNDLE=/etc/ceph-tools/ca.pem
python3 examples/api/dashboard_client.py
```

```text
Lab output (19.2.3), trimmed
health    HEALTH_WARN
          POOL_APP_NOT_ENABLED: 1 pool(s) do not have an application enabled
          TOO_MANY_PGS: too many PGs per OSD (378 > max 250)
capacity  2.1% raw used of 0.03 TiB
osds      3 total, 3 up, 3 in
pool      .mgr replicated size=3 pg_num=1
pool      ecpool erasure size=3 pg_num=1
```

The exit code is 0 for `HEALTH_OK`, 1 for `HEALTH_WARN`, and 2 for `HEALTH_ERR` or an API failure. A wrong password gives:

```text
Lab output (19.2.3)
error: POST /api/auth: HTTP 400: Invalid credentials
```

## Use the client in your own tool

The class logs in, sends the version header, reports errors with the server's text, waits for tasks and logs out.

```python
from dashboard_client import Dashboard

with Dashboard(url, "provisioner", password) as api:
    api.call("POST", "/api/block/image", json={"pool_name": "rbd-prod", "name": "vm-10", "size": 100 * 2**30})
    images = api.call("GET", "/api/block/image", version="2.0", params={"pool_name": "rbd-prod", "limit": -1})
```

The lab ran this with a pool and an image: create, list and delete.

## Rules for automation

1. **Read before you write.** Check if the object exists and matches. A timeout does not tell you if a call worked, and some create calls return success for an object that already exists.
2. **Limit retries.** Retry on connection errors, 5xx and `SlowDown`, with growing waits. Never retry a failed login: 10 failures lock the dashboard account.
3. **Set a timeout on every call.** A cluster without quorum can leave a call hanging.
4. **Check health before a change.** Stop if there are checks that your tool does not know. `HEALTH_OK` alone does not make a change safe.
5. **Never delete by default.** Move RBD images to the trash. Ask a person before a pool, user or bucket is deleted.
6. **Reuse the token**, and log out at the end.
7. **Plan for a mgr failover.** The active address changes. Read it again with `ceph mgr services`, or use a proxy that checks for HTTP 200.
8. **Pin and test.** Before an upgrade, [compare the specifications](dashboard-endpoints.md#compare-two-releases-yourself) and run your tool against a test cluster of the new release.
9. **Keep secrets in files with mode 0600 or in a secret store.** Not in arguments, code or logs.

## Create an S3 tenant

The steps for a portal, with the `admin()` function from [Admin Ops](rgw-admin-ops.md#sign-a-request-with-python):

```python
def ensure_tenant(uid, name, max_gib):
    try:
        user = admin("GET", "user", uid=uid)
    except RuntimeError as e:
        if "NoSuchUser" not in str(e):
            raise
        user = admin("PUT", "user", **{"uid": uid, "display-name": name, "max-buckets": 10})
    admin("PUT", "user", **{
        "quota": "", "uid": uid, "quota-type": "user",
        "enabled": "true", "max-size-kb": max_gib * 1024**2, "max-objects": -1,
    })
    return user["keys"][0]
```

It can run again without harm. If the user already exists, the quota is set again and the first key is returned. The two calls were run separately in the lab, not as this function.

## Official references

- [Ceph RESTful API](https://docs.ceph.com/en/umbrella/mgr/ceph_api/)
- [Admin operations](https://docs.ceph.com/en/umbrella/radosgw/adminops/)
