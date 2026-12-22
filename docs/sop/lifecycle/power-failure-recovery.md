---
title: "Recover after a power failure"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Recover after a power failure

> **CAUTION** — brings back a cluster that stopped without warning. Hasty actions here lose more data than the power failure.

## 1. Purpose

Return to service after an uncontrolled stop, and avoid the mistakes that turn it into data loss.

## 2. Scope

Complete or partial power loss. Triage of single daemons is in the runbook [OSD down](../../runbooks/osd-down.md); this SOP
is the ordered procedure for a whole-cluster stop. After a planned stop use [cluster-startup](cluster-startup.md).

## 3. Applicable versions

All.

## 4. Deployment method

Any. Unit names: `ceph-FSID.target` for cephadm, `ceph.target` for packages.

## 5. Prerequisites

- Power is stable. A second failure during recovery is worse than waiting.
- Clients are held back or can tolerate waiting.
- Nobody zaps, purges, marks `lost` or recreates anything until all disks have been counted.

## 6. Required privileges

Root on all hosts, BMC access, `client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Last writes are missing on disks without power-loss protection | Low to medium | Inconsistent objects or an OSD that does not start | PLP SSDs; disk write cache policy; scrub afterwards |
| Several disks die at power-on | Medium | Degraded or incomplete PGs | Count disks before any repair |
| Clock jump | Medium | No stable quorum, CephX failures | NTP before Ceph |
| MON database damaged | Low | No quorum | Survivors and backups first; [MON quorum loss](../../runbooks/mon-quorum-loss.md) |
| Rebuild starts while hosts are still booting | High in a partial failure | Needless data movement | `noout` as soon as quorum exists |

## 8. Pre-operation health checks

`HEALTH_OK` is not available and is not the target of this step. Check the foundations, on every host:

```bash
last -x shutdown reboot | head -5
chronyc tracking
ip -br link
lsblk
dmesg -T | grep -iE 'i/o error|mce|nvme.*(reset|timeout)|xfs.*corrupt' | tail
systemctl --failed
```

Make a list: hosts that are up, disks that are present, and disks that are missing.

## 9. Procedure

### Step 1 — Infrastructure

Switches, then NTP and DNS, then MON hosts, then OSD hosts. Enabled units start at boot. A host that was in maintenance
mode, or shut down by `cephadm cluster-shutdown`, has disabled units and needs a manual start.

### Step 2 — Quorum

```bash
timeout 20 ceph mon stat
timeout 20 ceph time-sync-status
```

If they time out, look at the MON on its own host (`cephadm logs --name mon.HOST`, or the journal). A clock difference is
the most common cause. Without quorum, stop here and use [MON quorum loss](../../runbooks/mon-quorum-loss.md).

### Step 3 — Prevent needless rebuilding

```bash
ceph osd set noout
ceph osd dump | grep '^flags'
```

Cluster-wide `noout` is right here, because many hosts are affected at once.

### Step 4 — OSDs

```bash
ceph osd stat
ceph osd tree down
ceph pg stat
ceph health detail
```

For each OSD that is down, read the reason before you act:

```bash
OSD_ID=12
cephadm logs --name "osd.$OSD_ID" -- -n 100
ceph orch daemon start "osd.$OSD_ID"
```

| Finding | Action |
|---|---|
| Host not up, or disk not present | Hardware first: power, cable, controller |
| Unit failed or start limit reached | Start it once more. BlueStore replays its log by itself |
| `checksum`, `corruption` or repeated asserts | Leave it. Follow [OSD down](../../runbooks/osd-down.md). Do not zap while any PG is not `active+clean` |
| Disk is dead | Let Ceph rebuild (step 5), then [replace a failed disk](../osd/replace-failed-disk.md) |

### Step 5 — Decide about rebuilding

When every disk that will come back is back:

```bash
ceph osd unset noout
ceph pg stat
ceph osd df tree
```

OSDs that are still down are marked `out` after 10 minutes, and their data is rebuilt. If PGs are `down` or `incomplete`,
a *missing* disk may hold the only current copy. Recover that disk; see [inactive PGs](../../runbooks/inactive-pgs.md).

### Step 6 — MDS, gateways, clients

```bash
ceph fs status
ceph orch ps
ceph orch status
```

The MDS replays its journal, which can take minutes. Open the cluster to clients when all PGs are `active`.
`active+undersized+degraded` serves I/O, but accept the lower redundancy knowingly.

### Step 7 — Scrub

Look for silent damage, spread over several days:

```bash
ceph health detail | grep -iE 'inconsistent|scrub' || echo "no scrub errors"
ceph osd deep-scrub osd.12
```

## 10. Expected output

Lab output (19.2.3), all OSDs starting at once after a complete stop. `down` PGs are temporary:

```text
            Reduced data availability: 122 pgs inactive, 128 pgs down
    pgs:     52.459% pgs not active
             128 down
             67  active+undersized+degraded
             49  active+undersized
```

In the lab run, a small cluster with 100 MiB of data was `active+clean` in under a minute. Peering on a large one takes minutes. If
the number of inactive PGs does not fall for 10 minutes with all OSDs up, it is no longer normal.

## 11. Validation

```bash
ceph -s
ceph osd tree down
ceph osd dump | grep '^flags'
ceph crash ls-new
ceph pg dump_stuck inactive unclean
```

All expected OSDs are up, no flags are left, no `unfound` objects exist, and clients can read and write.

## 12. Rollback

Not applicable: there is no state to go back to. Until something is zapped, purged, marked `lost` or force-created, all
options stay open.

## 13. Escalation

Call for help, and stop changing things, when objects are `unfound`, when PGs are `incomplete` with all available OSDs up,
when more disks are dead than the pools tolerate, or when no MON database is usable. See
[OSD down](../../runbooks/osd-down.md) and
[disaster recovery planning](../../runbooks/disaster-recovery-planning.md).

## 14. Post-operation checks

- Archive crash reports, collect SMART data and replace suspicious disks one at a time.
- Ask application owners to check file systems and databases inside VMs.
- Review: UPS runtime, automatic clean shutdown, power feeds per rack against the CRUSH failure domains, and power-loss
  protection of all OSD devices.

## 15. Official references

- [Troubleshooting monitors](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
- [Placement group states](https://docs.ceph.com/en/umbrella/rados/operations/pg-states/)
