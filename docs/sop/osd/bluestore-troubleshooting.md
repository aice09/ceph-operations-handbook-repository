---
title: "BlueStore troubleshooting"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# BlueStore troubleshooting

BlueStore writes object data straight to the block device and keeps its metadata in RocksDB. RocksDB files live in a
small internal file system, BlueFS, which can sit on the data device or on separate DB and WAL devices.

| Health code | Meaning | Section |
|---|---|---|
| `BLUEFS_SPILLOVER` | Metadata overflowed from the fast DB device to the slow one | [Spillover](#spillover) |
| `BLUEFS_LOW_SPACE`, `BLUEFS_AVAILABLE_SPACE` | BlueFS is running out of room | [Spillover](#spillover) |
| `BLUESTORE_SLOW_OP_ALERT` | The OSD logged slow device operations | [Slow-op alerts](#slow-op-alerts) |
| `BLOCK_DEVICE_STALLED_READ_ALERT`, `WAL_…`, `DB_…` | Reads from that device stalled | [Slow-op alerts](#slow-op-alerts) |
| `BLUESTORE_SPURIOUS_READ_ERRORS` | A read failed and the retry worked | Suspect the disk or cable |
| `BLUESTORE_FREE_FRAGMENTATION` | Free space is broken into small pieces | [Fragmentation](#fragmentation) |
| `BLUESTORE_NO_PER_PG_OMAP`, `BLUESTORE_NO_PER_POOL_OMAP`, `BLUESTORE_LEGACY_STATFS` | On-disk format from an old release | [Repair](#fsck-and-repair) |

The upstream health-check page calls the fragmentation check `BLUESTORE_FRAGMENTATION`, but the 21.2.2 source raises
`BLUESTORE_FREE_FRAGMENTATION`, when the score passes `bluestore_warn_on_free_fragmentation` (0.8). Match your alerts on
the second name.

## Tools need a stopped OSD

`ceph-bluestore-tool` opens the device exclusively. `show-label` is the exception: it works while the OSD runs.

```bash
OSD_ID=12
ceph osd ok-to-stop $OSD_ID
ceph osd set-group noout osd.$OSD_ID
cephadm unit --name osd.$OSD_ID stop
```

Undo it afterwards:

```bash
OSD_ID=12
cephadm unit --name osd.$OSD_ID start
ceph osd unset-group noout osd.$OSD_ID
```

## Fsck and repair

`fsck` reads metadata. `--deep true` also reads all object data and verifies checksums, which takes hours on a large HDD.

```bash
OSD_ID=12
cephadm shell --name osd.$OSD_ID -- ceph-bluestore-tool fsck --path /var/lib/ceph/osd/ceph-$OSD_ID
cephadm shell --name osd.$OSD_ID -- ceph-bluestore-tool fsck --deep true --path /var/lib/ceph/osd/ceph-$OSD_ID
```

`Lab output (19.2.3)`

```text
fsck success
```

`repair` runs the same check and fixes what it can, including the old on-disk formats in the table:

```bash
OSD_ID=12
cephadm shell --name osd.$OSD_ID -- ceph-bluestore-tool repair --path /var/lib/ceph/osd/ceph-$OSD_ID
```

Do not repair your way out of a failing disk. If fsck reports read or checksum errors, or if the OSD had I/O errors,
[replace it](replace-disk.md): the other replicas are a better source than a patched copy. Repair makes sense when
this OSD holds the only copy of something.

## Spillover

The DB device is full or fragmented, so RocksDB writes to the slow device. Nothing is lost, but metadata-heavy work
(omap, RGW index, CephFS metadata) slows to HDD speed.

`Lab output (19.2.3)` — 480 MB of omap written to an OSD with a 128 MiB DB:

```text
[WRN] BLUEFS_SPILLOVER: 1 OSD(s) experiencing BlueFS spillover
     osd.3 spilled over 255 MiB metadata from 'db' device (49 MiB used of 128 MiB) to slow device
```

The DB was only 38 % used when it spilled. Used space alone does not predict spillover, because RocksDB places whole
levels and needs room for compaction.

```bash
OSD_ID=12
ceph tell osd.$OSD_ID bluefs stats
ceph tell osd.$OSD_ID perf dump bluefs
```

`Lab output (19.2.3)`

```text
DEV/LEV     WAL         DB          SLOW        *           *           REAL        FILES
LOG         0 B         4 MiB       4.1 MiB     0 B         0 B         3.4 MiB     1
WAL         0 B         18 MiB      0 B         0 B         0 B         3.6 KiB     1
DB          0 B         26 MiB      251 MiB     0 B         0 B         264 MiB     16
TOTAL       0 B         48 MiB      255 MiB     0 B         0 B         0 B         18
```

Fix it in this order:

1. **Compact.** `ceph tell osd.12 compact` costs I/O but no downtime. It helps when the spill was a temporary peak.
2. **Grow the DB volume.** Extend the logical volume, stop the OSD, expand, then move the spilled files back:

```bash
OSD_ID=12
DB_LV=vg_db/db-12
lvextend -L +30G $DB_LV
cephadm unit --name osd.$OSD_ID stop
cephadm shell --name osd.$OSD_ID -- ceph-bluestore-tool bluefs-bdev-expand \
  --path /var/lib/ceph/osd/ceph-$OSD_ID
cephadm shell --name osd.$OSD_ID -- ceph-bluestore-tool bluefs-bdev-migrate \
  --path /var/lib/ceph/osd/ceph-$OSD_ID \
  --devs-source /var/lib/ceph/osd/ceph-$OSD_ID/block \
  --dev-target /var/lib/ceph/osd/ceph-$OSD_ID/block.db
cephadm unit --name osd.$OSD_ID start
```

The same steps cleared the warning in the lab:

`Lab output (19.2.3)`

```text
1 : Expanding to 0x40000000(1 GiB)
1 : size updated to 0x40000000(1 GiB)
2 : nothing to do, skipped
```

3. **Move the DB** to a new, larger volume with `ceph-volume lvm migrate`, or add one to an OSD without a DB with
   `ceph-volume lvm new-db`. Both need the OSD stopped. For DB LVs use `ceph-volume`, not the raw tool, because it also
   updates the LVM tags that activation reads.
4. **Mute** it when the performance is acceptable: `ceph config set osd.12 bluestore_warn_on_bluefs_spillover false`.

## Slow-op alerts

`BLUESTORE_SLOW_OP_ALERT` appears after a single slow operation and stays for a day
(`bluestore_slow_ops_warn_threshold` = 1, `bluestore_slow_ops_warn_lifetime` = 86400 s). One hiccup is noise; the same
OSD every day is a dying disk.

```bash
OSD_ID=12
cephadm logs --name osd.$OSD_ID -- --since "24 hours ago" --no-pager | grep -E "slow operation observed|stalled read"
ceph osd perf
ceph device ls-by-daemon osd.$OSD_ID
```

- One OSD: check [SMART](smart-diagnostics.md) and plan a replacement.
- All OSDs behind one SSD: the SSD is worn or lacks power-loss protection.
- All HDD OSDs during backfill or deep scrub: overload. See [recovery tuning](recovery-backfill-tuning.md).

Raise the threshold only after you have looked:

```bash
ceph config set class:hdd bluestore_slow_ops_warn_threshold 5
```

`SLOW_OPS` is a different alert. It counts client requests stuck for over 30 seconds:
[slow ops runbook](../../runbooks/slow-ops.md).

## Fragmentation

```bash
OSD_ID=12
ceph tell osd.$OSD_ID bluestore allocator score block
```

`Lab output (19.2.3)`

```json
{
    "fragmentation_rating": 0.0011275811749010523
}
```

| Score | Meaning |
|---|---|
| 0.0–0.4 | Tiny |
| 0.4–0.7 | Small, acceptable |
| 0.7–0.9 | Considerable but safe |
| 0.9–1.0 | Severe: BlueFS may fail to get contiguous space |

There is no online defragmentation. Free space first; if the score stays above 0.9,
[recreate the OSD](recreate-osd.md). Do this before the OSD is nearly full: an OSD that cannot allocate BlueFS space
aborts and may refuse to start.

## An OSD that is too full to start

Expand the device if you can: `lvextend`, then `bluefs-bdev-expand` on the main device. Otherwise export some PGs
that are healthy elsewhere. See [full cluster](../../runbooks/full-cluster.md).

## Official references

- [ceph-bluestore-tool -- bluestore administrative tool](https://docs.ceph.com/en/umbrella/man/8/ceph-bluestore-tool/)
- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [BlueStore Configuration Reference](https://docs.ceph.com/en/umbrella/rados/configuration/bluestore-config-ref/)
- [new-db](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/newdb/)
- [migrate](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/migrate/)
