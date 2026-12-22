#!/usr/bin/env bash
# Collect a cluster-wide evidence bundle for an incident. Read-only on the cluster; writes one local archive.
#
# usage: collect-incident.sh [OUTPUT_DIR]      (default: current directory)
# exit:  0 complete, 1 some commands failed (see errors.txt), 3 could not start
#
# Works without quorum as far as possible. No keys are collected, but the bundle holds host names, addresses and
# configuration: check it before sharing it outside your organisation.
set -uo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"
help_if_asked "$@"
need ceph jq tar timeout
umask 077
dest=${1:-.}
[[ -d $dest && -w $dest ]] || die "$dest is not a writable directory"
name="ceph-incident-$(date -u +%Y%m%dT%H%M%SZ)"
dir=$(mktemp -d) || die "mktemp failed"
trap 'rm -rf "$dir"' EXIT
mkdir "$dir/$name"

run() { # file command...
  local file=$1 rc
  shift
  timeout 30 "$@" >"$dir/$name/$file" 2>"$dir/err"
  rc=$?
  ((rc == 0)) && return
  printf '%s: exit %s: %s\n' "$*" "$rc" "$(head -c 300 "$dir/err")" >>"$dir/$name/errors.txt"
  SEVERITY=1
}

if ceph_cmd fsid >/dev/null 2>&1; then
  while read -r file args; do
    log INFO "ceph $args"
    # shellcheck disable=SC2086  # args is a fixed word list from the table below
    run "$file" ceph --connect-timeout 15 $args
  done <<'LIST'
status.txt -s
health.txt health detail
versions.json versions
quorum.json quorum_status
mon-dump.txt mon dump
mgr-dump.json mgr dump
osd-tree.txt osd tree
osd-df.txt osd df tree
osd-dump.txt osd dump
osd-perf.txt osd perf
osd-blocked-by.txt osd blocked-by
pools.txt osd pool ls detail
df.txt df detail
pg-stat.txt pg stat
pg-stuck.txt pg dump_stuck
fs-status.txt fs status
fs-dump.txt fs dump
crash-new.txt crash ls-new
cluster-log.txt log last 500 info cluster
balancer.txt balancer status
LIST
  # config values can hold secrets (S3, LDAP, webhook credentials): keep the names, hide suspicious values
  timeout 30 ceph config dump --format json 2>/dev/null |
    jq 'map(if (.name | test("key|secret|password|token|credential"; "i")) then .value = "REDACTED" else . end)' \
      >"$dir/$name/config-redacted.json"
  if ceph_cmd orch status >/dev/null 2>&1; then
    run orch-ps.txt ceph orch ps
    run orch-hosts.txt ceph orch host ls
    run orch-upgrade.txt ceph orch upgrade status
    run cephadm-log.txt ceph log last 200 info cephadm
  fi
else
  log WARN "no connection to the monitors: collecting local evidence only"
  echo "cluster unreachable" >>"$dir/$name/errors.txt"
  SEVERITY=1
fi
run host-uptime.txt uptime
run host-df.txt df -h
run host-ip.txt ip -s addr
command -v journalctl >/dev/null && run host-kernel.txt journalctl -k -n 500 --no-pager
command -v chronyc >/dev/null && run host-time.txt chronyc tracking

tar -C "$dir" -czf "$dest/$name.tar.gz" "$name" || die "tar failed"
printf '%s\n' "$dest/$name.tar.gz"
finish
