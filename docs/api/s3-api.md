---
title: "S3 API compatibility in RGW"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# S3 API compatibility in RGW

> **CAUTION** — the feature table is reference only. The curl section below creates and deletes a test bucket and writes a key file to disk: run it only on a test gateway, with a file mode of 600.

RGW implements a large part of the Amazon S3 API. The feature table in the upstream documentation gives the status of
each feature. This page summarises that table for the 21.2.2 documentation and lists the request headers RGW does not
support.

## Feature status (21.2.2 documentation)

| Area | Status | Remarks from the table |
|---|---|---|
| Create bucket | Supported | Different set of canned ACLs |
| Bucket lifecycle | Supported | See [lifecycle](../storage/rgw/lifecycle-and-versioning.md) |
| Bucket replication | **Partial** | Permitted only across zones |
| Policy (buckets, objects) | Supported | ACLs and bucket policies |
| Bucket website | Supported | |
| Bucket ACLs (get, put) | Supported | Different set of canned ACLs |
| Bucket location | Supported | |
| Bucket notification | Supported | See [notification compatibility](https://docs.ceph.com/en/umbrella/radosgw/s3-notification-compatibility/) |
| Bucket object versions | Supported | See [versioning](../storage/rgw/lifecycle-and-versioning.md) |
| Get bucket info (HEAD) | Supported | |
| Bucket request payment | Supported | |
| Put, delete, get object | Supported | |
| Object ACLs (get, put) | Supported | |
| Get object info (HEAD) | Supported | |
| POST object | Supported | |
| Copy object | Supported | |
| Multipart uploads | Supported | |
| Object tagging, bucket tagging | Supported | Policy verbs for tags are in the upstream tag-policy section |
| Storage class | Supported | See the upstream storage-classes section |
| Bucket logging | Supported | |
| Object ownership | Supported | |
| Bucket PublicAccessBlock | Supported | |
| Account PublicAccessBlock | Supported | See the S3 control page |

Read the full table in the upstream file `radosgw/s3.rst` before you certify an application; the table above reproduces
the rows that matter most for compatibility, not its remarks for every row.

## Request headers not supported

| Name | Type |
|---|---|
| `x-amz-id-2` | Response |

Clients that require this response header will see it missing. Most SDKs treat it as optional.

## Authentication

RGW accepts AWS Signature Version 4 signed requests and presigned URLs. Presigned URLs need the fixed RGW release:
CVE-2026-54330 allowed unsigned `x-amz-*` headers on a presigned PUT, and the fix rejects those requests. Check the
[release support matrix](../releases/release-support-matrix.md#security-floor) for the fixed versions, and the
[multisite page](../storage/rgw/multisite.md) for the `rgw_sigv4_insecure` window.

## Protocol checks with curl

Use curl to find out whether a fault is in RGW, in a proxy or in the client. Applications should use an SDK, which signs,
retries and splits large uploads; curl shows the raw request and response.

> **UNVERIFIED** — the curl configuration keys `user` and `aws-sigv4`, and the flags `--fail-with-body` and `-K`, come from
> curl's own manual, which is not in the Ceph sources used for this page. Check them with `curl --help all` and the curl
> manual on the test host before you rely on the script.

The key comes from the JSON output of `radosgw-admin user info`, which holds the secret. Keep the file and the curl
configuration with mode 600, and never print them:

```bash
RGW=https://s3.example.com
umask 077
radosgw-admin user info --uid=app01 > app01.json
jq -r '.keys[0] | "user = \"\(.access_key):\(.secret_key)\"\naws-sigv4 = \"aws:amz:us-east-1:s3\""' app01.json > s3.curl
curl -sS --fail-with-body -K s3.curl -X PUT "$RGW/curl-demo"
curl -sS --fail-with-body -K s3.curl -T report.txt "$RGW/curl-demo/report.txt"
curl -sS --fail-with-body -K s3.curl "$RGW/curl-demo?list-type=2"
curl -sS --fail-with-body -K s3.curl -I "$RGW/curl-demo/report.txt"
curl -sS --fail-with-body -K s3.curl -X DELETE "$RGW/curl-demo/report.txt"
curl -sS --fail-with-body -K s3.curl -X DELETE "$RGW/curl-demo"
```

The list request returns an XML `ListBucketResult`. Captured output after the `list-type=2` request:

Lab output (19.2.3):

```text
<?xml version="1.0" encoding="UTF-8"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Name>curl-demo</Name><Prefix></Prefix><MaxKeys>1000</MaxKeys><IsTruncated>false</IsTruncated><Contents><Key>h.txt</Key><LastModified>2026-12-22T18:17:32.279Z</LastModified><ETag>&quot;b1946ac92492d2347c6235b4d2611184&quot;</ETag><Size>6</Size><StorageClass>STANDARD</StorageClass><Type>Normal</Type></Contents><KeyCount>1</KeyCount></ListBucketResult>
```

A `HEAD` request (`-I`) returns headers and no body. Captured output:

Lab output (19.2.3):

```text
HTTP/1.1 200 OK
Content-Length: 6
x-rgw-object-type: Normal
ETag: "b1946ac92492d2347c6235b4d2611184"
x-amz-request-id: tx000008e78fd9d98c345b5-006b2abebc-5421-eu-1
Content-Type: binary/octet-stream
Server: Ceph Object Gateway (squid)
```

S3 errors are XML. A request for a key that does not exist returns `NoSuchKey`. Captured output (the request was a read,
because the response has a body):

Lab output (19.2.3):

```text
<?xml version="1.0" encoding="UTF-8"?><Error><Code>NoSuchKey</Code><Message></Message><BucketName>curl-demo</BucketName><RequestId>tx0000003d6704ed774e7c6-006b2abebc-5421-eu-1</RequestId><HostId>5421-eu-1-eu</HostId></Error>
```

The `RequestId` ends with the zone name. Search for it in the gateway log. The upstream S3 API pages list the error codes.

## Clients

Client configuration for the AWS CLI, s3cmd and boto3 is in [S3 clients](../storage/rgw/s3-clients.md).

## Official references

- <https://docs.ceph.com/en/umbrella/radosgw/s3/>
- <https://docs.ceph.com/en/umbrella/radosgw/s3/bucketops/>
- <https://docs.ceph.com/en/umbrella/radosgw/s3/objectops/>
- <https://docs.ceph.com/en/umbrella/security/CVE-2026-54330/>
