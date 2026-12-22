#!/usr/bin/env bash
# Go / no-go check before stopping OSDs or a host. Read-only: it sets no flags.
#
# usage: pre-maintenance-check.sh --host CRUSH_HOST | --osd ID [--osd ID ...]
# exit:  0 go, 1 go only after review, 2 no-go, 3 could not check
#
# HEALTH_OK alone does not authorise maintenance; this also checks redundancy, quorum, capacity and running recovery.
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
osds=() host=
while (($#)); do
  case $1 in
    --host) host=${2:?--host needs a name}; shift 2 ;;
    --osd) [[ ${2:-} =~ ^[0-9]+$ ]] || die "--osd needs a numeric id"; osds+=("$2"); shift 2 ;;
    *) usage >&2; exit 3 ;;
  esac
done
[[ -n $host || ${#osds[@]} -gt 0 ]] || { usage >&2; exit 3; }
connect

if [[ -n $host ]]; then
  list=$(ceph_cmd osd ls-tree "$host" 2>/dev/null) || die "no CRUSH bucket named $host"
  mapfile -t -O "${#osds[@]}" osds <<<"$list"
fi
printf 'OSDs in scope: %s\n\n' "${osds[*]}"

health=$(ceph_json health detail)
case $(jq -r .status <<<"$health") in
  HEALTH_OK) ok "HEALTH_OK" ;;
  HEALTH_WARN) warn "HEALTH_WARN: $(jq -r '.checks | keys | join(", ")' <<<"$health")" ;;
  *) crit "HEALTH_ERR: $(jq -r '.checks | keys | join(", ")' <<<"$health")" ;;
esac

if [[ ${#osds[@]} -gt 0 && -n ${osds[0]} ]]; then
  if out=$(ceph_cmd osd ok-to-stop "${osds[@]}" 2>&1); then ok "ok-to-stop: PGs stay active without these OSDs"
  else crit "ok-to-stop refused: $(tail -n1 <<<"$out" | cut -c1-200)"; fi
fi

pgmap=$(ceph_json -s | jq .pgmap)
moving=$(jq '[.pgs_by_state[]? | select(.state_name | test("degraded|undersized|recover|backfill|peering|remapped|down|incomplete|stale")) | .count] | add // 0' <<<"$pgmap")
if ((moving > 0)); then crit "$moving PG(s) degraded or recovering: wait until they are clean"; else ok "no recovery in progress"; fi

mons=$(ceph_json mon dump | jq '.mons | length'); quorum=$(ceph_json quorum_status | jq '.quorum | length')
if ((quorum < mons)); then crit "monitor quorum incomplete ($quorum/$mons)"
elif ((mons < 3)); then warn "$mons monitor(s): stopping a monitor host stops the cluster"
else ok "monitors $quorum/$mons in quorum"; fi

standby=$(ceph_json mgr dump | jq '.standbys | length')
if ((standby < 1)); then warn "no standby manager"; else ok "$standby standby manager(s)"; fi

risky=$(ceph_json osd pool ls detail | jq -r '[.[] | select(.size == 1 or (.type == 1 and .min_size >= .size)) | .pool_name] | join(", ")')
if [[ -n $risky ]]; then crit "pools that block or lose data with one OSD down: $risky"; else ok "every pool tolerates one failure"; fi

near=$(ceph_json osd dump | jq .nearfull_ratio)
full=$(ceph_json osd df | jq --argjson n "$near" '[.nodes[] | select(.utilization >= $n * 100)] | length')
if ((full > 0)); then crit "$full OSD(s) above nearfull"; else ok "no OSD above nearfull"; fi

echo
case $SEVERITY in
  0) echo "GO. Still confirm: client owners informed, window open, second operator present." ;;
  1) echo "REVIEW. Every WARN needs a written reason before you continue." ;;
  2) echo "NO-GO. Fix every CRIT first." ;;
esac
finish
