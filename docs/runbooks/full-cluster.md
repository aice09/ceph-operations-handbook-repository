---
title: "Full cluster"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Full cluster

## Impact and data-loss risk

When one OSD passes `full_ratio` (0.95), writes to all pools on it stop. Reads go on. Clients hang on writes or get `ENOSPC`,
depending on the client. No data is lost, but an OSD that fills up completely can crash and refuse to start, and that is much
harder to repair.

## Decision tree

```mermaid
flowchart TD
  A[OSD_FULL] --> B{Only one or two OSDs full?}
  B -- yes --> C[reweight those OSDs]
  C --> D{Backfill possible?}
  D -- yes --> V[Validate]
  D -- no --> E
  B -- no --> E{Something safe to delete?}
  E -- yes --> F{Delete command works?}
  F -- yes --> V
  F -- no: ENOSPC --> G[STOP: raise full ratio slightly]
  G --> H[Delete, then restore the ratio]
  E -- no --> I[Add OSDs]
```

## Diagnosis

```bash
ceph health detail
ceph df
ceph osd df tree
ceph osd dump | grep -E "ratio|^flags"
```

`Lab output (19.2.3)`

```text
HEALTH_ERR 3 full osd(s); 9 pool(s) full
[ERR] OSD_FULL: 3 full osd(s)
    osd.0 is full
[WRN] POOL_FULL: 9 pool(s) full
    pool 'rbd' is full (no space)

POOL    ID  PGS   STORED  OBJECTS     USED   %USED  MAX AVAIL
rbd      6   32  160 MiB       45  480 MiB  100.00        0 B
```

What clients saw at that moment:

| Operation | Result in the lab |
|---|---|
| `rados put` | Hung until killed |
| `rados rm` | Worked |
| `rbd snap ls` | Worked |
| `rbd rm` | Failed: `failed to add image to trash: (28) No space left on device` |

So deleting plain objects works, but deleting an RBD image does not: it has to write metadata first. The same goes for many
CephFS and RGW deletions.

## Remediation

### Stop the writers

Pause backup jobs and batch loads. Do not use `ceph osd set pause`; it stops reads too.

### Relieve single OSDs

```bash
OSD_ID=12
ceph osd reweight $OSD_ID 0.90
```

### Raise the ratio to delete data

**What you give up:** the safety margin. If OSDs reach 100 %, BlueStore cannot allocate space for its own metadata, the
daemons abort, and data on them is unreachable until the device is enlarged.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] You have a list of what to delete, its size, and the owner's approval. Deletion has no undo.
> - [ ] Writers are stopped, so the new margin is not eaten at once.
> - [ ] The fullest OSD is below 0.96, and the new ratio stays below the failsafe of 0.97.
> - [ ] Someone will set the ratio back today.

```bash
ceph osd set-full-ratio 0.96
```

Delete, wait for the space to be freed, then restore the default:

```bash
ceph df
ceph osd set-full-ratio 0.95
ceph osd set-backfillfull-ratio 0.90
ceph osd set-nearfull-ratio 0.85
```

Raising `full` to 0.96 needs no change to the others. If you get `OSD_OUT_OF_ORDER_FULL`, see
[health error](health-err.md#full-ratios-out-of-order).

After the ratio was restored in the lab, the same `rbd rm` completed.

### Add capacity

Best fix, slower effect: new OSDs help only after backfill has moved data, and backfill from full OSDs works while their
targets are not full. See [add an OSD](../sop/osd/add-osd.md).

### An OSD that no longer starts

If it sits on LVM, enlarge the volume and run `ceph-bluestore-tool bluefs-bdev-expand`
([BlueStore](../sop/osd/bluestore-troubleshooting.md)). Otherwise export PGs that are `active+clean` elsewhere and remove them from
this OSD, with expert help. Never delete files or volumes by hand.

## Validation

```bash
ceph health detail
ceph osd dump | grep ratio
rados -p rbd put full-test /etc/hostname
rados -p rbd rm full-test
```

## Escalation

Escalate when OSDs crash with allocation errors or when nothing can be deleted.

## Official references

- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [ceph-bluestore-tool -- bluestore administrative tool](https://docs.ceph.com/en/umbrella/man/8/ceph-bluestore-tool/)
