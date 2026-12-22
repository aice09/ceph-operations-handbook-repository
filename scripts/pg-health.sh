#!/usr/bin/env bash
# Report PG states, stuck and inconsistent PGs, and recovery progress. Read-only.
#
# usage: pg-health.sh
# exit:  0 all active+clean, 1 degraded or moving data, 2 inactive, inconsistent or unfound, 3 could not check
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
connect

pgmap=$(ceph_json -s | jq .pgmap) || die "ceph -s failed"
[[ $(jq .num_pgs <<<"$pgmap") == 0 ]] && { ok "no PGs (no pools)"; finish; }
jq -r '.pgs_by_state[] | "\(.count)\t\(.state_name)"' <<<"$pgmap" | table
echo

unclean=$(jq '[.pgs_by_state[] | select(.state_name | test("^active\\+clean(\\+(scrubbing|deep|snaptrim|snaptrim_wait|laggy|wait))*$") | not) | .count] | add // 0' <<<"$pgmap")
inactive=$(jq '[.pgs_by_state[] | select(.state_name | test("(^|\\+)active") | not) | .count] | add // 0' <<<"$pgmap")
bad=$(jq '[.pgs_by_state[] | select(.state_name | test("inconsistent|unfound|failed_repair")) | .count] | add // 0' <<<"$pgmap")

((inactive > 0)) && crit "$inactive PG(s) not active: I/O to them is blocked"
((bad > 0)) && crit "$bad PG(s) inconsistent or with unfound objects"
if ((unclean > 0)); then
  warn "$unclean PG(s) not active+clean"
  jq -r '"      degraded objects: \(.degraded_objects // 0)  misplaced: \(.misplaced_objects // 0)  unfound: \(.unfound_objects // 0)",
         "      recovery: \((.recovering_bytes_per_sec // 0) / 1048576 | floor) MiB/s"' <<<"$pgmap"
  for state in inactive unclean undersized stale; do
    ids=$(ceph_json pg dump_stuck "$state" | jq -r '.stuck_pg_stats[:5][].pgid' 2>/dev/null | paste -sd' ')
    [[ -n $ids ]] && printf '      stuck %s (first 5): %s\n' "$state" "$ids"
  done
else
  ok "all PGs active+clean"
fi
finish
