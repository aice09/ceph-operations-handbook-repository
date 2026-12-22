---
title: "OSD and disk procedures"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# OSD and disk procedures

Procedures for the daemons and disks that hold data. Every one of them starts from the same question: how many
good copies of each placement group (PG) are left? Answer that before you touch hardware.

```bash
ceph health detail
ceph osd tree down
ceph pg dump_stuck undersized
```

| You need to | Page |
|---|---|
| Decide whether it is the disk, the daemon, the host or the network | [Failed-disk identification](failed-disk-identification.md) |
| Swap a broken disk and keep the OSD ID | [Replace a disk](replace-disk.md) |
| Add capacity | [Add an OSD](add-osd.md) |
| Rebuild an OSD on the same disk | [Recreate an OSD](recreate-osd.md) |
| Move data between OSDs, or drain one slowly | [Reweight an OSD](reweight-osd.md) |
| Prove a CRUSH change before applying it | [CRUSH verification](crush-verification.md) |
| Handle spillover, fragmentation, fsck or slow-op alerts | [BlueStore troubleshooting](bluestore-troubleshooting.md) |
| Speed recovery up or protect clients from it | [Recovery and backfill tuning](recovery-backfill-tuning.md) |
| Recover from two or more dead disks | [Multiple disk failures](multiple-disk-failures.md) |
| Read SMART and NVMe health | [SMART diagnostics](smart-diagnostics.md) |
| Replace an SSD that carries DB/WAL for many OSDs | [NVMe/SSD replacement](nvme-ssd-replacement.md) |

Related: [remove an OSD for good](../removal/remove-osd.md), [OSD maintenance](../lifecycle/osd-maintenance.md),
[OSD down runbook](../../runbooks/osd-down.md), [accidental OSD removal](../../runbooks/accidental-osd-removal.md).

## Two checks that are easy to confuse

| Command | Question it answers | Use it before |
|---|---|---|
| `ceph osd ok-to-stop 12` | Will every PG stay active if this OSD stops now? | Restart, maintenance |
| `ceph osd safe-to-destroy 12` | Is every byte on this OSD also stored elsewhere? | `destroy`, `purge`, zap |

`ok-to-stop` returning true says nothing about data safety after the disk is wiped. `safe-to-destroy` cannot answer
while the OSD is down and PGs are not clean; that is a "no", not a "maybe":

`Lab output (19.2.3)`

```text
Error EAGAIN: OSD(s) 2 have no reported stats, and not all PGs are active+clean; we cannot draw any conclusions.
```

## Running OSD tools under cephadm

`ceph-objectstore-tool` and `ceph-bluestore-tool` need the OSD stopped and its container environment:

```bash
OSD_ID=12
cephadm unit --name osd.$OSD_ID stop
cephadm shell --name osd.$OSD_ID -- ceph-bluestore-tool show-label --path /var/lib/ceph/osd/ceph-$OSD_ID
cephadm unit --name osd.$OSD_ID start
```

Add `--fsid` when a host carries more than one cluster. On package-based hosts use
`systemctl stop ceph-osd@12` and call the tool directly.

If the OSD is still running, the tool refuses. That lock is a safety net, so do not look for a way round it:

`Lab output (19.2.3)`

```text
_lock_fsid failed to lock .../osd.0/fsid (is another ceph-osd still running?)(11) Resource temporarily unavailable
fsck failed: (11) Resource temporarily unavailable
```
