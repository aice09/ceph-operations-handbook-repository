---
title: "RGW Admin Ops API"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RGW Admin Ops API

This API manages S3 users, keys, caps, quotas, rate limits, buckets and usage over HTTP. Every gateway serves it under `/admin` (`rgw_admin_entry`). It is a **management** API: do not expose it to S3 clients.

## Prepare a user

Requests use the same signature as S3. The user needs admin **caps**. Give only the ones the tool needs:

```bash
umask 077
radosgw-admin user create --uid=ops-api --display-name="Provisioning tool" --max-buckets=-1 > ops-api.json
radosgw-admin caps add --uid=ops-api --caps="users=read,write;buckets=read;usage=read"
```

| Cap | Allows |
|---|---|
| `users` | Users, keys, caps, quotas. `write` can give **itself** more caps, so treat such a key like `client.admin` for RGW |
| `buckets` | Bucket information, ownership, deletion |
| `usage` | Usage log |
| `info` | `/admin/info` |
| `ratelimit` | Rate limits. `users` is not enough |
| `accounts` | Accounts |
| `metadata`, `mdlog`, `datalog`, `bilog`, `zone` | Internals and multisite. Not for tools |
| `user-info-without-keys` | Reads users but leaves out the secret keys. Prefer it to `users=read` for reports |

`users=read` returns the **secret keys** of all users.

In multisite, send writes to a gateway of the master zone.

## Sign a request with curl

curl 7.75 and later sign with SigV4. Keep the key in a file:

```bash
RGW=https://s3.example.com
umask 077
jq -r '.keys[0] | "user = \"\(.access_key):\(.secret_key)\"\naws-sigv4 = \"aws:amz:us-east-1:s3\""' ops-api.json > ops.curl
curl -sS --fail-with-body -K ops.curl "$RGW/admin/info"
```

```json
{"info": {"storage_backends": [{"name": "rados", "cluster_id": "46009105-8e60-4732-8e77-f5e9ba03debd"}]}}
```

Two traps:

