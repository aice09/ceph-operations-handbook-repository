#!/usr/bin/env python3
"""Read-only RGW Admin Ops client: cluster info and one user's details.

Environment variables (no secret is ever printed):
  RGW_ENDPOINT                  gateway URL, for example https://s3.example.com
  RGW_ADMIN_ENTRY               admin entry path, default "admin"
  RGW_ADMIN_ACCESS_KEY_FILE     file holding the access key of a user with info=read / users=read
  RGW_ADMIN_SECRET_KEY_FILE     file holding the matching secret key (mode 600)

Usage:
  rgw-admin-ops.py info
  rgw-admin-ops.py user --uid UID
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from botocore.auth import S3SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials


def require_env(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"set {name}")
    return value


def read_secret_file(name):
    return Path(require_env(name)).read_text().strip()


def admin_get(path, params):
    endpoint = require_env("RGW_ENDPOINT").rstrip("/")
    entry = os.environ.get("RGW_ADMIN_ENTRY", "admin").strip("/")
    query = urllib.parse.urlencode({**params, "format": "json"})
    url = f"{endpoint}/{entry}/{path}?{query}"

    creds = Credentials(
        read_secret_file("RGW_ADMIN_ACCESS_KEY_FILE"),
        read_secret_file("RGW_ADMIN_SECRET_KEY_FILE"),
    )
    signed = AWSRequest(method="GET", url=url)
    S3SigV4Auth(creds, "s3", "us-east-1").add_auth(signed)

    request = urllib.request.Request(url, headers=dict(signed.headers.items()), method="GET")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("info", help="cluster and endpoint information")
    user = sub.add_parser("user", help="user details without keys")
    user.add_argument("--uid", required=True)
    args = parser.parse_args(argv)

    if args.command == "info":
        data = admin_get("info", {})
    else:
        data = admin_get("user", {"uid": args.uid})
        # Keys are secrets: remove them before printing.
        data.pop("keys", None)
        data.pop("swift_keys", None)
    json.dump(data, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
