#!/usr/bin/env bash
# Map physical devices to daemons, with the wear and life expectancy Ceph knows about. Read-only.
#
# usage: disk-inventory.sh [HOST]
# exit:  0 done, 1 a device is predicted to fail soon, 3 could not check
#
# Data comes from the devicehealth manager module. On cephadm clusters the orchestrator view is added.
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
host=${1:-}
connect

devices=$(ceph_json device ls) || die "ceph device ls failed"
jq -r --arg h "$host" '
  ["device","host:dev","daemons","wear","life_expectancy_max"],
  (.[] | select($h == "" or any(.location[]; .host == $h))
   | [.devid, ([.location[] | "\(.host):\(.dev)"] | join(",")), (.daemons | join(",")),
      (if .wear_level then "\(.wear_level * 100 | round)%" else "-" end), (.life_expectancy_max // "-")])
  | @tsv' <<<"$devices" | table
[[ $(jq length <<<"$devices") == 0 ]] && log WARN "no devices reported (virtual disks, or device monitoring is off)"

if ceph_cmd orch status >/dev/null 2>&1; then
  printf '\nOrchestrator inventory (AVAILABLE=No lists the reason a disk is rejected):\n'
  ceph_cmd orch device ls ${host:+"$host"} --wide
fi

if ceph_json health detail | jq -e '.checks | has("DEVICE_HEALTH") or has("DEVICE_HEALTH_IN_USE")' >/dev/null; then
  warn "Ceph predicts a device failure: ceph health detail"
fi
finish
