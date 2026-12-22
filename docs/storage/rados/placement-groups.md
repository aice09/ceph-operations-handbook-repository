---
title: "Placement groups and the autoscaler"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Placement groups and the autoscaler

A PG is a group of objects that is placed, recovered and scrubbed as one unit. Too few PGs give uneven OSD use. Too many use OSD memory and make peering slow. Let the autoscaler choose, and give it correct hints.

## Defaults by release

| Option | 19.2.x | 20.2.x | 21.2.x |
|---|---|---|---|
| `mon_target_pg_per_osd` | 100 | 100 | **200** |
| `mon_max_pg_per_osd` | 250 | 250 | **500** |

After an upgrade to Umbrella, existing pools can split and move data because the target doubled. Before the upgrade, set the old values with `ceph config set global` if an OSD has less than 4 GiB of memory target or if more than two OSDs share one SSD. The Umbrella *Placement Groups* page still says the default is 100; the option source and the release notes say 200.

## Read the autoscaler

```bash
ceph osd pool autoscale-status
```

| Column | Meaning |
|---|---|
| `SIZE`, `TARGET SIZE` | Stored data, and your size hint |
| `RATE` | Raw bytes per stored byte: 3.0 for size 3, 1.5 for k=4 m=2 |
| `TARGET RATIO`, `EFFECTIVE RATIO` | Your ratio hint, and its value after normalisation against the other pools |
| `BIAS` | Multiplier, for example 4.0 for CephFS and RGW metadata pools |
| `NEW PG_NUM` | Shown only if a change is wanted |
| `BULK` | Pool starts with a full share of PGs |

### The output is empty

The autoscaler skips pools whose CRUSH roots overlap. This happens when one rule uses `default` and another uses `default~hdd`. The command then prints nothing, and there is no health warning. The mgr log shows it:

```text
Lab output (19.2.3)
[pg_autoscaler WARNING root] pool 23 contains an overlapping root -1... skipping scaling
```

Fix it by giving **every** pool, including `.mgr`, a rule with a device class. See [CRUSH](crush.md#rules-and-device-classes). Release 21.2.1 and later scale pools with overlapping roots.

## Give hints

```bash
ceph osd pool set rbd-prod bulk true
ceph osd pool set rgw-data target_size_ratio 0.6
ceph osd pool set rbd-prod target_size_bytes 100T
ceph osd pool set rbd-prod pg_num_min 256
```

Set only one of `target_size_ratio` and `target_size_bytes` on a pool. Ratios are relative to each other: a single pool with ratio 0.1 gets an effective ratio of 1.0. In the lab that asked for 128 PGs on three OSDs.

`bulk` alone is enough for most clusters.

## Modes

| Command | Effect |
|---|---|
| `ceph osd pool set P pg_autoscale_mode on` | Changes `pg_num` without asking |
| `ceph osd pool set P pg_autoscale_mode warn` | Health warning only |
| `ceph osd pool set P pg_autoscale_mode off` | Manual `pg_num` |
| `ceph osd pool set noautoscale` | Cluster-wide off, for maintenance |
| `ceph osd pool unset noautoscale` | Back to normal |
| `ceph osd pool set threshold 2.0` | Acts when the PG count is wrong by this factor; default 3.0 |

`ceph osd pool get threshold` exists in Tentacle and Umbrella. Squid 19.2.3 rejects it. Release 21 also has `pg_autoscale_during_upgrade`.

## Set pg_num by hand

1. Calculate: (OSDs in the rule × target PGs per OSD × share of data) ÷ size, then take the nearest power of two.
2. Check that no OSD goes above `mon_max_pg_per_osd`. Above the limit, Ceph refuses new PGs or leaves them `activating`.
3. Apply it when the cluster is `HEALTH_OK`.

```bash
ceph osd pool set rbd-prod pg_autoscale_mode off
ceph osd pool set rbd-prod pg_num 256
ceph osd pool get rbd-prod pg_num
```

`pgp_num` follows `pg_num`. Ceph splits or merges in small steps and moves data, limited by `target_max_misplaced_ratio` (default 5%). Client latency rises while this runs. A merge is slower than a split, so do not switch back and forth.

## Balance

```bash
ceph balancer status
ceph osd df tree
ceph osd utilization
```

The balancer runs by default in `upmap` mode. Aim for a standard deviation of a few PGs per OSD. If OSDs of equal weight differ by more than about 10% in use, look for a pool with too few PGs before you change weights.

## Check state

```bash
ceph pg stat
ceph pg dump_stuck inactive unclean stale
ceph pg ls-by-pool rbd-prod
```

For PGs that are not `active+clean`, go to the [inactive PG runbook](../../runbooks/inactive-pgs.md).

## Official references

- [Placement groups](https://docs.ceph.com/en/umbrella/rados/operations/placement-groups/)
- [Balancer](https://docs.ceph.com/en/umbrella/rados/operations/balancer/)
- [PG states](https://docs.ceph.com/en/umbrella/rados/operations/pg-states/)
