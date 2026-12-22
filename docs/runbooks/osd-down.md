---
title: "OSD down"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# OSD down

## Impact and data-loss risk

One OSD down leaves its PGs with one copy fewer. With `size=3 min_size=2` clients notice a short pause and nothing more.
Risk is low while no other OSD is down. After 10 minutes (`mon_osd_down_out_interval`) Ceph marks it `out` and starts to
rebuild the copies elsewhere.

## Decision tree

```mermaid
flowchart TD
  A[OSD_DOWN] --> B{More than one OSD?}
  B -- same host --> H[host-failure]
  B -- different hosts --> M[multiple-osd-failures]
  B -- no --> C{I/O errors or bad SMART?}
  C -- yes --> R[replace-disk]
  C -- no --> D{Log says why?}
  D -- auth error --> K[auth-failure]
  D -- OOM or assert --> E[Fix the cause, restart]
  D -- wrongly marked me down --> N[network-partition]
  D -- clean stop --> S[Someone stopped it: ask, then start]
  E --> F{Stays up for an hour?}
  F -- no --> R
  F -- yes --> V[Validate]
```

## Diagnosis

```bash
OSD_ID=2
ceph osd tree down
ceph osd find $OSD_ID
ceph osd info osd.$OSD_ID
ceph crash ls-new
ceph log last 100 | grep "osd.$OSD_ID "
```

On the host:

```bash
OSD_ID=2
cephadm logs --name osd.$OSD_ID -- -n 200 --no-pager
dmesg -T | tail -50
free -g
```

`Lab output (19.2.3)`

```text
HEALTH_WARN 1 osds down; Degraded data redundancy: 261/783 objects degraded (33.333%), 38 pgs degraded
[WRN] OSD_DOWN: 1 osds down
    osd.2 (root=default,host=vm) is down
    pgs:     38 active+undersized+degraded
             23 active+undersized
```

`undersized` without `degraded` means an empty PG: a copy is missing, but there is no object to copy.

Disk, daemon, host or network? Use the [decision table](../sop/osd/failed-disk-identification.md#decision-table).

## Remediation

1. Restart it once:

```bash
OSD_ID=2
ceph orch daemon restart osd.$OSD_ID
```

   or on the host `cephadm unit --name osd.2 restart`. If systemd gave up after repeated crashes, run
   `systemctl reset-failed` for the unit first.

2. If you will fix it within the hour, avoid pointless data movement:

```bash
OSD_ID=2
ceph osd set-group noout osd.$OSD_ID
ceph osd unset-group noout osd.$OSD_ID
```

3. If it dies again, stop restarting it. Every restart causes peering, which clients feel. Take it out with
   `ceph osd out 2`, let recovery finish, and [replace the disk](../sop/osd/replace-disk.md).

4. If it does not start because the disk is too full, see [full cluster](full-cluster.md).

## Validation

```bash
OSD_ID=2
ceph osd tree
ceph pg stat
ceph tell osd.$OSD_ID version
```

A short outage heals from the PG logs within seconds: in the lab, 261 degraded objects were clean 12 seconds after the restart.

## Escalation

Escalate when a second OSD goes down, when the crash repeats with the same backtrace (`ceph crash info ID`, then search the
tracker), or when any PG is inactive.

## Official references

- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Configuring Monitor/OSD Interaction](https://docs.ceph.com/en/umbrella/rados/configuration/mon-osd-interaction/)
