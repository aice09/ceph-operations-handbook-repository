# shellcheck shell=bash
# Shared helpers for the read-only operations scripts. Source it; do not run it.
#
# Exit codes used by every script:  0 OK   1 warning   2 critical   3 could not check (usage, dependency, connection)
# Environment:  LOG_FILE  also append log lines to this file
#               CEPH_TIMEOUT  seconds to wait for the monitors (default 15)

set -uo pipefail
export LC_ALL=C

SEVERITY=0

log() { # LEVEL message
  local line
  line="$(date -u +%FT%TZ) $1 ${*:2}"
  printf '%s\n' "$line" >&2
  if [[ -n ${LOG_FILE:-} ]]; then printf '%s\n' "$line" >>"$LOG_FILE"; fi
}
die() { log ERROR "$*"; exit 3; }

ok() { printf 'OK    %s\n' "$*"; }
warn() { printf 'WARN  %s\n' "$*"; ((SEVERITY < 1)) && SEVERITY=1; return 0; }
crit() { printf 'CRIT  %s\n' "$*"; SEVERITY=2; }
finish() { log INFO "$(basename "$0") finished with status $SEVERITY"; exit "$SEVERITY"; }

need() { # command...
  local c
  for c in "$@"; do command -v "$c" >/dev/null || die "missing dependency: $c"; done
}

# usage text is the leading comment block of the calling script
usage() { sed -n '2,/^[^#]/{/^#/s/^# \{0,1\}//p}' "$0"; }
help_if_asked() { case ${1:-} in -h | --help) usage; exit 0 ;; esac; }

ceph_cmd() { timeout "$((${CEPH_TIMEOUT:-15} + 5))" ceph --connect-timeout "${CEPH_TIMEOUT:-15}" "$@"; }
ceph_json() { ceph_cmd "$@" --format json 2>/dev/null; }

connect() {
  need ceph jq timeout
  ceph_cmd fsid >/dev/null 2>&1 || die "cannot reach the cluster (config, keyring, network or quorum)"
}

# align tab-separated input into columns (`column` is not installed on minimal hosts)
table() {
  awk -F'\t' '{ for (i = 1; i <= NF; i++) { c[NR, i] = $i; if (length($i) > w[i]) w[i] = length($i) } n[NR] = NF }
    END { for (r = 1; r <= NR; r++) { s = ""; for (i = 1; i <= n[r]; i++) s = s sprintf(i < n[r] ? "%-" w[i] + 2 "s" : "%s", c[r, i]); print s } }'
}
