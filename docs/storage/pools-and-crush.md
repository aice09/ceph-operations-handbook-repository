---
title: "Pools, CRUSH rules and device classes"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Pools, CRUSH rules and device classes

> **CAUTION** — changing a pool's CRUSH rule or a device class moves data. Recovery traffic can slow client I/O for hours.
> Creating pools is safe; deleting them is covered in [remove a pool](../sop/removal/remove-pool.md).

## What this page covers

A pool is the namespace where RADOS objects live. Each pool has a replica or erasure-code policy, a set of placement
groups (PGs), a CRUSH rule that decides which OSDs hold those PGs, and a set of properties such as `size`, `min_size`
and quotas. This page covers the day-to-day commands: creating pools, choosing device classes for them, and reading
rules. Erasure-coded pools are in [erasure coding](erasure-coding.md). PG count and the autoscaler are in
[PG autoscaler and balancer](pg-autoscaler-and-balancer.md).

## Applicable versions

Every command here exists in Squid 19.2.x, Tentacle 20.2.x and Umbrella 21.2.x. The device-class rule syntax is the
same in all three. Pool-level `allow_ec_optimizations` is new in Tentacle; see [erasure coding](erasure-coding.md).

## Device classes

OSDs get a class at startup from the device type: `hdd`, `ssd` or `nvme`. A class can be changed only after it is
removed, so the class is not overwritten on an OSD restart or by a script
([upstream](https://docs.ceph.com/en/umbrella/rados/operations/crush-map/#device-classes)).

```bash
ceph osd tree
ceph osd crush class ls
ceph osd crush tree --show-shadow
```

Illustrative output:

```text
ID  CLASS  WEIGHT   TYPE NAME
-1         6.98288  root default
-3         2.32763      host ceph-osd-01
 0    hdd  0.90919          osd.0
 6    ssd  0.90919          osd.6
```

To set a class on an OSD that has the wrong one, remove the old class first:

```bash
OSD_ID=12
NEW_CLASS=ssd
ceph osd crush rm-device-class osd.$OSD_ID
ceph osd crush set-device-class $NEW_CLASS osd.$OSD_ID
```

Moving the OSD to another class moves its PGs. Check `ceph -s` for the expected amount of misplaced data before and
after.

## CRUSH rules

A replicated rule is created with a root, a failure domain and optionally a device class:

```bash
ceph osd crush rule create-replicated ssd-host-rule default host ssd
ceph osd crush rule ls
ceph osd crush rule dump ssd-host-rule
```

The pool then uses the rule. Changing a live pool's rule remaps every PG in it:

```bash
POOL=rbd-fast
ceph osd pool get $POOL crush_rule
ceph osd pool set $POOL crush_rule ssd-host-rule
```

Run this in a change window, with `ceph -s` showing `HEALTH_OK` and enough free space on the target class. Keep the
old rule name written in the change request so you can set it back.

## Creating pools

Replicated pool, with an explicit PG count and a CRUSH rule:

```bash
POOL=rbd-fast
ceph osd pool create $POOL 128 128 replicated ssd-host-rule
ceph osd pool set $POOL size 3
ceph osd pool set $POOL min_size 2
ceph osd pool application enable $POOL rbd
```

The `pg_num` argument may be omitted when the autoscaler manages the pool; see
[PG autoscaler and balancer](pg-autoscaler-and-balancer.md). Every pool needs an application tag (`rbd`, `cephfs`,
`rgw`) before clients use it. Without a tag, the cluster raises a health warning.

> **Note** — `size 3 / min_size 2` is the usual replicated default for production. With `min_size 2`, a PG stops
> serving I/O when two copies are down, which protects data at the cost of availability. Do not set `min_size 1`
> except in a planned recovery.

Quotas limit a pool by object count or bytes. Set `0` to remove a quota:

```bash
ceph osd pool set-quota $POOL max_bytes 1099511627776
ceph osd pool get-quota $POOL
```

## Pool properties to review

```bash
ceph osd pool ls detail
ceph osd pool get $POOL size
```

Illustrative output:

```text
pool 4 'rbd-fast' replicated size 3 min_size 2 crush_rule 2 object_hash rjenkins pg_num 128 pgp_num 128
autoscale_mode on last_change 812 flags hashpspool,selfmanaged_snaps stripe_width 0 application rbd
```

## Decision tree

```mermaid
flowchart TD
    A[Need a pool] --> B{Data type}
    B -->|Block or file metadata| C[Replicated pool on SSD class]
    B -->|Bulk capacity| D{Erasure coding acceptable}
    D -->|Yes| E[See erasure coding page]
    D -->|No| F[Replicated pool on HDD class]
    C --> G[Set crush_rule and application]
    F --> G
    E --> G
```

## Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/pools/>
- <https://docs.ceph.com/en/umbrella/rados/operations/crush-map/>
- <https://docs.ceph.com/en/umbrella/rados/operations/placement-groups/>
