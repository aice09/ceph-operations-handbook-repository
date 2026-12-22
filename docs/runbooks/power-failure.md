---
title: "Power failure"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Power failure

## Impact and data-loss risk

BlueStore and the monitors survive a sudden power cut when the disks keep their promises. Data that Ceph acknowledged is
lost only when a drive or a controller acknowledges a write that is not yet on flash. Drives without power-loss protection
and controllers with a dead write-cache battery are the usual causes.

Until quorum returns, no I/O is served. Do not force OSDs up to speed the restart: peering of many PGs at once uses a lot of
memory, and OSDs that run out of memory take each other down.

## Decision tree

```mermaid
flowchart TD
  A[Power is back] --> B{Network, DNS and NTP up}
  B -- no --> C[Repair these first]
  B -- yes --> D[Start the monitors]
  D --> E{Quorum}
  E -- no --> M[Monitor quorum loss]
  E -- yes --> F[Set noout and norebalance, start managers and OSDs in groups]
  F --> G{All PGs active}
  G -- no --> I[Inactive PGs]
  G -- yes --> H[MDS, RGW, clients, then deep scrub]
```

## Diagnosis

Check the time first. Monitors with wrong clocks after a cold start cannot form a stable quorum.

```bash
chronyc tracking
systemctl --failed
ceph -s --connect-timeout 10
ceph mon stat
ceph osd tree down
ceph health detail
```

`ceph -s --connect-timeout 10` answers quickly when there is no quorum. A timeout means the monitors are not in quorum
yet; use [monitor quorum loss](mon-quorum-loss.md).

## Remediation

Follow [power failure recovery](../sop/lifecycle/power-failure-recovery.md) for the full start order. In short:

1. Switches, DNS and NTP first, then the monitor hosts, then the OSD hosts, then MDS, RGW and clients.
2. As soon as there is quorum, stop the cluster from moving data while OSDs return:

```bash
ceph osd set noout
ceph osd set norebalance
```

3. Start the OSD hosts in small groups. Watch `ceph -s` between groups.
4. For each OSD that does not start, read its log with `cephadm logs --name osd.ID`. An `Input/output error` or a RocksDB
   corruption message means the drive lost writes it had acknowledged. If the PGs of that OSD are active elsewhere,
   [recreate the OSD](../sop/osd/recreate-osd.md). If they are not, leave the disk untouched and open
   [inactive PGs](inactive-pgs.md).
5. When all PGs are active, remove the flags:

```bash
ceph osd unset norebalance
ceph osd unset noout
```

## Validation

```bash
ceph pg stat
ceph fs status
ceph osd dump | grep ^flags
```

Silent corruption after a power cut can surface later. Deep-scrub the pools that matter most first, for example
`ceph osd pool deep-scrub rbd`, and watch for `PG_DAMAGED` over the following days. Scrubs can also be started per PG
with `ceph pg deep-scrub PGID`.

## Escalation

Escalate when more than one failure domain lost OSDs for good, or when several monitor stores are corrupt. Escalate
also when an OSD that will not start holds the only active copy of a PG.

## Official references

- [Troubleshooting Monitors](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Storage Devices](https://docs.ceph.com/en/umbrella/rados/configuration/storage-devices/)
