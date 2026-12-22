---
title: "RGW Admin Ops API"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RGW Admin Ops API

> **CAUTION** — Admin Ops calls can create and delete users, change keys and quotas, and remove buckets. A user with
> broad caps can do anything an administrator can. Grant the narrowest caps, and call only the endpoints the task needs.

## Entry point and authentication

Admin requests go to a URI that starts with the `rgw_admin_entry` path. Its default is `admin`
(`src/common/options/rgw.yaml.in`). Multisite replication requires the value `admin`, so leave the default in a
multisite deployment. The path is written `/{admin}/...` in the upstream docs.

Requests are authenticated like S3 requests, with AWS Signature Version 4 signed by a RADOS user's key. The user must
hold the required caps. The response format is JSON by default; `format=xml` is also accepted.

```text
GET /admin/info?format=json HTTP/1.1
Host: s3.example.com
```

## Caps

Each endpoint lists the cap it needs. Grant caps with `radosgw-admin caps add`:

```bash
radosgw-admin caps add --uid=ops-reader --caps="users=read;buckets=read;usage=read;info=read"
```

| Cap | Lets the user |
|---|---|
| `info` | Read cluster and endpoint info (`GET /{admin}/info`) |
| `usage` | Read usage, and trim it with write |
| `users` | Read or write users, keys, subusers, quotas (`user-info-without-keys` for read without keys) |
| `ratelimit` | Read or write rate limits |
| `buckets` | Read or write buckets and bucket indexes |
| `accounts` | Account operations and account quotas |
| `dedup` | Deduplication operations |

Keep `users=write` and `buckets=write` for automation that must create users or remove buckets. A read-only reporting
job needs only `info=read`, `usage=read` and `users=read` (or the `user-info-without-keys=read` cap).

## Endpoints

The 21.2.2 documentation groups endpoints by resource. The most-used ones:

| Method and path | Purpose | Cap |
|---|---|---|
| `GET /{admin}/info` | Cluster and endpoint info | `info=read` |
| `GET /{admin}/usage` | Usage per user and bucket | `usage=read` |
| `DELETE /{admin}/usage` | Trim usage | `usage=write` |
| `GET /{admin}/user` | Get user info | `users=read` |
| `PUT /{admin}/user` | Create user | `users=write` |
| `POST /{admin}/user` | Modify user | `users=write` |
| `DELETE /{admin}/user` | Remove user | `users=write` |
| `PUT /{admin}/user?key` | Create key | `users=write` |
| `DELETE /{admin}/user?key` | Remove key | `users=write` |
| `GET /{admin}/bucket` | Bucket info, or list buckets for a user | `buckets=read` |
| `GET /{admin}/bucket?index` | Bucket index check | `buckets=read` |
| `PUT /{admin}/bucket` | Link a bucket | `buckets=write` |
| `DELETE /{admin}/bucket` | Remove a bucket | `buckets=write` |
| `DELETE /{admin}/bucket?object` | Remove objects from a bucket | `buckets=write` |
| `GET /{admin}/bucket?policy` | Read bucket policy | `buckets=read` |
| `PUT /{admin}/user?caps` | Add caps | `users=write` |
| `DELETE /{admin}/user?caps` | Remove caps | `users=write` |
| `GET /admin/user?quota` | Read user or bucket quota (`quota-type=user` or `bucket`) | `users=read` |
| `PUT /admin/user?quota` | Set user or bucket quota | `users=write` |
| `PUT /admin/bucket?quota` | Set quota for one bucket | `buckets=write` |
| `PUT /admin/account?quota` | Set account or account-bucket quota | `accounts=write` |
| `GET /{admin}/ratelimit` | Read user, bucket or global rate limits | `ratelimit=read` (bucket reads in upstream use `users=read`) |
| `POST /{admin}/ratelimit` | Set user, bucket or global rate limits | `ratelimit=write` |
| `GET /{admin}/dedup?op=stats` | Dedup statistics | `dedup=read` |

Deleting a bucket, a user, or objects through this API is destructive. Use the STOP block from
[remove RGW](../sop/removal/remove-rgw.md) before any call that is not a read.

## Example: read-only user report

```bash
export RGW_ENDPOINT=https://s3.example.com
export RGW_ADMIN_ACCESS_KEY_FILE=/etc/rgw/ops-reader.access
export RGW_ADMIN_SECRET_KEY_FILE=/etc/rgw/ops-reader.secret
python3 examples/api/rgw-admin-ops.py info
python3 examples/api/rgw-admin-ops.py user --uid app01
```

The script signs each request with the access and secret read from the files, and never prints them. It is in
[examples/api/rgw-admin-ops.py](../../examples/api/rgw-admin-ops.py).

Equivalent command-line output comes from `radosgw-admin`, which reads the same data:

```bash
radosgw-admin user info --uid=app01 | jq '{user_id, display_name, suspended}'
```

## Quotas

Admin Ops can read and set quotas for users, buckets and accounts. The `quota-type` parameter chooses the scope. See
[users, buckets and quotas](../storage/rgw/users-buckets-quotas.md) for the CLI form.

## Errors

A `403` response means the caps or signature were not accepted. Check the user's caps with
`radosgw-admin user info --uid=...` and the clock on the client ([clock-skew runbook](../runbooks/clock-skew.md)).

> **UNVERIFIED** — the full error-code table for Admin Ops on 21.2.2. The upstream page describes each call's response
> fields; this page does not reproduce them. Check each endpoint's section in
> [the upstream Admin Ops page](https://docs.ceph.com/en/umbrella/radosgw/adminops/) before automating a parser.

## Official references

- <https://docs.ceph.com/en/umbrella/radosgw/adminops/>
- <https://docs.ceph.com/en/umbrella/radosgw/admin/>
- <https://docs.ceph.com/en/umbrella/man/8/radosgw-admin/>
