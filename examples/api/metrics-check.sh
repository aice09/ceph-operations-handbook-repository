#!/usr/bin/env bash
# Read-only example: scrape the mgr prometheus endpoint and count Ceph metric lines.
set -euo pipefail

: "${MGR_HOST:?set MGR_HOST to the active mgr host name or address}"
PORT="${MGR_PORT:-9283}"

count=$(curl -sS --fail "http://$MGR_HOST:$PORT/metrics" | grep -c '^ceph_' || true)
echo "ceph metric lines from $MGR_HOST:$PORT: $count"
if [ "$count" -eq 0 ]; then
    echo "no ceph_ metrics: check that the prometheus module is enabled and this host is the active mgr" >&2
    exit 1
fi
