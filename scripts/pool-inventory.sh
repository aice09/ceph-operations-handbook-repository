#!/usr/bin/env bash
# List pools with redundancy, PGs, rule, use, quota and application, and flag risky settings. Read-only.
#
# usage: pool-inventory.sh
# exit:  0 nothing risky, 1 warnings, 2 a pool can lose data on one failure, 3 could not check
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
connect

pools=$(ceph_json osd pool ls detail) || die "ceph osd pool ls failed"
df=$(ceph_json df detail) || die "ceph df failed"
rules=$(ceph_json osd crush rule dump) || die "ceph osd crush rule dump failed"

jq -rn --argjson p "$pools" --argjson d "$df" --argjson r "$rules" '
  ($d.pools | map({key: (.id | tostring), value: .stats}) | from_entries) as $s
  | ($r | map({key: (.rule_id | tostring), value: .rule_name}) | from_entries) as $rn
  | ["id","pool","type","size/min","pgs","autoscale","rule","stored_gib","used_pct","quota_gib","application"],
    ($p[] | ($s[.pool_id | tostring] // {}) as $u
     | [.pool_id, .pool_name, (if .type == 3 then "ec" else "replicated" end), "\(.size)/\(.min_size)", .pg_num,
        .pg_autoscale_mode, $rn[.crush_rule | tostring], (($u.stored // 0) / 1073741824 * 100 | round / 100),
        (($u.percent_used // 0) * 1000 | round / 10),
        (if .quota_max_bytes > 0 then .quota_max_bytes / 1073741824 | floor else "-" end),
        (.application_metadata | keys | join(",") | if . == "" then "-" else . end)])
  | @tsv' | table
echo

while IFS=$'\t' read -r name type size min app; do
  [[ $type == 1 && $size == 1 ]] && crit "$name: size 1, any disk failure loses data"
  [[ $type == 1 && $size == 2 ]] && warn "$name: size 2, one failure leaves a single copy"
  [[ $type == 1 && $size -gt 1 && $min == 1 ]] && crit "$name: min_size 1 accepts writes with a single copy"
  [[ $app == 0 ]] && warn "$name: no application tag"
done < <(jq -r '.[] | [.pool_name, .type, .size, .min_size, (.application_metadata | length)] | @tsv' <<<"$pools")
((SEVERITY == 0)) && ok "no risky pool settings found"
finish
