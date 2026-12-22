#!/usr/bin/env bash
# Report raw and per-pool capacity, the fullest OSDs, imbalance, and whether the largest host could fail. Read-only.
#
# usage: capacity-report.sh
# exit:  0 fine, 1 nearfull or no room for a host failure, 2 backfillfull or full, 3 could not check
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
connect

df=$(ceph_json df) || die "ceph df failed"
osd=$(ceph_json osd df tree) || die "ceph osd df failed"
dump=$(ceph_json osd dump) || die "ceph osd dump failed"
read -r near backfill full < <(jq -r '"\(.nearfull_ratio) \(.backfillfull_ratio) \(.full_ratio)"' <<<"$dump")

jq -r '.stats | "raw: \(.total_used_raw_bytes / 1073741824 | floor) of \(.total_bytes / 1073741824 | floor) GiB used (\(.total_used_raw_ratio * 1000 | round / 10)%)"' <<<"$df"
printf "ratios: nearfull %.2f  backfillfull %.2f  full %.2f\n\n" "$near" "$backfill" "$full"
jq -r '["pool","stored_gib","max_avail_gib","used_pct"],
       (.pools[] | [.name, (.stats.stored / 1073741824 * 100 | round / 100), (.stats.max_avail / 1073741824 | floor), (.stats.percent_used * 1000 | round / 10)])
       | @tsv' <<<"$df" | table
printf '\nfullest OSDs:\n'
osds=$(jq '[.nodes[] | select(.type == "osd" and .reweight > 0 and .kb > 0)] | unique_by(.id)' <<<"$osd")
jq -r 'sort_by(-.utilization)[:5][] | "  osd.\(.id)\t\(.utilization * 10 | round / 10)%\t\(.pgs) PGs"' <<<"$osds"
echo

max=$(jq 'map(.utilization) | max // 0' <<<"$osds")
over() { awk -v a="$max" -v b="$1" 'BEGIN { exit !(a >= b * 100) }'; }
if over "$full"; then crit "an OSD is full: writes are blocked"
elif over "$backfill"; then crit "an OSD is backfillfull: recovery cannot complete"
elif over "$near"; then warn "an OSD is nearfull"
else ok "fullest OSD is at ${max%.*}%"; fi

# Simplification: assumes data spreads evenly over the remaining hosts. CRUSH rules and device classes can make it worse.
read -r hosts after < <(jq -r '[.nodes[] | select(.type == "host" and .kb > 0)] | unique_by(.id)
  | (map(.kb) | add // 0) as $t | (map(.kb_used) | add // 0) as $u | (map(.kb) | max // 0) as $m
  | "\(length) \(if $t > $m then $u / ($t - $m) * 100 | floor else 999 end)"' <<<"$osd")
if ((hosts < 2)); then warn "$hosts host(s) with OSDs: no host failure can be absorbed"
elif awk -v a="$after" -v b="$near" 'BEGIN { exit !(a >= b * 100) }'; then warn "losing the largest host would leave the rest about ${after}% full"
else ok "losing the largest host would leave the rest about ${after}% full (estimate)"; fi
finish
