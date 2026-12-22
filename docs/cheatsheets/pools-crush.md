---
title: "Cheatsheet: pools, CRUSH rules and erasure-code profiles"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Cheatsheet: pools, CRUSH rules and erasure-code profiles

> **CAUTION** — pool and CRUSH changes move data or change redundancy. Pool deletion, `size 1`, and `crush rule`
> removal under load are covered in [danger commands](danger-commands.md). They are not listed here.

Background: [pools and CRUSH](../storage/pools-and-crush.md), [erasure coding](../storage/erasure-coding.md),
[pg autoscaler and balancer](../storage/pg-autoscaler-and-balancer.md).

## Pools

| Command | What it does | Class |
|---|---|---|
| `ceph osd pool ls [detail]` | Lists pools; `detail` adds size, rule, flags and application. | SAFE |
| `ceph osd pool get <pool> <var>\|all` | Reads one pool parameter, or all of them. | SAFE |
| `ceph osd pool get-quota <pool>` | Object and byte quota. | SAFE |
| `ceph osd pool stats [pool]` | Client and recovery I/O per pool. | SAFE |
| `ceph osd pool autoscale-status` | Autoscaler targets and current PG counts. | SAFE |
| `ceph osd pool create <pool> [pg_num] [replicated\|erasure] [erasure_code_profile] [rule] ...` | Creates a pool. Its `autoscale_mode` argument takes `on`, `off` or `warn`. | CAUTION |
| `ceph osd pool set <pool> <var> <value>` | Sets one parameter (see the variable list below). | CAUTION |
| `ceph osd pool set-quota <pool> max_objects\|max_bytes <value>` | Sets a quota. `0` removes it. | CAUTION |
| `ceph osd pool rename <src> <dst>` | Renames a pool. Clients that name the old pool stop working. | CAUTION |
| `ceph osd pool application enable <pool> <app>` | Tags a pool for `rbd`, `cephfs` or `rgw` (needed before use). | CAUTION |
| `ceph osd pool application get [pool] [app] [key]` | Shows application metadata. | SAFE |
| `ceph osd pool application disable <pool> <app>` | Removes a tag. Clients of that application may fail. | CAUTION |
| `ceph osd pool mksnap <pool> <snap>` / `rmsnap <pool> <snap>` | Pool-level snapshot. | CAUTION |
| `ceph osd pool rm <pool> <pool> --yes-i-really-really-mean-it` | Deletes a pool and its data. | CRITICAL (see danger commands) |

Pool parameters accepted by `ceph osd pool set` include the following. Each one is a value the monitor accepts, not a
recommendation:

- Redundancy and placement: `size`, `min_size`, `crush_rule`, `pg_num`, `pgp_num`, `pg_num_min`, `pg_num_max`,
  `pg_autoscale_mode`, `pg_autoscale_bias`, `target_size_ratio`, `target_size_bytes`, `bulk`.
- Safety flags: `nodelete`, `nopgchange`, `nosizechange`, `noscrub`, `nodeep-scrub`. Each takes `1` (set) or `0`
  (unset). Set `nodelete 1` on a pool that holds data you cannot rebuild. The upstream reference only says the flag is
  set or unset. **UNVERIFIED** — the docs do not state that `nodelete` makes `osd pool rm` refuse; confirm in the
  monitor source (not in this snapshot) before relying on it as a delete guard. `mon_allow_pool_delete` is the
  documented guard.
- Erasure coding: `allow_ec_overwrites`, `allow_ec_optimizations`, `fast_read`.
- Compression: `compression_mode`, `compression_algorithm`, `compression_required_ratio`.
- Scrub intervals: `scrub_min_interval`, `scrub_max_interval`, `deep_scrub_interval`.

```bash
POOL=rbd-prod
ceph osd pool get "$POOL" all
ceph osd pool set "$POOL" nodelete 1
```

`ceph osd pool set $POOL size N` changes the number of replicas; the cluster copies data to reach the new size.
Going below 2 removes redundancy. Use the [danger commands](danger-commands.md) table before changing `size` to 1.

## CRUSH map and rules

| Command | What it does | Class |
|---|---|---|
| `ceph osd crush tree [--show-shadow]` | CRUSH hierarchy with classes. | SAFE |
| `ceph osd crush ls <node>` | Items under one bucket. | SAFE |
| `ceph osd crush dump` | Full CRUSH map as JSON. | SAFE |
| `ceph osd crush class ls` | Device classes in use. | SAFE |
| `ceph osd crush get-device-class <id>...` | Class of each OSD. | SAFE |
| `ceph osd crush rule ls` | Rule names. | SAFE |
| `ceph osd crush rule dump [name]` | One rule or all rules. | SAFE |
| `ceph osd crush rule create-replicated <name> <root> <type> [class]` | Replicated rule: start at `root`, spread across buckets of `type`, use devices of `class`. | CAUTION |
| `ceph osd crush rule create-erasure <name> [profile]` | Rule for an erasure-coded pool. | CAUTION |
| `ceph osd crush rule rename <src> <dst>` | Renames a rule. | CAUTION |
| `ceph osd crush rule rm <name>` | Removes a rule. Remove only after no pool uses it. | CAUTION |
| `ceph osd crush move <name> <loc>...` | Moves a bucket or OSD. Moves data. | CAUTION |
| `ceph osd crush reweight <name> <weight>` | Changes the CRUSH weight. Moves data. | CAUTION |
| `ceph osd crush rm-device-class <id>...` | Clears a device class. | CAUTION |
| `ceph osd crush tunables <profile>` | Sets the CRUSH tunables profile (`legacy`, `firefly`, `jewel`, `optimal`, ...). Can move most data in the cluster. | CAUTION |

The `create-replicated` form takes the failure domain as its third argument. Example from the upstream docs:

```bash
ceph osd crush rule create-replicated replicated-hdd default host hdd
ceph osd pool set rbd-prod crush_rule replicated-hdd
```

Setting `crush_rule` moves every PG of the pool to the new placement. Schedule it like any data move.

## Erasure-code profiles

| Command | What it does | Class |
|---|---|---|
| `ceph osd erasure-code-profile ls` | Profile names. | SAFE |
| `ceph osd erasure-code-profile get <name>` | Profile contents. | SAFE |
| `ceph osd erasure-code-profile set <name> k=<k> m=<m> crush-failure-domain=<domain> ...` | Creates a profile. Add `--force` to change an existing one. Profiles of existing pools do not change. | CAUTION |
| `ceph osd erasure-code-profile rm <name>` | Removes a profile no pool uses. | CAUTION |

The upstream example uses `k=2 m=2 crush-failure-domain=host`. Choose `k` and `m` from the capacity and failure
rules in [capacity planning](../monitoring/capacity-planning.md) and [erasure coding](../storage/erasure-coding.md).

## Related

- [Cluster status](cluster-status.md), [OSD and PG operations](osd-pg.md), [RBD](rbd.md), [CephFS](cephfs.md),
  [RGW](rgw.md).
- Upstream: [CRUSH maps](https://docs.ceph.com/en/umbrella/rados/operations/crush-map/),
  [pools](https://docs.ceph.com/en/umbrella/rados/operations/pools/),
  [erasure-code profiles](https://docs.ceph.com/en/umbrella/rados/operations/erasure-code-profile/).