- Encode `=` and spaces inside values (`%3D`, `%20`). `user-caps=usage=read` gives `403 SignatureDoesNotMatch`; `user-caps=usage%3Dread` works.
- Do not send a signed body to admin calls; see [Quotas](#quotas).

## Sign a request with Python

```python
import requests
from botocore.auth import S3SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials

RGW = "https://s3.example.com"
creds = Credentials(access_key, secret_key)  # read them from your secret store

def admin(method, resource, **params):
    req = AWSRequest(method=method, url=f"{RGW}/admin/{resource}", params=params)
    S3SigV4Auth(creds, "s3", "us-east-1").add_auth(req)
    r = requests.request(method, req.prepare().url, headers=dict(req.headers), timeout=30)
    if not r.ok:
        raise RuntimeError(f"{r.status_code} {r.json().get('Code')}")
    return r.json() if r.content else None

print(admin("GET", "bucket", uid="app01"))
print(admin("GET", "user", **{"uid": "app01", "quota": "", "quota-type": "user"}))
```

```text
Lab output (19.2.3)
['b-promoted', 'logs', 'ms-demo', 'nolock', 'reports']
{'enabled': True, 'check_on_raw': False, 'max_size': 10737418240, 'max_size_kb': 10485760, 'max_objects': 1000}
```

Use `S3SigV4Auth`. The general `SigV4Auth` class gave `403 SignatureDoesNotMatch`.

## Users

```bash
curl -sS -K ops.curl "$RGW/admin/user?list"
curl -sS -K ops.curl -X PUT "$RGW/admin/user?uid=newuser&display-name=New%20User&max-buckets=10"
curl -sS -K ops.curl -X POST "$RGW/admin/user?uid=newuser&suspended=1"
```

```json
{"keys": ["sync", "dashboard", "reader", "app01", "ops-api"], "truncated": false, "count": 5}
```

The answer of the `PUT` contains the new key. Store it and do not log it:

```json
{
  "user_id": "newuser",
  "display_name": "New User",
  "suspended": 0,
  "max_buckets": 10,
  "keys": [{"user": "newuser", "access_key": "REPLACE_WITH_ACCESS_KEY", "secret_key": "REPLACE_WITH_SECRET_KEY", "active": true}],
  "caps": [],
  "type": "rgw"
}
```

| Call | Cap |
|---|---|
| `GET /admin/user?uid=U` | `users=read` or `user-info-without-keys=read` |
| `PUT /admin/user?uid=U&display-name=N` (create) | `users=write` |
| `POST /admin/user?uid=U` (change) | `users=write` |
| `PUT /admin/user?key&uid=U` (add a key) | `users=write` |
| `DELETE /admin/user?key&access-key=K` | `users=write` |
| `PUT` and `DELETE /admin/user?caps&uid=U&user-caps=...` | `users=write` |
| `DELETE /admin/user?uid=U` | `users=write` |

`GET /admin/user?list` worked in the lab with `users=read`. The documentation of 21.2.2 does not describe it.

> **Warning** — `DELETE /admin/user?uid=U&purge-data=true` deletes all buckets and objects of the user, without a second question. Without `purge-data`, a user with buckets is refused.

## Quotas

Send the values as query parameters:

```bash
curl -sS -K ops.curl -X PUT "$RGW/admin/user?quota&uid=newuser&quota-type=user&enabled=true&max-size-kb=1048576&max-objects=1000"
curl -sS -K ops.curl "$RGW/admin/user?quota&uid=newuser&quota-type=user"
```

```json
{"enabled": true, "check_on_raw": false, "max_size": 1073741824, "max_size_kb": 1048576, "max_objects": 1000}
```

The documentation also describes a JSON body. In 19.2.3, a body with a signed checksum was refused with `501 NotImplemented`. It worked when the checksum was not signed:

```bash
curl -sS -K ops.curl -X PUT "$RGW/admin/user?quota&uid=newuser&quota-type=user" -H 'x-amz-content-sha256: UNSIGNED-PAYLOAD' -H 'Content-Type: application/json' -d '{"enabled": true, "max_size_kb": 1048576, "max_objects": 1000}'
```

`quota-type=bucket` sets the limit for each bucket of the user.

## Buckets and usage

```bash
curl -sS -K ops.curl "$RGW/admin/bucket?uid=app01"
curl -sS -K ops.curl "$RGW/admin/bucket?bucket=logs&stats=true"
curl -sS -K ops.curl "$RGW/admin/usage?uid=app01&show-entries=false"
```

`usage` is empty (`{"entries":[],"summary":[]}`) until the [usage log](../storage/rgw/users-buckets.md#usage-accounting) is on.

> **STOP — CONFIRM**
> `DELETE /admin/bucket?bucket=B&purge-objects=true` deletes all objects for good. Check the owner and the object count with `stats=true` before the call. It needs `buckets=write`; do not give that cap to a tool that does not delete.

```bash
curl -sS -K ops.curl "$RGW/admin/bucket?bucket=old-logs&stats=true"
curl -sS -K ops.curl -X DELETE "$RGW/admin/bucket?bucket=old-logs"
```

The second command without `purge-objects` removes an empty bucket only.

## Errors

The body is JSON: `{"Code":"NoSuchUser","Message":"","RequestId":"tx...","HostId":"..."}`. Log the `RequestId`; it is also in the gateway log.

| HTTP | Code | Cause in the lab |
|---|---|---|
| 400 | `InvalidCapability` | Unknown cap name |
| 403 | `AccessDenied` | Cap missing, or no signature |
| 403 | `SignatureDoesNotMatch` | Encoding of the URL, or a wrong secret |
| 404 | `NoSuchUser`, `NoSuchBucket` | |
| 409 | `UserAlreadyExists` | `PUT` for an existing user |
| 501 | `NotImplemented` | Signed request body |

A `409` after a timeout means that the first try worked. Read the user, then continue.

Gateways cache user data, so a new cap can need some seconds to work.

## Differences by release

| Function | 19.2 | 20.2 | 21.2 |
|---|---|---|---|
| Users, keys, quotas, buckets, usage, `info`, rate limits | Yes | Yes | Yes |
| `/admin/account` | Not in the documentation | Yes | Yes |
| Rate limits for list and delete operations | No | No | Yes |
| `/admin/dedup` | No | No | Yes. `op=exec` changes stored data. Not tested here; read the [dedup page](https://docs.ceph.com/en/umbrella/radosgw/s3_objects_dedup/) first |

## Official references

- [Admin operations](https://docs.ceph.com/en/umbrella/radosgw/adminops/)
- [Admin guide: capabilities](https://docs.ceph.com/en/umbrella/radosgw/admin/)
