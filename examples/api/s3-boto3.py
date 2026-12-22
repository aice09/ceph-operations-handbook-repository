#!/usr/bin/env python3
"""Write, read back and delete one test object through the RGW S3 API.

Environment variables:
  RGW_ENDPOINT          gateway URL, for example https://s3.example.com
  AWS_ACCESS_KEY_ID     access key of an application user
  AWS_SECRET_ACCESS_KEY secret key of that user (never print it)
  RGW_TEST_BUCKET       an existing bucket the user can write to
"""
import os
import sys
import uuid

import boto3


def require_env(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"set {name}")
    return value


def main():
    s3 = boto3.client(
        "s3",
        endpoint_url=require_env("RGW_ENDPOINT"),
        aws_access_key_id=require_env("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=require_env("AWS_SECRET_ACCESS_KEY"),
    )
    bucket = require_env("RGW_TEST_BUCKET")
    key = f"handbook-test/{uuid.uuid4()}.txt"
    payload = b"ceph handbook S3 check\n"

    s3.put_object(Bucket=bucket, Key=key, Body=payload)
    try:
        body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
        if body != payload:
            print("read-back mismatch", file=sys.stderr)
            return 1
        print(f"ok: wrote, read back and will delete s3://{bucket}/{key}")
    finally:
        s3.delete_object(Bucket=bucket, Key=key)
    return 0


if __name__ == "__main__":
    sys.exit(main())
