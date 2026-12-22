---
title: "Multiple disk failures"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Multiple disk failures

> **CRITICAL** — with two disks down the next mistake can be permanent. Do not wipe, purge or replace anything until you know
> which PGs still have a full copy.

## 1. Purpose

Order the work when several OSDs are down, so that data is safe before hardware is replaced.

## 2. Scope

Two or more failed OSD disks. If they share a host, start with [host failure](../../runbooks/host-failure.md); if they
share an SSD, with [NVMe/SSD replacement](nvme-ssd-replacement.md). For the live incident use
[multiple OSD failures](../../runbooks/multiple-osd-failures.md).

## 3. Applicable versions

19.2, 20.2, 21.2.

## 4. Deployment method

Any.

## 5. Prerequisites

A list of the failed OSDs with host, serial and exact time of failure. Times matter: the disk that failed **last** has
the newest data.

## 6. Required privileges

`client.admin`, root on the OSD hosts.

## 7. Risk assessment

| Situation | Risk | First action |
|---|---|---|
| Failures inside one failure domain | Low: other domains hold full copies | Let it heal, then replace |
| Different domains, no inactive PG | Medium | `high_recovery_ops`, postpone everything else |
| Different domains, inactive PGs | High: I/O stopped, data at risk | Revive any one of the OSDs |
| Copies ≥ `size` (or more than `m` for EC) lost | Data is lost for those PGs | Copy the disks, then backups |

## 8. Pre-operation health checks

```bash
ceph osd tree down
ceph pg dump_stuck inactive
ceph pg ls down
ceph pg ls incomplete
ceph health detail | grep -iE "unfound|down|incomplete|inactive"
ceph osd pool ls detail | grep -oE "pool [0-9]+ '[^']+'|size [0-9]+|min_size [0-9]+"
```

`Lab output (19.2.3)` — two of three OSDs down, pools with `size=3 min_size=2`:

```text
HEALTH_WARN 2 osds down; Reduced data availability: 4 pgs inactive; Degraded data redundancy: 522/783 objects degraded (66.667%)
PG_STAT  STATE              UP   UP_PRIMARY  ACTING  ACTING_PRIMARY
7.1      undersized+peered  [0]           0     [0]               0
```

`peered` means that the data is there on one OSD, but Ceph refuses I/O below `min_size`. Clients hang; nothing is lost.
Note that the status is only a warning.

## 9. Procedure

### Step 1 — Freeze the situation

```bash
ceph osd set noout
```

This keeps CRUSH stable while you investigate. Remove it as soon as you decide not to bring the OSDs back.

### Step 2 — Revive the least damaged OSD

One OSD that comes back, even for an hour, usually solves everything. In this order: restart the daemon, reseat the
disk or move it to another slot or host, replace the controller, then clone the disk:

```bash
SRC=/dev/sdf
DST=/dev/sdq
ddrescue -f -n $SRC $DST /root/ddrescue-osd12.map
```

Check `SRC` and `DST` twice: swapping them destroys the source. Work on the clone. LVM must not see both at once, because
they carry the same IDs, so remove the original first.

### Step 3 — Restore redundancy

```bash
ceph config set osd osd_mclock_profile high_recovery_ops
ceph pg ls undersized
ceph osd unset noout
```

PGs with one copy left come first: `ceph pg force-recovery PGID`.

Do **not** set `min_size` to 1 to make I/O return. Writes then exist on a single disk, and if that disk stops you get the
`down` PG or silent rollback shown in [inactive PGs](../../runbooks/inactive-pgs.md).

### Step 4 — If a PG has no complete copy

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] Every OSD that ever held the PG was started, cloned or proven unreadable.
> - [ ] Surviving fragments were exported with `ceph-objectstore-tool`.
> - [ ] The owner of the data accepts the loss, or a tested backup exists.

Only then use `osd lost`, PG import or `force-create-pg`, exactly as described in
[inactive PGs](../../runbooks/inactive-pgs.md#last-resort-actions).

### Step 5 — Replace hardware

When all PGs are `active+clean` on the surviving OSDs, [replace the disks](replace-disk.md) one failure domain at a time.

## 10. Expected output

Inactive PGs go to zero minutes after an OSD returns. Degraded objects then fall steadily.

## 11. Validation

```bash
ceph pg stat
ceph health detail
ceph pg dump_stuck unclean
```

## 12. Rollback

Steps 1 to 3 can be undone. Step 4 cannot.

## 13. Escalation

Escalate at once when a PG is `incomplete` or has unfound objects. Collect `ceph pg PGID query`, `ceph osd dump`,
`ceph osd tree` and the OSD logs, and leave the disks powered down.

## 14. Post-operation checks

- Deep-scrub the affected PGs: `ceph pg deep-scrub PGID`.
- Check that all pools have `size=3` with `min_size=2`, or `m` ≥ 2 for erasure coding.
- Look for a common cause: same batch, firmware, enclosure or power feed.

## 15. Official references

- [Troubleshooting PGs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Placement Group States](https://docs.ceph.com/en/umbrella/rados/operations/pg-states/)
