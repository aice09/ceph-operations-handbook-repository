---
title: "Device health and SMART"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Device health and SMART

> **CAUTION** — reading health data is safe. Marking an OSD `out` on a prediction moves its data away and adds load to
> the other OSDs. Life-expectancy changes are overwritten by whatever tool set them.

## 1. Purpose

Check the health of storage devices through Ceph's device tracking and SMART metrics, decide when a drive needs
replacing, and choose between `out` and replacement.

## 2. Scope

Device inventory, SMART metrics collection, life-expectancy prediction and health alerts. A drive that is already
failing is handled in [replace a failed disk](replace-failed-disk.md). Hardware controller tools are in the
[cheat sheets](../../cheatsheets/README.md).

## 3. Applicable versions

Squid 19.2.x, Tentacle 20.2.x and Umbrella 21.2.x. The `ceph device` subcommands `ls`, `ls-by-host`, `ls-by-daemon`,
`info`, `set-life-expectancy` and `rm-life-expectancy` are in the Umbrella monitor and manager command tables
(`src/mgr/MgrCommands.h`).

> **UNVERIFIED** — the `ceph device` subcommands for scraping, monitoring, prediction and `check-health`, and the
> `mgr/devicehealth/*` option defaults. These are documented in `doc/rados/operations/devices.rst` (21.2.2), but the
> `devicehealth` manager module is not in the extracted source tree. Check `ceph device --help` on a test cluster
> and the module source at the release tag.

## 4. Deployment method

cephadm manages the collection through `smartctl` on each host. Other deployments need `smartmontools` on every OSD host
and the same `ceph device` interface.

## 5. Prerequisites

- `smartmontools` installed on OSD hosts (the metrics are collected with `smartctl`).
- Device monitoring enabled (`ceph device monitoring on`) if you want automatic metrics.
- The orchestrator module enabled for the light commands (`ceph orch status`).

## 6. Required privileges

`client.admin` or a manager-admin key for `ceph device` commands. Root on the OSD host for `smartctl` output.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Automatic `out` on a predicted failure starts a large migration | Medium | Latency and load | Check `ceph osd df` and `mon_osd_min_in_ratio` before you accept the prediction |
| `DEVICE_HEALTH_TOOMANY`: self-heal would mark too many OSDs out | Low | Cluster refuses to mark more out | Add capacity or replace in batches; see section 9 |
| A manual life-expectancy edit is overwritten | High | False sense of safety | Change the source of the prediction, not the stored value |
| Trusting the prediction alone | Medium | Missed failure or wasted replacement | Read SMART attributes and `dmesg` yourself |

## 8. Pre-operation health checks

```bash
ceph health detail
ceph device ls
ceph osd df tree
ceph config get mon mon_osd_min_in_ratio
```

## 9. Procedure

### Step 1 — List devices and the daemons that use them

```bash
ceph device ls
ceph device ls-by-host ceph-osd-01
ceph device info EXAMPLE_HDD_0001
```

Illustrative output:

```text
DEVICE            HOST:DEV              DAEMONS  LIFE EXPECTANCY
EXAMPLE_HDD_0001  ceph-osd-01:sdb      osd.4    2027-03-01 to 2027-06-01
EXAMPLE_HDD_0002  ceph-osd-01:sdc      osd.5    -
```

`ceph device info <devid>` shows the metadata and the daemons that use the device. Use it to map a device ID to an OSD
before you touch hardware.

### Step 2 — Turn on monitoring and scrape

```bash
ceph device monitoring on
ceph device scrape-health-metrics            # all devices, now
ceph device get-health-metrics EXAMPLE_HDD_0001
```

Metrics are collected automatically on a schedule once monitoring is on. A manual scrape is useful after a
hardware change.

### Step 3 — Read the prediction and the health alerts

```bash
ceph device predict-life-expectancy EXAMPLE_HDD_0001
ceph device check-health
ceph health detail | grep -i DEVICE_HEALTH
```

Prediction modes come from `device_failure_prediction_mode` (`none` or `local`). Predictions run in the background, so
life expectancy can be blank for a long time after a new install.

### Step 4 — Decide

| Finding | Action |
|---|---|
| `DEVICE_HEALTH` and the OSD is `in` | Plan replacement. Let self-heal mark the OSD `out`, or mark it `out` yourself during a quiet window. |
| `DEVICE_HEALTH_IN_USE` | Data is still on the OSD. Wait for migration, or check why it cannot leave. |
| `DEVICE_HEALTH_TOOMANY` | Stop automatic `out` for other devices. Add OSDs or replace in batches. |
| SMART reports reallocated or pending sectors, but no Ceph alert | Treat the disk as suspect. Replace it when it is convenient, and watch for `BLUESTORE` alerts. |

To mark an OSD out during planned replacement (not a failure):

```bash
OSD_ID=4
ceph osd out $OSD_ID
```

Then follow [replace a failed disk](replace-failed-disk.md), which covers draining and `--replace`.

### Step 5 — Locate the drive

```bash
ceph device light on EXAMPLE_HDD_0001 ident
ceph device light off EXAMPLE_HDD_0001 ident
```

Blinking the LED depends on the enclosure, HBA and kernel. If it fails, the command does not change the drive.

## 10. Expected output

Illustrative output of ceph health detail:

```text
HEALTH_WARN 1 device(s) have a predicted failure within the warning threshold
[WRN] DEVICE_HEALTH: 1 device(s) expect failure soon
    EXAMPLE_HDD_0001 ceph-osd-01:sdb expected failure in less than 2 weeks
```

## 11. Validation

```bash
ceph health detail
ceph device check-health
ceph device get-health-metrics EXAMPLE_HDD_0001 | head
```

After replacement, the health alert clears only when the old device has left `ceph device ls`.

## 12. Rollback

- Turn monitoring off: `ceph device monitoring off`.
- Clear a stored life expectancy you set by hand: `ceph device rm-life-expectancy <devid>`. Check the name in
  `src/mgr/MgrCommands.h`; the command is in the manager table.
- Bring an OSD back in: `ceph osd in $OSD_ID`. Only do this when the device is healthy enough to hold data.

## 13. Escalation

`DEVICE_HEALTH_TOOMANY`, `BLUESTORE_*` alerts with read errors, or an OSD that flaps. Use
[OSD down](../../runbooks/osd-down.md) and [slow ops](../../runbooks/slow-ops.md), and involve the hardware owner.

## 14. Post-operation checks

- Keep `ceph device ls` current: remove old devices from the inventory after replacement.
- Check the next scrape and the prediction for the new device after a week.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/devices/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/>
