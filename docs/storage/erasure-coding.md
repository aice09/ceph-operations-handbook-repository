---
title: "Erasure-coded pools, profiles and FastEC optimizations"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (allow_ec_optimizations: Tentacle and later)"
deployment: "any"
verified: "2026-12-23"
---

# Erasure-coded pools, profiles and FastEC optimizations

> **CAUTION** — `allow_ec_optimizations` cannot be turned off once set on a pool. It changes how new data is stored.
> Test it on a non-production pool first. A profile's `k` and `m` cannot be changed after the pool exists.

## What this page covers

Erasure coding (EC) stores `k` data chunks and `m` coding chunks per object. It costs less space than replication but
costs more CPU and more I/O per write. This page covers profiles, pool creation, the overwrite and optimization flags,
and the one-way FastEC switch introduced in Tentacle.

## Applicable versions

- Profiles, EC pools and `allow_ec_overwrites`: all supported releases.
- `allow_ec_optimizations` (FastEC): added in Tentacle (20.2.0). Its pool flag is `allow_ec_optimizations` (since
  `20.2.0` in the pool table). Not available on Squid 19.2.x.
- The default-setting option `osd_pool_default_flag_ec_optimizations` and the stripe-unit option
  `osd_pool_erasure_code_stripe_unit` are defined in the 21.2.2 source and documented in the pool configuration reference.

## Profiles

```bash
ceph osd erasure-code-profile ls
ceph osd erasure-code-profile get default
ceph osd erasure-code-profile set ec-k4m2-rack \
    k=4 \
    m=2 \
    plugin=isa \
    crush-failure-domain=rack
ceph osd erasure-code-profile get ec-k4m2-rack
```

The `crush-failure-domain` in a profile is used when the pool's CRUSH rule is created. Changing it later changes the
rule created from the profile, not chunks already stored. The raw overhead is `(k+m)/k`: a 4+2 profile stores 1.5 times
the data, a 3+2 profile 1.67 times ([upstream](https://docs.ceph.com/en/umbrella/rados/operations/erasure-code/)).

For Tentacle and later the default plugin for new pools is ISA-L. Jerasure is no longer maintained upstream, so prefer
`plugin=isa` for new profiles (see the Tentacle release notes).

## Creating an EC pool for RBD or CephFS data

Metadata must stay replicated. RBD and CephFS data go to the EC pool; overwrites must be enabled:

```bash
EC_POOL=ec-data
META_POOL=rbd-meta
ceph osd pool create $EC_POOL erasure ec-k4m2-rack
ceph osd pool set $EC_POOL allow_ec_overwrites true
ceph osd pool create $META_POOL 32 32 replicated
ceph osd pool application enable $EC_POOL rbd
ceph osd pool application enable $META_POOL rbd
rbd create --size 100G --data-pool $EC_POOL $META_POOL/image01
```

For CephFS, the EC pool is added as an extra data pool, not as the default data pool. The default data pool holds
backtrace objects on every file, so it should stay replicated ([create a file system](cephfs/create-filesystem.md)).

## FastEC: allow_ec_optimizations

The flag switches a pool to the new EC I/O path. It improves small I/O and removes much of the padding that EC pools
waste. Upstream describes it as designed for RBD and CephFS; RGW gains for many small objects.

```bash
ceph osd pool set $EC_POOL allow_ec_optimizations true
ceph osd pool get $EC_POOL allow_ec_optimizations
```

Rules from the Umbrella 21.2.2 documentation, checked against the option source:

| Rule | Detail |
|---|---|
| Cluster state | All monitors and OSDs must run Tentacle or later. Clients and gateways do not need an upgrade. |
| Plugins | Supported with Jerasure and `reed_sol_van`, and with ISA-L. Other combinations (CLAY, LRC, SHEC) are refused. |
| Stripe unit | Default 4K. Upstream recommends 16K for general I/O. It is set at pool creation (profile `stripe_unit` or `osd_pool_erasure_code_stripe_unit`) and cannot change later. |
| Reversibility | **One-way.** Once set, it cannot be unset, because the stored layout changes. |
| Overwrites | Not implied. `allow_ec_overwrites` must still be set for RBD and CephFS. |

> **Irreversible step** — before setting the flag on a production pool, confirm: (1) `ceph versions` shows only Tentacle
> or later on every mon and OSD; (2) the stripe unit is what you want, because a pool created with 4K stays at 4K;
> (3) you have a rollback plan that is not "turn the flag off", since no such path exists. Taking a copy of the data
> to a new pool is the only way back.

Per the option text in `src/common/options/mon.yaml.in`, `osd_pool_erasure_code_stripe_unit` defaults to `0`, which selects 16 KB when optimizations are enabled and 4 KB otherwise. The main-branch documentation adds rules for multi-zone pools that do not apply to a single-site cluster.

> **UNVERIFIED** — whether `stripe_width` on an optimized pool shows the 16 KB value. Create a test pool with the flag,
> then compare `ceph osd pool get <test-pool> stripe_width` with the profile before using it in production.

## Pool flags

`allow_ec_optimizations` and `allow_ec_overwrites` are separate flags. The optimization flag is not sufficient for RBD
or CephFS on its own. The cluster-wide default for new pools is `osd_pool_default_flag_ec_optimizations`; leaving it
at its default keeps optimizations off for new pools.

## Decision tree

```mermaid
flowchart TD
    A[EC pool wanted] --> B{All mons and OSDs on Tentacle or later}
    B -->|No| C[Use replicated pool or upgrade first]
    B -->|Yes| D{Workload}
    D -->|Large sequential RGW objects| E[Plain EC pool is enough]
    D -->|RBD or CephFS, small I/O| F[EC pool with allow_ec_overwrites and FastEC]
    F --> G{Can you accept one-way change}
    G -->|No| H[Keep optimizations off and benchmark first]
    G -->|Yes| I[Set flag on test pool, then production]
```

## Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/erasure-code/>
- <https://docs.ceph.com/en/umbrella/rados/operations/pools/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/pool-pg-config-ref/>
- <https://docs.ceph.com/en/umbrella/releases/tentacle/>
