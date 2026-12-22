---
title: "SMART and NVMe diagnostics"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# SMART and NVMe diagnostics

Ceph collects drive health on its own through `smartctl`. Use its history for trends, and `smartctl` on the host for
details and tests.

## What Ceph knows

```bash
ceph device ls
ceph device ls-by-daemon osd.12
ceph device ls-by-host ceph-osd-01
DEVID=SEAGATE_ST16000NM_ZL2EXAMP
ceph device info $DEVID
ceph device get-health-metrics $DEVID
```

If the list is empty, the devices expose no serial (virtual disks, some RAID controllers) and nothing below will work.
The file-backed lab shows exactly that: a header and no rows.

```bash
ceph device monitoring on
ceph device scrape-health-metrics
ceph config get mgr mgr/devicehealth/scrape_frequency
```

Metrics are collected once a day by default.

## Failure prediction

```bash
ceph config set global device_failure_prediction_mode local
ceph device predict-life-expectancy SEAGATE_ST16000NM_ZL2EXAMP
ceph device check-health
```

| Setting | Effect |
|---|---|
| `mgr/devicehealth/warn_threshold` | Raises `DEVICE_HEALTH` when expected life is shorter than this |
| `mgr/devicehealth/mark_out_threshold` | Marks the OSD `out` below this, if `self_heal` is on |
| `mgr/devicehealth/self_heal` | On by default |

`DEVICE_HEALTH_IN_USE` means that the OSD was marked out but still holds data. `DEVICE_HEALTH_TOOMANY` means that marking more
OSDs out would break `mon_osd_min_in_ratio` (0.75), so self-healing stopped: investigate, because a whole batch may be
failing. The prediction is a hint, not proof. Confirm with the raw attributes.

If your vendor tool gives a date, tell Ceph:

```bash
ceph device set-life-expectancy SEAGATE_ST16000NM_ZL2EXAMP 2027-01-15 2027-02-15
```

## smartctl on the host

```bash
smartctl -x /dev/sdf
smartctl -x -d megaraid,14 /dev/sda
smartctl -a /dev/nvme0
nvme smart-log /dev/nvme0
```

Disks behind a RAID controller need `-d`, with the slot number from the controller tool.

### HDD and SATA SSD

| Attribute | Replace when |
|---|---|
| 5 Reallocated_Sector_Ct | Growing, or above a few dozen |
| 187 Reported_Uncorrect | Above 0 |
| 197 Current_Pending_Sector | Above 0 for more than a day or after a deep scrub |
| 198 Offline_Uncorrectable | Above 0 |
| 199 UDMA_CRC_Error_Count | Growing: replace the **cable** or backplane, not the disk |
| 188 Command_Timeout | Growing: check power and controller |

### SAS

`Elements in grown defect list` growing, or `Non-medium error count` rising together with `Total uncorrected errors`
above 0.

### NVMe

| Field | Meaning |
|---|---|
| `critical_warning` not 0 | Act now: spare low, temperature, reliability degraded, or read-only |
| `available_spare` below `available_spare_threshold` | Replace |
| `percentage_used` near 100 | Rated endurance is used up; plan the replacement. It can exceed 100 |
| `media_errors` above 0 | Replace |

These limits are common field practice, not values from the Ceph documentation. Your vendor's return criteria win.

`PASSED` in the overall health line is weak evidence. Disks often fail for good while still reporting `PASSED`. I/O errors in
the kernel log and slow operations in the OSD log count for more.

## Self-tests

```bash
smartctl -t short /dev/sdf
smartctl -t long /dev/sdf
smartctl -l selftest /dev/sdf
```

A long test runs for hours on a large HDD and adds latency. Take the OSD's reads away first
(`ceph osd primary-affinity osd.12 0`) or run it off-peak.

## Decide

| Evidence | Action |
|---|---|
| Uncorrectable or pending sectors with scrub errors on that OSD | [Replace](replace-disk.md) |
| CRC errors only | Reseat, change the cable, watch |
| Clean SMART, slow OSD | Compare with `ceph osd perf`; check controller cache, battery and firmware |
| Same symptom on every disk of a host | Controller, backplane or power |

## Official references

- [Device Management](https://docs.ceph.com/en/umbrella/rados/operations/devices/)
- [Health Checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
