#!/usr/bin/env bash
# Collect what is needed to tell a disk, daemon, host or network problem apart for one OSD. Read-only.
#
# usage: osd-diagnostics.sh OSD_ID
# exit:  0 OSD is up and looks fine, 1 something to look at, 2 OSD is down, 3 could not check
#
# Run it on the OSD host as root to add the kernel log, SMART and service checks.
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
id=${1:-}
[[ $id =~ ^[0-9]+$ ]] || { usage >&2; exit 3; }
connect

entry=$(ceph_json osd dump | jq --argjson i "$id" '.osds[] | select(.osd == $i)')
[[ -n $entry ]] || die "osd.$id does not exist"
meta=$(ceph_json osd metadata "$id" || echo '{}')
host=$(jq -r '.hostname // "unknown"' <<<"$meta")
devs=$(jq -r '.devices // ""' <<<"$meta")
jq -r --arg id "$id" '"osd.\($id)  host=\(.hostname // "?")  devices=\(.devices // "?")  ids=\(.device_ids // "?")  version=\(.ceph_version_short // "?")"' <<<"$meta"

if [[ $(jq .up <<<"$entry") == 1 ]]; then ok "up"; else crit "down"; fi
[[ $(jq .in <<<"$entry") == 1 ]] || warn "out"

peers_down=$(ceph_json osd tree down | jq '[.nodes[] | select(.type == "osd")] | length')
host_down=$(ceph_json osd tree | jq --argjson i "$id" '.nodes as $n | ($n[] | select(.type == "host" and (.children | index($i)))) as $h
  | [$n[] | select(.type == "osd" and .status == "down" and (.id as $x | $h.children | index($x)))] | length')
printf '      OSDs down: %s in the cluster, %s on this host\n' "$peers_down" "${host_down:-?}"
((${host_down:-0} > 1)) && warn "several OSDs down on $host: suspect the host, controller or network, not one disk"

ceph_json osd perf | jq -r --argjson i "$id" '(.osdstats.osd_perf_infos // .osd_perf_infos)[] | select(.id == $i)
  | "      latency: commit \(.perf_stats.commit_latency_ms) ms, apply \(.perf_stats.apply_latency_ms) ms"'
ceph_json health detail | jq -r --arg o "osd.$id" '.checks | to_entries[] | .key as $k | .value.detail[]?.message
  | select(test("\($o)([^0-9]|$)")) | "      \($k): \(.)"'
crashes=$(ceph_json crash ls | jq --arg o "osd.$id" '[.[] | select(.entity_name == $o)] | length')
((${crashes:-0} > 0)) && warn "$crashes crash report(s) for osd.$id"

if [[ $host != "$(hostname -s)" && $host != "$(hostname)" ]]; then
  log INFO "not on $host: skipping kernel log, SMART and service checks"
  finish
fi
systemctl list-units --all --no-legend "ceph*osd*$id.service" 2>/dev/null
for d in ${devs//,/ }; do
  [[ -b /dev/$d ]] || { warn "/dev/$d is missing: the kernel lost the disk"; continue; }
  errors=$(dmesg 2>/dev/null | grep -cE "($d|${d#nvme}).*(I/O error|medium error|critical target|reset)" || true)
  ((errors > 0)) && warn "/dev/$d: $errors kernel error line(s)"
  if command -v smartctl >/dev/null; then
    if smartctl -H "/dev/$d" >/dev/null 2>&1; then ok "/dev/$d: SMART self-assessment passed"; else warn "/dev/$d: smartctl -H reports a problem or is unsupported"; fi
  fi
done
finish
