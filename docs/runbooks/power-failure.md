---
title: "Power failure"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Power failure

## Impact and data-loss risk

BlueStore and the monitors survive a sudden power cut if the disks keep their promises. Data that Ceph acknowledged is lost only when
drives or controllers cache writes without power protection. Consumer SSDs and controllers with a dead battery are the usual culprits.

## Decision tree

```mermaid
flowchart TD
  A[Power is back] --> B[Network, DNS, NTP up?]
  B -- no --> C[Repair these first]
  B -- yes --> D[Start monitors]
  D --> E{Quorum?}
  E -- no --> M[mon-quorum-loss]
  E -- yes --> F[Set noout, start managers and OSDs]
  F --> G{All PGs active?}
  G -- no --> I[inactive-pgs]
  G -- yes --> H[MDS, RGW, clients, deep scrub]
```

## Diagnosis

```bash
chronyc tracking
systemctl --failed
ceph -s --connect-timeout 10
ceph mon stat
ceph osd tree down
ceph health detail
```

Monitors with wrong clocks after a cold start cannot form a stable quorum. Check time first.

## Remediation

Follow [power failure recovery](../sop/lifecycle/power-failure-recovery.md) for the full order. In short:

1. Switches, DNS and NTP; then monitor hosts; then OSD hosts; then MDS, RGW and clients.
2. As soon as there is quorum:

```bash
ceph osd set noout
ceph osd set norebalance
```

3. Start OSD hosts in small groups. Peering of thousands of PGs at once uses a lot of memory.
4. For each OSD that does not start, read its log. `Input/output error` or a RocksDB corruption message means that the drive lied about
   flushed writes. If its PGs are active elsewhere, [recreate it](../sop/osd/recreate-osd.md). If not, keep it untouched and open
   [inactive PGs](inactive-pgs.md).
5. When all PGs are active:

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

Deep-scrub everything over the next days and look for `PG_DAMAGED`: silent corruption after a power cut shows up there. Start with the
pools that matter most: `ceph osd pool deep-scrub rbd`.

## Escalation

Escalate when more than one failure domain lost OSDs for good, or when several monitor stores are corrupt.

## Official references

- [Troubleshooting Monitors](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Storage Devices](https://docs.ceph.com/en/umbrella/rados/configuration/storage-devices/)
