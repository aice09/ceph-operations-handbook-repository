---
title: "Rolling maintenance of all hosts"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Rolling maintenance of all hosts

> **CAUTION** — takes one host after another out of service. Redundancy is reduced for the entire duration.

## 1. Purpose

Patch the operating system, firmware or kernel on every host without a client outage.

## 2. Scope

OS and hardware work. The Ceph version stays the same; for upgrades see
[cephadm upgrade](../upgrades/cephadm-upgrade.md). One host: [node-shutdown-reboot](node-shutdown-reboot.md).

## 3. Applicable versions

All.

## 4. Deployment method

cephadm. For package-based clusters use Path B of [node-shutdown-reboot](node-shutdown-reboot.md) inside the same loop.

## 5. Prerequisites

- A tested update on one non-critical host, or a staging cluster.
- An order: MON-only hosts one by one, then gateways, then OSD hosts by rack.
- Time per host measured. Hosts × (reboot + recovery) must fit the window; a pause in between is allowed at any time.

## 6. Required privileges

`client.admin`; root on all hosts.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Next host is stopped before recovery is finished | High if scripted with `sleep` | PGs below `min_size` | Gate on PG state and `ok-to-stop`, not on time |
| The update breaks each host the same way | Low | Growing outage | Stop at the first host that does not return clean |
| Clients cannot follow | Medium | VM timeouts | Check client latency after the first host |
| Automatic updates reboot several hosts | Medium | Outage | Disable unattended reboots on Ceph hosts |

## 8. Pre-operation health checks

Pass every line of the [maintenance gate](README.md#maintenance-gate). `HEALTH_OK` alone is not enough.

```bash
ceph orch host ls
ceph orch ps --daemon-type mon
ceph orch ps --daemon-type mgr
ceph osd tree
ceph osd pool ls detail
ceph versions
```

Repeat the gate **before every host**, not only at the beginning.

## 9. Procedure

```mermaid
flowchart TD
  S[Next host] --> G{Gate passes and host ok-to-stop?}
  G -->|No| W[Wait or repair] --> G
  G -->|Yes| M{Active MGR here?}
  M -->|Yes| F[ceph mgr fail] --> E
  M -->|No| E[maintenance enter]
  E --> P[Patch and reboot]
  P --> X{Host back and healthy?}
  X -->|No| Q[STOP the rollout, repair this host]
  X -->|Yes| Y[maintenance exit]
  Y --> C{All PGs active+clean, all daemons running?}
  C -->|No| C
  C -->|Yes| N{More hosts?}
  N -->|Yes| S
  N -->|No| D[Final validation]
```

### Step 1 — Do the first host by hand

Follow [node-shutdown-reboot](node-shutdown-reboot.md) completely. Then wait, for example for a day.

### Step 2 — Loop over the others

A person watches this loop. It stops at the first problem:

```bash
set -euo pipefail
HOSTS="ceph-osd-02 ceph-osd-03 ceph-osd-04"

all_clean() {
  ceph pg stat --format json | python3 -c '
import json, sys
p = json.load(sys.stdin)
p = p.get("pg_summary", p)
ok = {"active", "clean", "scrubbing", "deep", "snaptrim", "snaptrim_wait"}
clean = sum(s["num"] for s in p["num_pg_by_state"] if {"active", "clean"} <= set(s["name"].split("+")) <= ok)
sys.exit(clean != p["num_pgs"])'
}

for HOST in $HOSTS; do
  until all_clean; do echo "waiting for clean PGs"; sleep 30; done
  ceph orch host ok-to-stop "$HOST"
  read -r -p "Enter maintenance on $HOST? [yes/no] " ANSWER
  [ "$ANSWER" = yes ]
  ceph orch host maintenance enter "$HOST"
  ssh "root@$HOST" 'dnf -y update && systemctl reboot' || true
  sleep 120
  until ssh -o ConnectTimeout=5 "root@$HOST" true; do sleep 15; done
  ceph orch host maintenance exit "$HOST"
  sleep 60
  [ -z "$(ceph osd tree down --format json | python3 -c 'import json,sys; print(*[n["name"] for n in json.load(sys.stdin)["nodes"] if n["type"]=="osd"])')" ]
done
```

The PG check accepts PGs that are being scrubbed or trimmed, but not states such as `active+clean+inconsistent`. The loop does not move the active MGR: if
`ok-to-stop` fails for that reason, run `ceph mgr fail` and start again with the remaining hosts.

> **UNVERIFIED** — the PG and OSD checks were run against 19.2.3 in the lab. The orchestrator commands need a cephadm
> cluster and were checked against the source only.

## 10. Expected output

Illustrative output:

```text
It is presumed safe to stop host ceph-osd-02. Note the following:

It appears safe to stop mon.ceph-osd-02
osd.4,osd.5 are safe to restart
```

During each step `HOST_IN_MAINTENANCE`, `OSD_DOWN` and `PG_DEGRADED` are expected for that host, and for no other.

## 11. Validation

```bash
ceph orch host ls
ceph osd tree down
ceph osd dump | grep -i noout || echo "no noout"
ceph pg stat
ceph versions
```

Also compare the kernel (`uname -r`) and firmware versions of all hosts.

## 12. Rollback

There is no need to go on. Stopping between two hosts is a safe state. Undo the OS update on the affected host (old kernel,
`dnf history undo`), and leave the other hosts on the old version until the cause is known.

## 13. Escalation

A host that returns with missing OSDs, or new slow operations after the first host: stop the rollout. Follow
[OSD down](../../runbooks/osd-down.md) or [slow ops](../../runbooks/slow-ops.md).

## 14. Post-operation checks

Remove temporary silences, enable the update schedule again, and record the time per host for the next round.

## 15. Official references

- [cephadm host management: maintenance mode](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [Placement group states](https://docs.ceph.com/en/umbrella/rados/operations/pg-states/)
- [cephadm operations](https://docs.ceph.com/en/umbrella/cephadm/operations/)
