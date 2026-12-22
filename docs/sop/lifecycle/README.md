---
title: "Cluster lifecycle: stop, start and maintain"
doc_type: index
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Cluster lifecycle: stop, start and maintain

Nothing here deletes data on purpose. To take something out for good, see [removal](../removal/README.md).

| Task | SOP | Class |
|---|---|---|
| Stop everything (power work, move) | [cluster-shutdown](cluster-shutdown.md) | CRITICAL |
| Start everything | [cluster-startup](cluster-startup.md) | CAUTION |
| Reboot or power off one host | [node-shutdown-reboot](node-shutdown-reboot.md) | CAUTION |
| Maintain MONs and MGRs | [mon-mgr-maintenance](mon-mgr-maintenance.md) | CAUTION |
| Maintain OSDs | [osd-maintenance](osd-maintenance.md) | CAUTION |
| Maintain MDSs | [mds-maintenance](mds-maintenance.md) | CAUTION |
| Maintain object gateways | [rgw-maintenance](rgw-maintenance.md) | CAUTION |
| Patch or reboot all hosts in turn | [rolling-maintenance](rolling-maintenance.md) | CAUTION |
| Come back after a power failure | [power-failure-recovery](power-failure-recovery.md) | CAUTION |
| Come back after a network failure | [network-failure-recovery](network-failure-recovery.md) | CAUTION |

During an incident, begin with the decision trees: [power failure](../../runbooks/power-failure.md),
[network partition](../../runbooks/network-partition.md), [host failure](../../runbooks/host-failure.md).

## Who depends on whom

```mermaid
flowchart BT
  MON[MON quorum: maps, authentication] 
  MGR[MGR: orchestrator, metrics, PG statistics] --> MON
  OSD[OSD: all data] --> MON
  OSD -.reports statistics.-> MGR
  MDS[MDS: CephFS metadata] --> MON
  MDS -->|metadata pool| OSD
  RGW[RGW: S3 and Swift] --> MON
  RGW -->|index, log and data pools| OSD
  GW[NFS, iSCSI, NVMe-oF, SMB, ingress] --> MDS
  GW --> RGW
  GW --> OSD
  C1[CephFS clients] --> MDS
  C1 -->|file data, directly| OSD
  C2[RBD clients] --> OSD
  C3[S3 clients] --> RGW
```

An arrow means "needs". Stop from the top of the chain downwards, and start in reverse:

| Order | Stop | Why now | Start order |
|---|---|---|---|
| 1 | Clients | They flush their caches while everything they need still works | 7 |
| 2 | Gateways (NFS, iSCSI, NVMe-oF, SMB, RGW) | They finish running requests, and they are clients of the MDS and OSDs | 6 |
| 3 | MDS | It must write its journal to the metadata pool, so OSDs must be up | 5 |
| 4 | OSD | No writer is left. They still need the MONs to record that they are down | 4 |
| 5 | MGR | Statistics and the orchestrator were useful until here | 3 |
| 6 | MON | Everything else reads its maps and keys from them | 2 |
| 7 | Hosts, then switches | | 1 |

<a id="maintenance-gate"></a>
## Maintenance gate

`HEALTH_OK` alone never authorises maintenance. It can hide undersized PGs for a while, a monitor that has just stopped,
muted alerts, and the fact that the *next* failure will be an outage. All lines must be true:

| # | Question | Check | Go only if |
|---|---|---|---|
| 1 | Is there an unexplained warning? | `ceph health detail` | Every line is understood; nothing muted by `ceph health mute` is relevant |
| 2 | Is every PG fully redundant? | `ceph pg stat` | All `active+clean` (scrubbing is fine) |
| 3 | Can exactly these daemons stop? | `ceph osd ok-to-stop`, `ceph mon ok-to-stop`, `ceph mds ok-to-stop`, `ceph orch host ok-to-stop` | Success, for **all** of them in **one** call |
| 4 | What happens if one more thing fails? | CRUSH rules, `min_size`, `ceph mon stat` | You accept the answer. `size 3` with `min_size 2` leaves no reserve while one failure domain is down |
| 5 | Is there room to recover? | `ceph osd df tree` | No OSD near `nearfull_ratio` |
| 6 | Is anything else going on? | `ceph orch upgrade status`, `ceph orch host ls`, `ceph osd dump` | No upgrade, no other host in maintenance, no forgotten flag |
| 7 | Do clients cope? | Mounts, S3 load balancer, VM I/O timeouts | They have more than one MON address, and gateways are redundant |

```bash
ceph health detail
ceph pg stat
ceph osd df tree
ceph osd dump | grep -E '^flags|ratio'
ceph mon stat
ceph orch upgrade status
ceph orch host ls
```

A failed `ok-to-stop` means "wait or change the plan". `--force` options do not make the cluster safer.

<a id="osd-flags"></a>
## OSD flags: which ones to use

| Flag | Effect | Host maintenance | Full shutdown |
|---|---|---|---|
| `noout` on a host or OSD (`ceph osd set-group noout HOST`) | Only these OSDs are not marked `out` | **Recommended** by the current documentation; `ceph orch host maintenance enter` sets it | – |
| `noout`, cluster-wide | No OSD is marked `out` | Avoid: a real failure elsewhere is not repaired either | **The only flag** that `cephadm cluster-shutdown` (21.x) sets |
| `norebalance`, `nobackfill`, `norecover` | Stop data movement, `norecover` even repair of degraded objects | Not needed | Not needed: with everything down nothing moves |
| `nodown` | OSD failures are ignored | No. Clients hang on dead OSDs | No |
| `noup` | OSDs cannot join | No | No. A forgotten `noup` blocks the startup |
| `pause` | Blocks all client I/O | No | Optional: proves that no client is left. Clear it **before** you stop, or remember it at startup |

Older runbooks often set `noout`, `norecover`, `norebalance`, `nobackfill`, `nodown` and `pause` together. Current
upstream documentation recommends only `noout`. Each extra flag is one more thing to forget, and `norecover` with
`nobackfill` stops the repair that you want at startup.

Without `noout`, a down OSD is marked `out` after `mon_osd_down_out_interval` (600 s) and its data is rebuilt elsewhere.
If a complete rack goes down, Ceph does not mark its OSDs `out` automatically, because `mon_osd_down_out_subtree_limit`
is `rack`. By default it also stops marking OSDs `out` when fewer than 75 % would stay `in` (`mon_osd_min_in_ratio`).
