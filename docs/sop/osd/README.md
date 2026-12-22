---
title: "OSD and disk operations"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# OSD and disk operations

Adding, replacing and re-creating OSDs, BlueStore metadata devices, cluster flags and weights, memory tuning,
FileStore migration and device health. Removing OSDs for good is in the [removal](../removal/README.md) SOPs.

```mermaid
flowchart TD
  A[Disk or OSD problem] --> B{Is the device failing?}
  B -- yes --> C[Replace a failed disk]
  B -- no --> D{Is the OSD id reusable?}
  D -- yes --> E[Recreate an OSD]
  D -- no --> F[Add OSDs]
  C --> G[Check device health]
  E --> G
  F --> G
```

| Page | Class | Use it to |
|---|---|---|
| [Add OSDs](add-osd.md): specs, one device, package-based | CAUTION | Add new disks |
| [Replace a failed disk](replace-failed-disk.md): `--replace`, destroy vs purge | CRITICAL | Swap a dead drive and keep its ID |
| [Recreate an OSD](recreate-osd.md): destroyed ID, reinstalled host | CRITICAL | Bring an OSD back on a reused or reinstalled device |
| [BlueStore DB and WAL](bluestore-db-wal.md): sizing, spillover, migrate | CRITICAL | Size and move `block.db` and `block.wal` |
| [OSD flags and weights](osd-flags-and-weights.md): `noout`, reweight, upmap | CAUTION | Control data movement and placement |
| [OSD memory](osd-memory.md): `osd_memory_target`, autotune | CAUTION | Set per-OSD memory |
| [FileStore to BlueStore](filestore-to-bluestore.md) | CRITICAL | Convert or retire FileStore OSDs |
| [Device health](device-health.md): SMART, life expectancy | SAFE | Read and act on drive health |
| [CRUSH map verification](crush-verification.md): test a rule and estimate the movement before injecting | CAUTION | Check a CRUSH change offline first |

Read [Replace a failed disk](replace-failed-disk.md) and [Device health](device-health.md) before any disk work. The
runbooks for symptoms are in the [troubleshooting index](../../runbooks/README.md).

## Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/>
- <https://docs.ceph.com/en/umbrella/rados/operations/devices/>
