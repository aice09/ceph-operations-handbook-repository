---
title: "Erasure coding"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Erasure coding

An EC pool splits each object into `k` data chunks and `m` coding chunks. It survives the loss of `m` failure domains and uses (k+m)/k raw space. It costs more CPU and more I/O for small overwrites than replication.

| Profile | Raw per stored byte | Failures without data loss | Failure domains needed |
|---|---|---|---|
| Replicated size 3 | 3.0 | 2 | 3 |
| k=2 m=2 | 2.0 | 2 | 4 |
| **k=4 m=2** | 1.5 | 2 | 6 |
| k=8 m=3 | 1.375 | 3 | 11 |

If you are not sure, use k=4 m=2. Do not use m=1 in production: after one failure there is no redundancy left.

## Create a profile and a pool

A profile is fixed for the life of the pool. Changing k, m or the plugin means a new pool and a copy of the data.

```bash
ceph osd erasure-code-profile set ec42-hdd k=4 m=2 crush-failure-domain=host crush-device-class=hdd
ceph osd erasure-code-profile get ec42-hdd
ceph osd pool create rgw-data erasure ec42-hdd --bulk
ceph osd pool get rgw-data min_size
```

Always name the plugin and technique if you compare clusters: the `default` profile uses `jerasure` in Squid and `isa` in Tentacle and Umbrella.

Ceph creates a CRUSH rule with the pool's name. `min_size` is k+1. Keep it.

| Mistake | Lab result (19.2.3) |
|---|---|
| Set a different value on an existing profile | `Error EPERM: will not override erasure code profile ec21 because the existing profile ... is different` |
| Too few failure domains | Pool is created, then `pg 9.0 is creating+incomplete, acting [1,NONE,NONE,NONE]`; clients hang |
| `min_size` below k | `Error EINVAL: pool min_size must be between 2 and size, which is set to 3` |
| Remove a profile in use | `Error EBUSY: ecpool pool(s) are using the erasure code profile 'ec21'` |

Never use `--force` to override a profile that a pool uses. The data becomes unreadable.

## Overwrites

RBD and CephFS change data in place, so their EC pool needs overwrites. RGW does not.

```bash
ceph osd pool set rbd-ec-data allow_ec_overwrites true
```

This cannot be undone (`Error EINVAL: ec overwrites cannot be disabled once enabled`) and needs BlueStore OSDs.

## Optimised erasure coding (Tentacle and later)

`allow_ec_optimizations` turns on the new EC I/O path: partial reads, partial writes and parity delta writes. It improves small I/O. Squid does not have it.

| Constraint | Detail |
|---|---|
| Releases | All monitors and OSDs on 20.2.0 or later, and `require_osd_release` at `tentacle` or later. Clients and gateways do not need an upgrade |
| Plugins | Jerasure or ISA-L with technique `reed_sol_van` only |
| Stripe unit | Must be a multiple of 4096 bytes |
| Direction | **Cannot be turned off** |
| Default | Off. `osd_pool_default_flag_ec_optimizations` is `false` in 20.2 and 21.2 |

```bash
ceph osd dump | grep require_osd_release
ceph versions
ceph osd pool set rbd-ec-data allow_ec_optimizations true
```

For a new pool, use a 16 KiB stripe unit, which the documentation recommends with the optimised path. The default is 4 KiB. The stripe unit is fixed at creation.

```bash
ceph osd erasure-code-profile set ec42-fast plugin=isa technique=reed_sol_van k=4 m=2 stripe_unit=16K crush-failure-domain=host crush-device-class=ssd
```

> **UNVERIFIED** — the optimised path was not run. The lab has Squid. Constraints come from the Tentacle and Umbrella documentation and the monitor's error strings. Test it with your workload on a new pool before you enable it on an old one, because you cannot go back.

In Umbrella, with `require_osd_release` at `umbrella`, the flag also gives the pool omap support. Check it with `ceph osd pool get rbd-ec-data supports_omap` (21.2 only).

## Deprecated in Umbrella

Umbrella deprecates the SHEC and CLAY plugins and every Jerasure technique except `reed_sol_van`. It raises a health warning for pools that use them. The next release (Vampire) is planned to remove them. Move such pools by copying data to a new pool.

## Use with RBD, CephFS and RGW

EC pools do not store omap data on releases before Umbrella:

```text
Lab output (19.2.3)
error setting omap value ecpool/NYAN/k: (95) Operation not supported
```

So metadata stays in a replicated pool.

| Service | How | Page |
|---|---|---|
| RBD | `rbd create --size 100G --data-pool rbd-ec-data rbd-prod/archive-01` | [Images](../rbd/images.md#create-an-image-on-an-ec-pool) |
| CephFS | Additional data pool plus a directory layout | [File systems](../cephfs/filesystems.md#add-a-data-pool) |
| RGW | EC pool as the zone's `data_pool`; index and `data_extra_pool` stay replicated | [RGW pools](https://docs.ceph.com/en/umbrella/radosgw/placement/) |

## Official references

- [Erasure code](https://docs.ceph.com/en/umbrella/rados/operations/erasure-code/)
- [Erasure code profiles](https://docs.ceph.com/en/umbrella/rados/operations/erasure-code-profile/)
