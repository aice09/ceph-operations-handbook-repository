#!/usr/bin/env python3
"""Write, read and remove one object with the librados Python binding.

Environment variables:
  CEPH_CONF        path to ceph.conf, default /etc/ceph/ceph.conf
  CEPH_ID          CephX user name without the "client." prefix, for example app01
  CEPH_KEYRING     keyring file of that user, with caps only on the pool
  CEPH_POOL        pool name the user may write to
"""
import os
import sys
import uuid

import rados


def require_env(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"set {name}")
    return value


def main():
    conf = os.environ.get("CEPH_CONF", "/etc/ceph/ceph.conf")
    keyring = require_env("CEPH_KEYRING")
    rados_id = require_env("CEPH_ID")
    pool = require_env("CEPH_POOL")
    name = f"handbook-{uuid.uuid4()}"

    cluster = rados.Rados(conffile=conf, conf=dict(keyring=keyring), rados_id=rados_id)
    cluster.connect()
    try:
        ioctx = cluster.open_ioctx(pool)
        try:
            ioctx.write_full(name, b"Hello World!")
            data = ioctx.read(name)
            ioctx.remove_object(name)
            print(f"ok: {len(data)} bytes round-tripped")
        finally:
            ioctx.close()
    finally:
        cluster.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
