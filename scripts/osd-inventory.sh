#!/usr/bin/env bash
# List every OSD with host, class, state, weights, use, PGs and version. Read-only.
#
# usage: osd-inventory.sh [--csv]
# exit:  0 all up and in, 1 some down or out, 3 could not check
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
sep=$'\t'
case ${1:-} in --csv) sep=, ;; "") ;; *) usage >&2; exit 3 ;; esac
connect

df=$(ceph_json osd df tree) || die "ceph osd df failed"
meta=$(ceph_json osd metadata) || die "ceph osd metadata failed"

table=$(jq -rn --arg sep "$sep" --argjson df "$df" --argjson meta "$meta" '
  ($meta | map({key: (.id | tostring), value: .}) | from_entries) as $m
  | ["id","host","class","status","crush","reweight","size_gib","use_pct","pgs","objectstore","version"],
    ($df.nodes | map(select(.type == "osd")) | unique_by(.id)[]
     | ($m[.id | tostring] // {}) as $d
     | [.id, ($d.hostname // "-"), .device_class, .status, .crush_weight, .reweight,
        (.kb / 1048576 | floor), (.utilization * 10 | round / 10), .pgs, ($d.osd_objectstore // "-"),
        ($d.ceph_version_short // "-")])
  | map(tostring) | join($sep)')
if [[ $sep == , ]]; then printf '%s\n' "$table"; else table <<<"$table"; fi

bad=$(jq '[.nodes[] | select(.type == "osd" and (.status != "up" or .reweight == 0))] | length' <<<"$df")
((bad > 0)) && log WARN "$bad OSD(s) down or out" && SEVERITY=1
finish
