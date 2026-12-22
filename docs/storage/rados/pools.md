---
title: "RADOS pools"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RADOS pools

A pool sets redundancy, placement and quota for its objects. Most settings can be changed online. Some of them move data.

## Create a pool

```bash
ceph osd pool create app-data --bulk
ceph osd pool application enable app-data myapp
ceph osd pool create app-small 8 --size 3 --target-size-ratio 0.1
ceph osd pool ls detail
```

`--bulk` tells the autoscaler to start with many PGs. Use it for pools that will hold most of the data. Without an explicit rule, a pool uses `osd_pool_default_crush_rule`.

```text
Lab output (19.2.3)
pool 6 'app-data' replicated size 3 min_size 2 crush_rule 0 object_hash rjenkins pg_num 1 pgp_num 1 autoscale_mode on last_change 31 flags hashpspool,bulk stripe_width 0 application myapp read_balance_score 3.00
```

Set the application at creation. Use `rbd`, `cephfs` or `rgw` for the built-in services, or a free name. Do not run `application enable` for CephFS and RGW pools that their own tools create, and use `rbd pool init` for RBD. A pool without one raises `POOL_APP_NOT_ENABLED`, and CephX capabilities based on `tag` do not match it.

Pool names that start with `.` are reserved.

## Size and min_size

| Setting | Meaning | Production value |
|---|---|---|
| `size` | Copies (replicated) or k+m (EC, fixed) | 3 |
| `min_size` | Copies that must be up for client I/O | 2 for size 3; k+1 for EC |

Below `min_size` the PG stops I/O. Clients hang; they do not get an error. This protects the data.

> **Do not set `min_size` to 1 to get I/O back.** A write accepted by one OSD is lost if that OSD fails. See [inactive PGs](../../runbooks/inactive-pgs.md).

`size 1` is refused by default:

```text
Lab output (19.2.3)
Error EPERM: configuring pool size as 1 is disabled by default.
```

Changing `size` from 2 to 3 copies data for the whole pool. Changing `crush_rule` moves it. Check free space first and plan for recovery traffic.

## Settings reference

| Command | Effect on clients |
|---|---|
| `ceph osd pool set P size 3` | Backfill |
| `ceph osd pool set P min_size 2` | None while PGs are complete |
| `ceph osd pool set P crush_rule R` | Data movement |
| `ceph osd pool set P bulk true` | PG splits, then data movement |
| `ceph osd pool set P pg_autoscale_mode warn` | None |
| `ceph osd pool set P compression_mode aggressive` | New writes only |
| `ceph osd pool set P compression_algorithm zstd` | New writes only |
| `ceph osd pool set P nodelete true` | Blocks pool deletion |
| `ceph osd pool rename P Q` | Clients that open the pool by name fail; CephX caps with the old name stop matching |

Set `nodelete true` on every production pool.

## Quotas

```bash
ceph osd pool set-quota app-data max_bytes 10995116277760
ceph osd pool set-quota app-data max_objects 5000000
ceph osd pool get-quota app-data
```

```text
Lab output (19.2.3)
quotas for pool 'app-data':
  max objects: 5 objects  (current num objects: 0 objects)
  max bytes  : 10 MiB  (current num bytes: 0 bytes)
```

A pool quota is a safety stop, not a tenant limit:

- It is applied late. In the lab, a pool with a limit of 5 accepted 8 fast writes before the quota took effect.
- When it is reached, writers **block**. A `rados put` waited until its timeout and returned no error. Applications hang.
- Health shows `POOL_FULL: ... pool 'app-data' is full (running out of quota)`.

Raise the quota to release the writers. Value `0` removes it. For tenant limits use [CephFS quotas](../cephfs/subvolumes-quotas.md) or [RGW quotas](../rgw/users-buckets.md#quotas-and-rate-limits), which return errors.

## Inspect placement

```bash
ceph osd map app-data object-1
ceph pg ls-by-pool app-data
ceph df detail
rados -p app-data ls --all | head
```

```text
Lab output (19.2.3)
osdmap e31 pool 'app-data' (6) object 'o1' -> pg 6.cf0d001e (6.1e) -> up ([1,0,2], p1) acting ([1,0,2], p1)
```

`ceph osd map` calculates a location. It does not check that the object exists.

## Pool snapshots

`ceph osd pool mksnap P NAME` snapshots a whole pool. Do not use it on RBD, CephFS or RGW pools: RBD and CephFS use self-managed snapshots, and a pool can only use one kind.

## Delete a pool

> **STOP — CONFIRM**
> Pool deletion is immediate and cannot be undone. There is no trash. Confirm the pool name, the owner's written approval, that `ceph osd pool stats` shows no client I/O, and that a tested backup exists. For a service pool, use the removal SOP instead: [RBD](../../sop/removal/remove-rbd-pool.md), [CephFS](../../sop/removal/remove-cephfs.md), [RGW](../../sop/removal/remove-rgw-zone.md).

Deletion has two locks. Open the monitor lock only for the change.

```bash
POOL=app-small
ceph osd pool stats "$POOL"
ceph osd pool set "$POOL" nodelete false
ceph config set mon mon_allow_pool_delete true
ceph osd pool rm "$POOL" "$POOL" --yes-i-really-really-mean-it
ceph config set mon mon_allow_pool_delete false
```

```text
Lab output (19.2.3)
Error EPERM: pool deletion is disabled; you must first set the mon_allow_pool_delete config option to true before you can destroy a pool
```

If the error stays after `ceph config set`, a local `ceph.conf` on the monitor hosts sets the option. The file wins over the central configuration. `ceph config show mon.ceph-mon-01 mon_allow_pool_delete` shows the running value.

After deletion, remove CRUSH rules, EC profiles and CephX users that only this pool used. If the deletion was a mistake, go to [accidental pool deletion](../../runbooks/accidental-pool-deletion.md) at once.

## Official references

- [Pools](https://docs.ceph.com/en/umbrella/rados/operations/pools/)
- [Health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
