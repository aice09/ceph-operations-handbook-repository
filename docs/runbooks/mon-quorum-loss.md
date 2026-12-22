---
title: "Monitor quorum loss (MON_DOWN, no quorum)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Monitor quorum loss (MON_DOWN, no quorum)

> **CAUTION** — without a majority of monitors, the cluster cannot change its maps. OSDs and clients keep working for a
> while on the last maps they had, but no pool, CRUSH, auth or OSD state change can be made. Do not remove, re-add or
> rebuild monitors from this runbook. Those steps are in the monitor store recovery runbook and are destructive.

## Impact and data-loss risk

The monitors hold the cluster maps. A monitor majority is needed to commit any change. When quorum is lost, `ceph -s`
times out or reports no quorum, and commands that change state fail. Existing I/O can continue for a time, but an OSD
that fails during the outage cannot be marked down or out, so PGs stay degraded.

Monitor data loss is the longer-term risk. It is only a real loss if the monitor store is corrupt on every monitor. See
[mon store recovery](mon-store-recovery.md) for that case.

## Decision tree

```mermaid
flowchart TD
  A[MON_DOWN or no quorum] --> B[Check each monitor daemon]
  B --> C{Monitor daemon running}
  C -- no --> D[Start it. Read its log if it will not start]
  C -- yes --> E{Monitor reaches the others on 3300 and 6789}
  E -- no --> F[Network or firewall fault]
  E -- yes --> G{Clock skew warning on monitors}
  G -- yes --> H[Fix time sync. See clock skew]
  G -- no --> I{Monitor disk low or store corrupt}
  I -- low --> J[Free disk space on the monitor host]
  I -- corrupt --> K[Mon store recovery runbook]
  D --> V[Validation]
  F --> V
  H --> V
  J --> V
  K --> V
```

## Diagnosis

Start with the monitors one by one, because the cluster-wide command may not answer without quorum. The orchestrator
needs a working manager, so read daemon state on each monitor host with `cephadm ls` (JSON with `name` and `fsid`):

```bash
cephadm ls | grep -E '"name"|"fsid"'          # run as root on each monitor host
ceph -s -m ceph-mon-01
ceph tell mon.ID mon_status
```

Replace `ID` with the monitor's name. `mon_status` answers even without quorum, and reports the state (`leader`, `peon`,
`probing`, `electing`) and the monitor map it knows. Run it for each monitor and compare.

`Lab output (19.2.3)`: a cluster that lost its majority. `ceph -s` timed out, and `mon_status` through the admin socket reported `probing`:

```text
$ ceph -s --connect-timeout 8
timed out
$ ceph daemon mon.lab1 mon_status
    "state": "probing",
    "quorum": [],
    "outside_quorum": [ "lab1" ],
```

From a monitor host, check that the other monitors are reachable on the msgr2 and legacy ports:

```bash
for host in ceph-mon-01 ceph-mon-02 ceph-mon-03; do
  for port in 3300 6789; do
    nc -z -w 3 $host $port && echo "$host:$port open" || echo "$host:$port closed"
  done
done
```

Check the time on each monitor host:

```bash
ceph time-sync-status
```

Illustrative output after quorum returns (`ceph quorum_status`, abridged):

```text
{"quorum_names": ["ceph-mon-01", "ceph-mon-02", "ceph-mon-03"], "quorum_leader_name": "ceph-mon-01"}
```

Check the monitor host's disk:

```bash
df -h /var/lib/ceph
```

The monitor's store lives under `/var/lib/ceph/mon/` on each monitor host. The health codes `MON_DISK_LOW` and
`MON_DISK_CRIT` are raised when the store's filesystem is short of space.

## Remediation

### R1 — Start the stopped monitors

Start enough monitors to reach a majority. Run this on the monitor's own host, with the fsid from `cephadm ls`:

```bash
cephadm unit --fsid $CEPH_FSID --name mon.ceph-mon-02 start
```

Do not start more monitors than a majority until quorum is confirmed, to keep the change small.

### R2 — Fix the network

If a monitor cannot reach the others on 3300 or 6789, check the firewall and routes on both sides. The port list is in
[ports and firewall](../networking/ports-and-firewall.md). Do not change the monitor addresses in the monmap to work around a network fault.

### R3 — Fix the clock

Clock skew between monitors stops the election from converging. Fix time synchronisation first; see [clock skew](clock-skew.md).

### R4 — Free disk space

If `MON_DISK_LOW` or `MON_DISK_CRIT` is present, free space on the monitor host (logs, old images, unrelated data). Do not
delete files under `/var/lib/ceph/mon`.

### R5 — Store corruption

If a monitor logs `Corruption` errors or cannot open its store, stop and go to [mon store recovery](mon-store-recovery.md).
That runbook covers backups, rebuild from OSDs and monmap editing, which are destructive.

## Validation

```bash
ceph quorum_status
ceph mon stat
ceph -s
ceph health detail | grep MON_
```

Quorum is restored when `ceph -s` answers, `quorum` lists a majority of monitors, and `MON_DOWN` is gone.

## Escalation

- No monitor will start, or a monitor store reports corruption.
- Fewer than a majority of monitors can ever be started again (for example, a host or disk is destroyed).
- Quorum returns but a monitor keeps leaving it.

Escalate to the storage owner and the incident commander. Keep the logs of every monitor for the post-incident review.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-mons/>
