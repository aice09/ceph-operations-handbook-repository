---
title: "Configure S3 clients for RGW: AWS CLI, s3cmd and boto3"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Configure S3 clients for RGW: AWS CLI, s3cmd and boto3

> **CAUTION** — a credentials file on a shared host is readable by other users unless its mode is 600. Use a dedicated
> key per application. Never put keys in shell history: export them from a file read at run time.

## Applicable versions

All three series. The endpoint is the URL of an RGW daemon or of a load balancer in front of several. The S3 API
behaviour and its gaps are on the [S3 API page](../../api/s3-api.md).

The client tools themselves are third-party software. Their option names below come from the tools' documentation, not
from the Ceph sources. Only the Ceph-side behaviour (endpoint, path-style or virtual-host addressing, supported API) is
checked against the 21.2.2 documentation.

## Endpoint and addressing

Set the endpoint and keys in variables. Keep them in a file with mode 600:

```bash
RGW_ENDPOINT=https://s3.example.com
(umask 077; cat > /root/rgw-app01.env <<'EOF2'
export AWS_ACCESS_KEY_ID=REPLACE_WITH_ACCESS_KEY
export AWS_SECRET_ACCESS_KEY=REPLACE_WITH_SECRET_KEY
EOF2
)
. /root/rgw-app01.env
```

The placeholders are not real values. Use the keys written by `radosgw-admin user create` (see
[users, buckets and quotas](users-buckets-quotas.md)).

Virtual-host bucket addressing (`bucket.s3.example.com`) needs a wildcard DNS record and the gateway's `rgw_dns_name`
set to the served domain ([deploy RGW](deploy-rgw.md)). Path-style (`s3.example.com/bucket`) works without DNS work and
is the simpler choice for a first test.

## AWS CLI

```bash
aws --endpoint-url "$RGW_ENDPOINT" s3 ls
aws --endpoint-url "$RGW_ENDPOINT" s3 mb s3://app01-test
aws --endpoint-url "$RGW_ENDPOINT" s3 cp ./report.csv s3://app01-test/report.csv
aws --endpoint-url "$RGW_ENDPOINT" s3 ls s3://app01-test/
```

`--endpoint-url` must be on every call, or the CLI sends the request to AWS. For repeated use, set the profile's
`endpoint_url` in `~/.aws/config` under a named profile rather than in scripts.

Checksums: recent AWS CLI releases send default integrity headers. If an upload fails with a checksum error against
an older gateway, set `AWS_REQUEST_CHECKSUM_CALCULATION=when_required` (and the matching response variable) and
re-test. This is a client setting, not a Ceph one.

> **UNVERIFIED** — which AWS CLI checksum behaviour a given 21.2.2 gateway expects. Test a multipart upload with the
> client version in use before rolling it out.

## s3cmd

```bash
cat > /root/.s3cfg-app01 <<'EOF2'
[default]
host_base = s3.example.com
host_bucket = s3.example.com
use_https = True
access_key = REPLACE_WITH_ACCESS_KEY
secret_key = REPLACE_WITH_SECRET_KEY
EOF2
chmod 600 /root/.s3cfg-app01
s3cmd -c /root/.s3cfg-app01 ls
s3cmd -c /root/.s3cfg-app01 put ./report.csv s3://app01-test/report.csv
```

A captured `s3cmd` session on bucket `s3cmd-demo` with file `h.txt` shows the output format:

Lab output (19.2.3, s3cmd 2.4.0):

```text
Bucket 's3://s3cmd-demo/' created
upload: 'h.txt' -> 's3://s3cmd-demo/h.txt' (6 bytes in 0.1 seconds, 110.96 B/s) [1 of 1]
2026-12-22 18:18            6  s3://s3cmd-demo/h.txt
delete: 's3://s3cmd-demo/h.txt'
Bucket 's3://s3cmd-demo/' removed
```

`host_bucket` set to the same host gives path-style addressing. Use the separate config file for each application so
that the keys do not mix.

## boto3

```python
import os
import boto3

s3 = boto3.client(
    "s3",
    endpoint_url=os.environ["RGW_ENDPOINT"],
    aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
)
for bucket in s3.list_buckets()["Buckets"]:
    print(bucket["Name"])
```

The full runnable example, which reads the same variables and creates, uploads and reads back a test object, is in
[examples/api/s3-boto3.py](../../../examples/api/s3-boto3.py).

## Environment variables

| Variable | Used by | Purpose |
|---|---|---|
| `AWS_ACCESS_KEY_ID` | AWS CLI, boto3 | Access key |
| `AWS_SECRET_ACCESS_KEY` | AWS CLI, boto3 | Secret key |
| `RGW_ENDPOINT` | Scripts in this handbook | Gateway URL, read by the examples |

## Verify

```bash
aws --endpoint-url "$RGW_ENDPOINT" s3api list-buckets --query 'Buckets[].Name' --output text
```

A failure with `SignatureDoesNotMatch` usually means the wrong secret or a clock skew between client and gateway
([clock-skew runbook](../../runbooks/clock-skew.md)). `AccessDenied` on a listed bucket means the user's policy or
caps differ from what the client assumes.

## Decision tree

```mermaid
flowchart TD
    A[Client setup] --> B{Tool}
    B -->|AWS CLI| C[Profile with endpoint_url]
    B -->|s3cmd| D[Dedicated config file, mode 600]
    B -->|boto3| E[endpoint_url from environment]
    C --> F[Test list-buckets]
    D --> F
    E --> F
    F --> G{Error}
    G -->|SignatureDoesNotMatch| H[Check secret and clock]
    G -->|AccessDenied| I[Check user caps and policy]
```

## Official references

- <https://docs.ceph.com/en/umbrella/radosgw/s3/>
- <https://docs.ceph.com/en/umbrella/radosgw/s3/python/>
- <https://docs.ceph.com/en/umbrella/radosgw/s3/authentication/>
