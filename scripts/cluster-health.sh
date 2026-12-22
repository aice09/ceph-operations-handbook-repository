#!/usr/bin/env bash
# Summarise cluster health: status, active checks, quorum, OSDs, PGs, flags and recent crashes. Read-only.
#
# usage: cluster-health.sh
# exit:  0 healthy, 1 warnings, 2 critical, 3 could not check
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
connect

status=$(ceph_json -s) || die "ceph -s failed"
health=$(ceph_json health detail) || die "ceph health failed"

state=$(jq -r .status <<<"$health")
case $state in
  HEALTH_OK) ok "$state" ;;
  HEALTH_WARN) warn "$state" ;;
  *) crit "$state" ;;
esac
jq -r '.checks | to_entries[] | "      \(.value.severity) \(.key): \(.value.summary.message)\(if .value.muted then " (muted)" else "" end)"' <<<"$health"

mons=$(ceph_json mon dump | jq '.mons | length')
quorum=$(jq '.quorum_names | length' <<<"$status")
if ((quorum == mons)); then ok "monitors: $quorum/$mons in quorum"; else warn "monitors: $quorum/$mons in quorum"; fi
((mons < 3)) && warn "only $mons monitor(s): no failure tolerance"

read -r total up in < <(jq -r '.osdmap | "\(.num_osds) \(.num_up_osds) \(.num_in_osds)"' <<<"$status")
if ((up == total)); then ok "OSDs: $up/$total up, $in in"; else warn "OSDs: $up/$total up, $in in"; fi

inactive=$(jq -r '.pgmap.inactive_pgs_ratio // 0' <<<"$status")
if [[ $inactive == 0 ]]; then ok "PGs: none inactive"; else crit "PGs: inactive ratio $inactive, clients are blocked"; fi

flags=$(ceph_json osd dump | jq -r '.flags_set - ["sortbitwise","recovery_deletes","purged_snapdirs","pglog_hardlimit"] | join(",")')
[[ -n $flags ]] && warn "cluster flags set: $flags"

crashes=$(ceph_json crash ls-new | jq length)
((${crashes:-0} > 0)) && warn "$crashes new crash report(s): ceph crash ls-new"

versions=$(ceph_json versions | jq '.overall | length')
((versions > 1)) && warn "$versions different daemon versions are running"
finish
