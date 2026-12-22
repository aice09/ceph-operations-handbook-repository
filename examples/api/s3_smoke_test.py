#!/usr/bin/env python3
"""S3 compatibility smoke test for a Ceph RGW endpoint (needs boto3).

usage: S3_ENDPOINT=https://s3.example.com AWS_PROFILE=rgw-test ./s3_smoke_test.py

Credentials come from the normal boto3 chain (AWS_PROFILE or AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY).
Creates two uniquely named buckets, prints PASS/FAIL per feature, removes the buckets, exits 1 on any failure.
"""
import datetime
import os
import sys
import urllib.request
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

MIB = 1024 * 1024
REGION = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")


def client():
    return boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT"], region_name=REGION,
                        config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                                      connect_timeout=5, read_timeout=60, retries={"max_attempts": 3}))


def expect_error(code, call, **kwargs):
    try:
        call(**kwargs)
    except ClientError as e:
        assert e.response["Error"]["Code"] == code, f"wanted {code}, got {e.response['Error']['Code']}"
    else:
        raise AssertionError(f"wanted {code}, but the call succeeded")


def basic(s3, b, _):
    s3.put_object(Bucket=b, Key="hello.txt", Body=b"hello", Metadata={"team": "sre"})
    got = s3.get_object(Bucket=b, Key="hello.txt")
    assert got["Body"].read() == b"hello" and got["Metadata"] == {"team": "sre"}
    assert s3.get_object(Bucket=b, Key="hello.txt", Range="bytes=1-3")["Body"].read() == b"ell"
    s3.copy_object(Bucket=b, Key="copy.txt", CopySource={"Bucket": b, "Key": "hello.txt"})
    assert [o["Key"] for o in s3.list_objects_v2(Bucket=b)["Contents"]] == ["copy.txt", "hello.txt"]
    expect_error("NoSuchKey", s3.get_object, Bucket=b, Key="missing")


def multipart(s3, b, _):
    up = s3.create_multipart_upload(Bucket=b, Key="big.bin")["UploadId"]
    parts = [{"PartNumber": n, "ETag": s3.upload_part(Bucket=b, Key="big.bin", UploadId=up, PartNumber=n, Body=body)["ETag"]}
             for n, body in enumerate((b"a" * 5 * MIB, b"b" * MIB), 1)]
    s3.complete_multipart_upload(Bucket=b, Key="big.bin", UploadId=up, MultipartUpload={"Parts": parts})
    assert s3.head_object(Bucket=b, Key="big.bin")["ContentLength"] == 6 * MIB


def presigned(s3, b, _):
    url = s3.generate_presigned_url("get_object", Params={"Bucket": b, "Key": "hello.txt"}, ExpiresIn=60)
    with urllib.request.urlopen(url, timeout=30) as r:
        assert r.read() == b"hello"


def tagging(s3, b, _):
    tags = [{"Key": "tier", "Value": "gold"}]
    s3.put_object_tagging(Bucket=b, Key="hello.txt", Tagging={"TagSet": tags})
    assert s3.get_object_tagging(Bucket=b, Key="hello.txt")["TagSet"] == tags


def conditional_put(s3, b, _):
    expect_error("PreconditionFailed", s3.put_object, Bucket=b, Key="hello.txt", Body=b"x", IfNoneMatch="*")


def versioning(s3, b, _):
    s3.put_bucket_versioning(Bucket=b, VersioningConfiguration={"Status": "Enabled"})
    old = s3.put_object(Bucket=b, Key="v.txt", Body=b"one")["VersionId"]
    s3.put_object(Bucket=b, Key="v.txt", Body=b"two")
    marker = s3.delete_object(Bucket=b, Key="v.txt")
    assert marker["DeleteMarker"]
    expect_error("NoSuchKey", s3.get_object, Bucket=b, Key="v.txt")
    assert s3.get_object(Bucket=b, Key="v.txt", VersionId=old)["Body"].read() == b"one"
    s3.delete_object(Bucket=b, Key="v.txt", VersionId=marker["VersionId"])
    assert s3.get_object(Bucket=b, Key="v.txt")["Body"].read() == b"two"


def lifecycle(s3, b, _):
    rule = {"ID": "expire-tmp", "Status": "Enabled", "Filter": {"Prefix": "tmp/"}, "Expiration": {"Days": 7}}
    s3.put_bucket_lifecycle_configuration(Bucket=b, LifecycleConfiguration={"Rules": [rule]})
    assert s3.get_bucket_lifecycle_configuration(Bucket=b)["Rules"][0]["Expiration"]["Days"] == 7


def policy(s3, b, _):
    doc = ('{"Version":"2012-10-17","Statement":[{"Effect":"Deny","Principal":"*","Action":"s3:DeleteObject",'
           f'"Resource":"arn:aws:s3:::{b}/keep/*"}}]}}')
    s3.put_bucket_policy(Bucket=b, Policy=doc)
    s3.put_object(Bucket=b, Key="keep/me", Body=b"x")
    try:
        expect_error("AccessDenied", s3.delete_object, Bucket=b, Key="keep/me")
    finally:
        s3.delete_bucket_policy(Bucket=b)


def object_lock(s3, _, b):
    until = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
    v = s3.put_object(Bucket=b, Key="locked", Body=b"x", ObjectLockMode="GOVERNANCE",
                      ObjectLockRetainUntilDate=until)["VersionId"]
    expect_error("AccessDenied", s3.delete_object, Bucket=b, Key="locked", VersionId=v)
    s3.delete_object(Bucket=b, Key="locked", VersionId=v, BypassGovernanceRetention=True)


CHECKS = (basic, multipart, presigned, tagging, conditional_put, versioning, lifecycle, policy, object_lock)


def cleanup(s3, bucket):
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
        for o in page.get("Versions", []) + page.get("DeleteMarkers", []):
            extra = {"BypassGovernanceRetention": True} if bucket.endswith("-lock") else {}
            s3.delete_object(Bucket=bucket, Key=o["Key"], VersionId=o["VersionId"], **extra)
    s3.delete_bucket(Bucket=bucket)


def main():
    s3, name = client(), f"smoke-{uuid.uuid4().hex[:12]}"
    plain, lock = name, f"{name}-lock"
    failed, made = 0, []
    try:
        s3.create_bucket(Bucket=plain)
        made.append(plain)
        s3.create_bucket(Bucket=lock, ObjectLockEnabledForBucket=True)
        made.append(lock)
        for check in CHECKS:
            try:
                check(s3, plain, lock)
                print(f"PASS {check.__name__}")
            except (AssertionError, BotoCoreError, ClientError, KeyError, OSError) as e:
                failed += 1
                print(f"FAIL {check.__name__}: {type(e).__name__}: {e}")
    finally:
        for b in made:
            cleanup(s3, b)
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
