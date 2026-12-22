#!/usr/bin/env bash
# Confirm that the cluster is back to normal after maintenance. Read-only.
#
# usage: post-maintenance-check.sh [--wait SECONDS]
# exit:  0 back to normal, 1 leftovers, 2 not recovered, 3 could not check
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
wait_s=0
case ${1:-} in
  --wait) [[ ${2:-} =~ ^[0-9]+$ ]] || die "--wait needs seconds"; wait_s=$2 ;;
  "") ;;
  *) usage >&2; exit 3 ;;
esac
connect

not_clean() { ceph_json -s | jq '[.pgmap.pgs_by_state[]? | select(.state_name | startswith("active+clean") | not) | .count] | add // 0'; }
end=$((SECONDS + wait_s))
n=$(not_clean)
while ((n > 0 && SECONDS < end)); do log INFO "$n PG(s) not clean yet"; sleep 10; n=$(not_clean); done
if ((n == 0)); then ok "all PGs active+clean"; else crit "$n PG(s) not active+clean"; fi

down=$(ceph_json osd tree down | jq -r '[.nodes[] | select(.type == "osd") | .name] | join(" ")')
if [[ -z $down ]]; then ok "no OSD down"; else crit "down: $down"; fi
out=$(ceph_json osd dump | jq -r '[.osds[] | select(.in == 0) | "osd.\(.osd)"] | join(" ")')
[[ -n $out ]] && warn "out: $out"

osdmap=$(ceph_json osd dump)
flags=$(jq -r '.flags_set - ["sortbitwise","recovery_deletes","purged_snapdirs","pglog_hardlimit"] | join(" ")' <<<"$osdmap")
if [[ -z $flags ]]; then ok "no maintenance flags left"; else warn "flags still set: $flags"; fi
# noout can also be set per host, device class or OSD, which the cluster flags do not show
if ceph_json health detail | jq -e '.checks | has("OSD_FLAGS")' >/dev/null; then warn "per-host or per-OSD flags still set: ceph health detail"; fi

mons=$(ceph_json mon dump | jq '.mons | length'); quorum=$(ceph_json quorum_status | jq '.quorum | length')
if ((quorum == mons)); then ok "monitors $quorum/$mons in quorum"; else crit "monitors $quorum/$mons in quorum"; fi

if ceph_cmd orch status >/dev/null 2>&1; then
  hosts=$(ceph_json orch host ls | jq -r '[.[] | select((.status // "") != "") | "\(.hostname)=\(.status)"] | join(" ")')
  [[ -n $hosts ]] && warn "hosts not in normal state: $hosts"
fi
crashes=$(ceph_json crash ls-new | jq length)
((${crashes:-0} > 0)) && warn "$crashes new crash report(s)"
finish
