---
title: "API examples"
doc_type: index
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# API examples

Small scripts for the interfaces described in [docs/api](../../docs/api/README.md). Each one reads its credentials from
environment variables or from a file whose path is in an environment variable. No script contains a key, and none prints
a secret.

| File | Interface | Needs | What it does |
|---|---|---|---|
| `dashboard-api.sh` | Dashboard REST API | `curl`, `python3`, a dashboard user and password file | Logs in, reads `/api/health/minimal`, logs out |
| `metrics-check.sh` | Prometheus endpoint | `curl`, `grep` | Counts `ceph_` metric lines from the active mgr |
| `rgw-admin-ops.py` | RGW Admin Ops | `botocore` (from `boto3`), an admin user with `info=read` and `users=read` | Prints cluster info, or one user's details without keys |
| `s3-boto3.py` | RGW S3 | `boto3`, an application key, an existing bucket | Writes, reads back and deletes one test object |
| `librados-hello.py` | librados | The `rados` Python binding, a CephX keyring limited to one pool | Writes, reads and removes one object |
| `dashboard_client.py` | Dashboard REST API | `requests`, a dashboard user with `read-only` | Prints health, capacity, OSDs and pools; no writes |
| `s3_smoke_test.py` | RGW S3 | `boto3`, a test user on a test gateway | Runs one check per S3 feature; creates and deletes test buckets |

## Environment

```bash
# dashboard-api.sh
export DASH_URL=https://dashboard.example.com:8443   # from: ceph mgr services
export DASH_USER=automation
export DASH_PASS_FILE=/root/dashboard-automation.pass   # mode 600

# metrics-check.sh
export MGR_HOST=mgr-host-01                           # MGR_PORT defaults to 9283

# rgw-admin-ops.py
export RGW_ENDPOINT=https://s3.example.com
export RGW_ADMIN_ACCESS_KEY_FILE=/etc/rgw/ops-reader.access   # mode 600
export RGW_ADMIN_SECRET_KEY_FILE=/etc/rgw/ops-reader.secret   # mode 600

# s3-boto3.py
export RGW_ENDPOINT=https://s3.example.com
export AWS_ACCESS_KEY_ID=REPLACE_WITH_ACCESS_KEY
export AWS_SECRET_ACCESS_KEY=REPLACE_WITH_SECRET_KEY  # load from a file, not typed
export RGW_TEST_BUCKET=app01-test

# librados-hello.py
export CEPH_CONF=/etc/ceph/ceph.conf
export CEPH_ID=app01
export CEPH_KEYRING=/etc/ceph/ceph.client.app01.keyring
export CEPH_POOL=app01-objects

# dashboard_client.py and s3_smoke_test.py
export CEPH_DASHBOARD_URL=https://dashboard.example.com:8443
export CEPH_DASHBOARD_USER=api-monitor
export CEPH_DASHBOARD_PASSWORD_FILE=/etc/ceph-tools/api-monitor.pass   # mode 0600
export S3_ENDPOINT=https://s3.example.com                 # test gateway only
```

Keys and passwords belong in files with mode 600, loaded by the shell at run time. The placeholder values above are not
real credentials.

## Usage

```bash
./dashboard-api.sh
./metrics-check.sh
python3 rgw-admin-ops.py info
python3 rgw-admin-ops.py user --uid app01
python3 s3-boto3.py
python3 librados-hello.py
python3 dashboard_client.py
python3 s3_smoke_test.py
```

## Checks

These are the checks run on this directory before it is published:

```bash
python3 -m py_compile rgw-admin-ops.py s3-boto3.py librados-hello.py dashboard_client.py s3_smoke_test.py
bash -n dashboard-api.sh metrics-check.sh
shellcheck dashboard-api.sh metrics-check.sh
```

The scripts were compiled and linted only. They were not run against a cluster in this session; run them first against
a test gateway or dashboard.

## Notes

- `rgw-admin-ops.py` signs requests with `botocore`'s S3 Signature Version 4 signer. The admin entry path defaults to
  `admin`, as in `rgw_admin_entry`.
- `librados-hello.py` passes `rados_id` to `rados.Rados`. See the UNVERIFIED note on the
  [librados page](../../docs/api/librados-bindings.md).
- `s3_smoke_test.py` creates and deletes buckets: use a test gateway only. See the
  [automation examples](../../docs/api/automation-examples.md) page.
- Do not point `s3-boto3.py` at a production bucket; it writes and deletes a test key under `handbook-test/`.
