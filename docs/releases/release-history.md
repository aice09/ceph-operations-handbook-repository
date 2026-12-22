---
title: "Ceph release history"
doc_type: reference
classification: SAFE
applies_to: "all Ceph releases"
deployment: "any"
verified: "2026-12-22"
---

# Ceph release history

Every stable series Ceph has published, newest first.

<!-- GENERATED:verified -->
Tables generated 2026-12-23 from upstream `releases.yml`.
<!-- END -->

<!-- GENERATED:history -->
| # | Codename | Series | First stable | Last patch | Last patch date | Target EOL (estimate) | Actual EOL | Status |
|---|---|---|---|---|---|---|---|---|
| 21 | [Umbrella](https://docs.ceph.com/en/latest/releases/umbrella/) | 21.2 | 2026-10-28 | 21.2.2 | 2026-12-21 | 2028-06-01 | — | Maintained |
| 20 | [Tentacle](https://docs.ceph.com/en/latest/releases/tentacle/) | 20.2 | 2025-11-18 | 20.2.6 | 2026-12-21 | 2027-06-01 | — | Maintained |
| 19 | [Squid](https://docs.ceph.com/en/latest/releases/squid/) | 19.2 | 2024-09-26 | 19.2.8 | 2026-12-21 | 2026-12-02 | — | Maintained; target EOL passed |
| 18 | [Reef](https://docs.ceph.com/en/latest/releases/reef/) | 18.2 | 2023-08-07 | 18.2.8 | 2026-03-20 | 2026-03-20 | 2026-03-20 | Archived (EOL) |
| 17 | [Quincy](https://docs.ceph.com/en/latest/releases/quincy/) | 17.2 | 2022-04-19 | 17.2.9 | 2025-05-27 | 2024-06-01 | 2025-01-13 | Archived (EOL) |
| 16 | [Pacific](https://docs.ceph.com/en/latest/releases/pacific/) | 16.2 | 2021-03-31 | 16.2.15 | 2024-03-04 | 2023-10-01 | 2024-03-04 | Archived (EOL) |
| 15 | [Octopus](https://docs.ceph.com/en/latest/releases/octopus/) | 15.2 | 2020-03-23 | 15.2.17 | 2022-08-09 | 2022-06-01 | 2022-08-09 | Archived (EOL) |
| 14 | [Nautilus](https://docs.ceph.com/en/latest/releases/nautilus/) | 14.2 | 2019-03-19 | 14.2.22 | 2021-06-30 | 2021-06-01 | 2021-06-30 | Archived (EOL) |
| 13 | [Mimic](https://docs.ceph.com/en/latest/releases/mimic/) | 13.2 | 2018-06-01 | 13.2.10 | 2020-04-23 | 2020-06-01 | 2020-07-22 | Archived (EOL) |
| 12 | [Luminous](https://docs.ceph.com/en/latest/releases/luminous/) | 12.2 | 2017-08-28 | 12.2.13 | 2020-01-31 | 2019-06-01 | 2020-03-01 | Archived (EOL) |
| 11 | [Kraken](https://docs.ceph.com/en/latest/releases/kraken/) | 11.2 | 2017-01-19 | 11.2.1 | 2017-08-01 | 2017-08-01 | 2017-08-01 | Archived (EOL) |
| 10 | [Jewel](https://docs.ceph.com/en/latest/releases/jewel/) | 10.2 | 2016-04-20 | 10.2.11 | 2018-07-11 | 2018-06-01 | 2018-07-01 | Archived (EOL) |
| 9 | [Infernalis](https://docs.ceph.com/en/latest/releases/infernalis/) | 9.2 | 2015-11-03 | 9.2.1 | 2016-02-01 | — | 2016-04-01 | Archived (EOL) |
| 8 | [Hammer](https://docs.ceph.com/en/latest/releases/hammer/) | 0.94 | 2015-04-07 | 0.94.10 | 2017-02-01 | 2017-05-01 | 2017-08-01 | Archived (EOL) |
| 7 | [Giant](https://docs.ceph.com/en/latest/releases/giant/) | 0.87 | 2014-10-29 | 0.87.2 | 2015-04-01 | — | 2015-04-01 | Archived (EOL) |
| 6 | [Firefly](https://docs.ceph.com/en/latest/releases/firefly/) | 0.80 | 2014-05-06 | 0.80.11 | 2015-11-01 | 2016-01-01 | 2016-04-01 | Archived (EOL) |
| 5 | [Emperor](https://docs.ceph.com/en/latest/releases/emperor/) | 0.72 | 2013-11-07 | 0.72.2 | 2013-12-01 | — | 2014-05-01 | Archived (EOL) |
| 4 | [Dumpling](https://docs.ceph.com/en/latest/releases/dumpling/) | 0.67 | 2013-08-13 | 0.67.11 | 2014-09-01 | 2015-03-01 | 2015-05-01 | Archived (EOL) |
| 3 | [Cuttlefish](https://docs.ceph.com/en/latest/releases/cuttlefish/) | 0.61 | 2013-05-06 | 0.61.9 | 2013-10-17 | — | not recorded | Archived (EOL) |
| 2 | [Bobtail](https://docs.ceph.com/en/latest/releases/bobtail/) | 0.56 | 2012-12-31 | 0.56.7 | 2013-08-27 | — | not recorded | Archived (EOL) |
| 1 | [Argonaut](https://docs.ceph.com/en/latest/releases/argonaut/) | 0.48 | 2012-07-02 | 0.48.3 | 2013-01-07 | — | not recorded | Archived (EOL) |
<!-- END -->

How to read the dates:

- **Target EOL** is upstream's estimate and moves. **Actual EOL** is what happened.
- `releases.yml` records only the month for releases before Mimic, shown as day `01`. *First stable* for those series
  uses the exact date of the git tag instead. *Last patch* and *EOL* dates ending in `-01` are month precision.
- Argonaut, Bobtail and Cuttlefish are not in `releases.yml`; their dates are the dates of the `v0.48argonaut` to
  `v0.48.3argonaut`, `v0.56` to `v0.56.7` and `v0.61` to `v0.61.9` tags. Upstream records no EOL date for them.
- Upstream's Dumpling notes contain a draft for 0.67.12, but `releases.yml` ends at 0.67.11.

> **Next series:** the release-cycle page names 22 *Vampire*. A `v22.0.0` development tag exists; there is no stable
> release. See [version numbering](version-numbering.md).

## Headline changes and upgrade notes per series

Condensed from each series' first stable release notes (linked in the table above).

| Series | Major changes | Upgrade considerations |
|---|---|---|
| Umbrella 21.2 | CephX `aes256k` keys by default; fast EC direct reads and OMAP; optional monitor store backups; CRUSH-bucket-scoped OSD upgrades; userspace fscrypt for CephFS; RGW bucket logging and AES-256-GCM SSE; dashboard on Carbon | Containers are Rocky 10 and need **x86-64-v3** CPUs; Python 3.9+ on cephadm hosts; `mon_target_pg_per_osd` 100→200 and `mon_max_pg_per_osd` 250→500 may split PGs. The HDD OSD shard defaults the notes list (`osd_op_num_shards_hdd` 5→1) already changed in Squid 19.2.2 |
| Tentacle 20.2 | FastEC (opt-in per pool); BlueStore compression and faster WAL; SMB manager module; `mgmt-gateway`; `certmgr`; instant RBD import from another cluster; data availability score | `restful` and `zabbix` modules removed; go straight to 20.2.4 or later when coming from 19.2.6+ |
| Squid 19.2 | RGW user accounts and IAM APIs; BlueStore snapshot performance and RocksDB LZ4 by default; faster RBD `diff-iterate`; Crimson tech preview | From Quincy or Reef; `ceph pg dump --format json` output changed |
| Reef 18.2 | Read balancer; RocksDB 7.9.2; multisite bucket resharding; compression with SSE; layered RBD encryption | **FileStore no longer supported**: convert every OSD to BlueStore first; cache tiering deprecated |
| Quincy 17.2 | mClock scheduler by default for BlueStore; global autoscaler flag; dashboard cluster-expansion wizard | FileStore deprecated; **LevelDB removed**: migrate mon and OSD stores first; `device_health_metrics` pool becomes `.mgr` |
| Pacific 16.2 | cephadm-driven upgrades; RocksDB sharding; balancer on by default (upmap); RBD persistent write-back cache; first RBD client-side encryption; S3 Select | From Nautilus or Octopus |
| Octopus 15.2 | **cephadm**; health mutes; PG autoscaler on by default; RBD snapshot mirroring | From Mimic or Nautilus |
| Nautilus 14.2 | PG merging; **msgr2** with on-wire encryption; device health; dashboard management features; Beast default RGW frontend | From Luminous or Mimic; enable msgr2 after the upgrade |
| Mimic 13.2 | Central config store in the monitors; stable CephFS snapshots; async recovery | From Luminous only |
| Luminous 12.2 | **BlueStore**; mandatory ceph-mgr; built-in dashboard; device classes; upmap; EC overwrites; RGW dynamic resharding | From Jewel or Kraken; deploy ceph-mgr; pools need an application tag |
| Kraken 11.2 | BlueStore on-disk format stabilises; AsyncMessenger default; first ceph-mgr; RBD on EC pools (experimental) | From Jewel 10.2.z; set `sortbitwise` first |
| Jewel 10.2 | **CephFS declared stable**; RBD mirroring; rewritten RGW multisite; AWS SigV4; BlueStore experimental | From Hammer 0.94.4+ or Infernalis |
| Infernalis 9.2 | systemd; daemons run as user `ceph`; unified op queue; `rbd du` | From Hammer 0.94.4+; file ownership changes to `ceph:ceph` |
| Hammer 0.94 | straw2 buckets; RGW versioning and bucket index sharding; RBD object map; `ceph osd df` | From Giant or Firefly |
| Giant 0.87 | Locally repairable codes; degraded vs misplaced reporting; CephFS journal tools | From Firefly; older clusters go through Firefly |
| Firefly 0.80 | **Erasure coding**; cache tiering; primary affinity | From Dumpling or later; order is mon, OSD, then MDS/RGW |
| Emperor 0.72 | RGW bucket quotas; radosgw-agent multi-datacenter replication; per-pool stats | From Dumpling with no ordering limits; from Cuttlefish with ordering limits |
| Dumpling 0.67 | RGW multi-site regions; REST admin API; librados object namespaces | Cuttlefish and Dumpling monitors cannot talk to each other: upgrade all mons quickly |
| Cuttlefish 0.61 | ceph-deploy preferred for provisioning; OSDs verify CRUSH position at start | Read the notes back to 0.56.4 when coming from Bobtail |
| Bobtail 0.56 | Regular deep scrubbing; RBD copy-on-write clones; better OSD threading | From Argonaut |
| Argonaut 0.48 | First stable release | OSDs migrate their disk format on first start |

## All point releases

Missing numbers (for example 18.2.3) were never published as releases upstream.

<!-- GENERATED:points -->
| Series | Point releases, newest first |
|---|---|
| Umbrella | 21.2.2 (2026-12-21), 21.2.1 (2026-12-16), 21.2.0 (2026-10-28) |
| Tentacle | 20.2.6 (2026-12-21), 20.2.5 (2026-11-02), 20.2.4 (2026-08-19), 20.2.3 (2026-08-05), 20.2.2 (2026-06-16), 20.2.1 (2026-04-06), 20.2.0 (2025-11-18) |
| Squid | 19.2.8 (2026-12-21), 19.2.7 (2026-10-12), 19.2.6 (2026-08-19), 19.2.5 (2026-07-14), 19.2.4 (2026-06-01), 19.2.3 (2025-07-28), 19.2.2 (2025-04-10), 19.2.1 (2025-02-06), 19.2.0 (2024-09-26) |
| Reef | 18.2.8 (2026-03-20), 18.2.7 (2025-05-08), 18.2.6 (2025-04-21), 18.2.5 (2025-04-10), 18.2.4 (2024-07-24), 18.2.2 (2024-03-11), 18.2.1 (2023-12-18), 18.2.0 (2023-08-07) |
| Quincy | 17.2.9 (2025-05-27), 17.2.8 (2024-11-25), 17.2.7 (2023-10-30), 17.2.6 (2023-04-10), 17.2.5 (2022-10-19), 17.2.4 (2022-09-30), 17.2.3 (2022-07-29), 17.2.2 (2022-07-21), 17.2.1 (2022-06-23), 17.2.0 (2022-04-19) |
| Pacific | 16.2.15 (2024-03-04), 16.2.14 (2023-08-30), 16.2.13 (2023-05-09), 16.2.12 (2023-04-14), 16.2.11 (2023-01-26), 16.2.10 (2022-07-21), 16.2.9 (2022-05-19), 16.2.8 (2022-05-16), 16.2.7 (2021-12-14), 16.2.6 (2021-09-16), 16.2.5 (2021-07-08), 16.2.4 (2021-05-13), 16.2.3 (2021-05-06), 16.2.2 (2021-05-05), 16.2.1 (2021-04-19), 16.2.0 (2021-03-31) |
| Octopus | 15.2.17 (2022-08-09), 15.2.16 (2022-03-01), 15.2.15 (2021-10-20), 15.2.14 (2021-08-05), 15.2.13 (2021-05-26), 15.2.12 (2021-05-13), 15.2.11 (2021-04-19), 15.2.10 (2021-03-18), 15.2.9 (2021-02-23), 15.2.8 (2020-12-16), 15.2.7 (2020-11-30), 15.2.6 (2020-11-18), 15.2.5 (2020-09-16), 15.2.4 (2020-06-30), 15.2.3 (2020-05-29), 15.2.2 (2020-05-18), 15.2.1 (2020-04-09), 15.2.0 (2020-03-23) |
| Nautilus | 14.2.22 (2021-06-30), 14.2.21 (2021-05-13), 14.2.20 (2021-04-19), 14.2.19 (2021-03-30), 14.2.18 (2021-03-15), 14.2.17 (2021-03-11), 14.2.16 (2020-12-16), 14.2.15 (2020-11-23), 14.2.14 (2020-11-18), 14.2.13 (2020-11-02), 14.2.12 (2020-09-21), 14.2.11 (2020-08-11), 14.2.10 (2020-06-26), 14.2.9 (2020-04-15), 14.2.8 (2020-03-03), 14.2.7 (2020-01-31), 14.2.6 (2020-01-09), 14.2.5 (2019-12-10), 14.2.4 (2019-09-17), 14.2.3 (2019-09-04), 14.2.2 (2019-07-17), 14.2.1 (2019-04-29), 14.2.0 (2019-03-19) |
| Mimic | 13.2.10 (2020-04-23), 13.2.9 (2020-04-16), 13.2.8 (2019-12-13), 13.2.7 (2019-11-25), 13.2.6 (2019-06-04), 13.2.5 (2019-03-13), 13.2.4 (2019-01-07), 13.2.3 (2019-01-07), 13.2.2 (2018-09-01), 13.2.1 (2018-07-01), 13.2.0 (2018-06-01) |
| Luminous | 12.2.13 (2020-01-31), 12.2.12 (2019-04-12), 12.2.11 (2019-01-31), 12.2.10 (2018-11-27), 12.2.9 (2018-11-01), 12.2.8 (2018-09-01), 12.2.7 (2018-07-01), 12.2.6 (2018-07-01), 12.2.5 (2018-04-01), 12.2.4 (2018-02-01), 12.2.3 (2018-02-01), 12.2.2 (2017-12-01), 12.2.1 (2017-09-01), 12.2.0 (2017-08-01) |
| Kraken | 11.2.1 (2017-08-01), 11.2.0 (2017-01-01) |
| Jewel | 10.2.11 (2018-07-11), 10.2.10 (2017-10-01), 10.2.9 (2017-07-01), 10.2.8 (2017-07-01), 10.2.7 (2017-04-01), 10.2.6 (2017-03-01), 10.2.5 (2016-12-01), 10.2.4 (2016-12-01), 10.2.3 (2016-09-01), 10.2.2 (2016-06-01), 10.2.1 (2016-05-01), 10.2.0 (2016-04-01) |
| Infernalis | 9.2.1 (2016-02-01), 9.2.0 (2015-11-01) |
| Hammer | 0.94.10 (2017-02-01), 0.94.9 (2016-08-01), 0.94.8 (2016-08-01), 0.94.7 (2016-05-01), 0.94.6 (2016-02-01), 0.94.5 (2015-10-01), 0.94.4 (2015-10-01), 0.94.3 (2015-08-01), 0.94.2 (2015-06-01), 0.94.1 (2015-04-01), 0.94 (2015-04-01) |
| Giant | 0.87.2 (2015-04-01), 0.87.1 (2015-02-01), 0.87 (2014-10-01) |
| Firefly | 0.80.11 (2015-11-01), 0.80.10 (2015-07-01), 0.80.9 (2015-03-01), 0.80.8 (2015-01-01), 0.80.7 (2014-10-01), 0.80.6 (2014-10-01), 0.80.5 (2014-07-01), 0.80.4 (2014-07-01), 0.80.3 (2014-07-01), 0.80.2 (2014-07-01), 0.80.1 (2014-05-01), 0.80 (2014-05-01) |
| Emperor | 0.72.2 (2013-12-01), 0.72.1 (2013-11-01), 0.72 (2013-11-01) |
| Dumpling | 0.67.11 (2014-09-01), 0.67.10 (2014-08-01), 0.67.9 (2014-05-01), 0.67.8 (2014-05-01), 0.67.7 (2014-02-01), 0.67.6 (2014-02-01), 0.67.5 (2013-12-01), 0.67.4 (2013-10-01), 0.67.3 (2013-09-01), 0.67.2 (2013-08-01), 0.67.1 (2013-08-01), 0.67 (2013-08-01) |
<!-- END -->

## Official references

- <https://docs.ceph.com/en/latest/releases/>
- <https://github.com/ceph/ceph/blob/main/doc/releases/releases.yml>
- <https://github.com/ceph/ceph/tags>
