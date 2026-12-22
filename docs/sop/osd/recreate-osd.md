---
title: "Recreate an OSD on the same disk"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm; package-based (ceph-volume)"
verified: "2026-12-22"
---

# Recreate an OSD on the same disk

> **CRITICAL** — wipes a healthy disk and refills it over the network. One copy of its PGs is missing until backfill ends.

## 1. Purpose

Rebuild an OSD in place: to change its layout (encryption, DB placement, OSDs per device, allocation size), to clear
corruption that a repair cannot fix, or to migrate from Filestore.

## 2. Scope

The disk is good. If it is not, [replace it](replace-disk.md). If only the DB location is wrong, moving BlueFS
([BlueStore troubleshooting](bluestore-troubleshooting.md)) is cheaper than recreating.

## 3. Applicable versions

19.2, 20.2, 21.2. Filestore OSDs must be converted before running any of them.

## 4. Deployment method

cephadm, with the `ceph-volume` equivalent.

## 5. Prerequisites

- All PGs `active+clean`, and the new layout is written in the OSD spec and tested with `--dry-run`.
- One OSD, or one failure domain, at a time.

## 6. Required privileges

`client.admin`; root on the host for the package-based path.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Another disk fails during backfill | Low | Fewer than `min_size` copies: I/O stops | Drain first instead of destroying a full OSD |
| Spec rebuilds with the old layout | Medium | Work repeated | Dry run before destroying |

## 8. Pre-operation health checks

```bash
OSD_ID=12
ceph health detail
ceph pg stat
ceph osd ok-to-stop $OSD_ID
ceph osd df tree
```

## 9. Procedure

### Step 1 — Drain

```bash
OSD_ID=12
ceph osd out $OSD_ID
while ! ceph osd safe-to-destroy $OSD_ID; do sleep 60; done
```

With only as many hosts as replicas the drain cannot finish. Either accept the loss of redundancy, or add a disk first.

### Step 2 — Destroy and rebuild

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `safe-to-destroy` passed for this OSD ID.
> - [ ] Every PG is `active+clean`.
> - [ ] The dry run shows the wanted layout on this device.

cephadm wipes the device and reuses the ID when the spec matches it:

```bash
OSD_ID=12
ceph orch osd rm $OSD_ID --replace --zap
ceph orch osd rm status
```

Package-based:

```bash
OSD_ID=12
DEV=/dev/sdf
systemctl stop ceph-osd@$OSD_ID
ceph osd destroy $OSD_ID --yes-i-really-mean-it
ceph-volume lvm zap --destroy $DEV
ceph-volume lvm create --osd-id $OSD_ID --data $DEV
```

### Step 3 — Take it back in

```bash
OSD_ID=12
ceph osd in $OSD_ID
```

A recreated OSD normally boots `in`; the command is harmless if it already is.

## 10. Expected output

`ceph osd tree` shows `destroyed`, then `up` with the same ID and weight. In the lab a recreated OSD refilled and every PG
was `active+clean` within 20 seconds; a 16 TB disk needs many hours.

## 11. Validation

```bash
OSD_ID=12
ceph osd metadata $OSD_ID | grep -E '"(osd_objectstore|bluefs_dedicated_db|bluestore_min_alloc_size|devices)"'
ceph pg stat
```

## 12. Rollback

None after the zap. Until then the OSD can be reattached:
[accidental OSD removal](../../runbooks/accidental-osd-removal.md).

## 13. Escalation

Stop the campaign when a second OSD fails or any PG becomes inactive.

## 14. Post-operation checks

Wait for `active+clean` before the next OSD. Record which OSDs already have the new layout.

## 15. Official references

- [BlueStore Migration](https://docs.ceph.com/en/umbrella/rados/operations/bluestore-migration/)
- [List Devices](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [zap](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/zap/)
