---
title: "S3 API at the protocol level"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# S3 API at the protocol level

This is the **data** API of RGW. Applications should use an SDK, which signs, retries and splits large uploads. Use curl to find out if a problem is in RGW, in a proxy or in the client.

User keys come from [`radosgw-admin`](../security/rgw-credentials.md) or the [Admin Ops API](rgw-admin-ops.md). S3 itself cannot create them.

## Signed requests with curl

```bash
RGW=https://s3.example.com
umask 077
jq -r '.keys[0] | "user = \"\(.access_key):\(.secret_key)\"\naws-sigv4 = \"aws:amz:us-east-1:s3\""' app01.json > s3.curl
curl -sS --fail-with-body -K s3.curl -X PUT "$RGW/curl-demo"
curl -sS --fail-with-body -K s3.curl -T report.txt "$RGW/curl-demo/report.txt"
curl -sS --fail-with-body -K s3.curl "$RGW/curl-demo?list-type=2"
curl -sS --fail-with-body -K s3.curl -I "$RGW/curl-demo/report.txt"
curl -sS --fail-with-body -K s3.curl -X DELETE "$RGW/curl-demo/report.txt"
curl -sS --fail-with-body -K s3.curl -X DELETE "$RGW/curl-demo"
```

```text
Lab output (19.2.3), list request
<?xml version="1.0" encoding="UTF-8"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Name>curl-demo</Name><Prefix></Prefix><MaxKeys>1000</MaxKeys><IsTruncated>false</IsTruncated><Contents><Key>h.txt</Key><LastModified>2026-12-22T18:17:32.279Z</LastModified><ETag>&quot;b1946ac92492d2347c6235b4d2611184&quot;</ETag><Size>6</Size><StorageClass>STANDARD</StorageClass><Type>Normal</Type></Contents><KeyCount>1</KeyCount></ListBucketResult>
```

```text
Lab output (19.2.3), HEAD request
HTTP/1.1 200 OK
Content-Length: 6
x-rgw-object-type: Normal
ETag: "b1946ac92492d2347c6235b4d2611184"
x-amz-request-id: tx000008e78fd9d98c345b5-006b2abebc-5421-eu-1
Content-Type: binary/octet-stream
Server: Ceph Object Gateway (squid)
```

## Signature Version 4

The client signs the method, path, sorted query, selected headers (always `host` and `x-amz-date`) and a hash of the body. RGW calculates the same value.

| Breaks the signature | Fix |
|---|---|
| Proxy changes the `Host` header | Pass the original host: `proxy_set_header Host $http_host;` in nginx |
| Proxy normalises the path (`//`, `%2F`) | Turn it off for S3 |
| Clock differs by more than 15 minutes | Time synchronisation |
| Client uses SigV2 | Set `signature_version=s3v4` |

The region in the signature can be any value for RGW, but client and signature must agree.

## Python

```python
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

s3 = boto3.client(
    "s3",
    endpoint_url="https://s3.example.com",
    region_name="us-east-1",
    config=Config(s3={"addressing_style": "path"}, retries={"mode": "standard", "max_attempts": 5}),
)

try:
    s3.head_object(Bucket="reports", Key="2026/12.csv")
except ClientError as e:
    code = e.response["ResponseMetadata"]["HTTPStatusCode"]
    if code != 404:
        raise
```

boto3 reads the key from `AWS_PROFILE` or the `AWS_*` variables. Never put it in the code. A tested script is in [S3 testing](../storage/rgw/s3-testing.md#smoke-test).

Recent AWS SDKs add CRC checksums to uploads by default. boto3 1.45.6 worked with 19.2.3. If an older gateway or a proxy refuses the uploads, set `request_checksum_calculation="when_required"` and `response_checksum_validation="when_required"` in `Config`.

## Presigned URLs

A presigned URL lets a browser read or write one object without a key:

```python
url = s3.generate_presigned_url("get_object", Params={"Bucket": "reports", "Key": "2026/12.csv"}, ExpiresIn=600)
```

The URL is a secret until it expires. Sign it for the host name that the browser uses, because `Host` is in the signature.

## Errors

S3 errors are XML. `HEAD` answers have no body, only the status.

```text
Lab output (19.2.3), HTTP 404
<?xml version="1.0" encoding="UTF-8"?><Error><Code>NoSuchKey</Code><Message></Message><BucketName>curl-demo</BucketName><RequestId>tx0000003d6704ed774e7c6-006b2abebc-5421-eu-1</RequestId><HostId>5421-eu-1-eu</HostId></Error>
```

The `RequestId` ends with the zone name. Search for it in the gateway log. The list of codes is in [S3 testing](../storage/rgw/s3-testing.md#errors).

| Status | Retry |
|---|---|
| 500, 502, 503, 504, timeout | Yes, with growing waits. A repeated `PUT` of the same object is safe |
| 400, 403, 404, 409, 412 | No |

## Health check for a load balancer

`GET /` without a signature returned `200` and an empty `ListAllMyBucketsResult` in the lab. Use an HTTP check, not a TCP check: a [hung gateway](../storage/rgw/multisite.md#fail-back) still accepts connections.

## What RGW supports

| Area | State in the 21.2 documentation |
|---|---|
| Buckets, objects, multipart, copy, tagging, ACLs, policy, lifecycle, versioning | Supported |
| Bucket replication | Partial: only between zones |
| Public access block, object ownership, bucket logging | Supported. Check your release: [known problems in 19.2.3](../storage/rgw/policies-versioning-lifecycle.md#public-access-block) |
| Account-level public access block (S3 Control) | Umbrella |
| S3 Select | Disabled and deprecated since 21.2.1 |

## Official references

- [S3 API](https://docs.ceph.com/en/umbrella/radosgw/s3/), [Authentication](https://docs.ceph.com/en/umbrella/radosgw/s3/authentication/), [Object operations](https://docs.ceph.com/en/umbrella/radosgw/s3/objectops/)
