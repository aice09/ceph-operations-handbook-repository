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

Lab output (19.2.3):

```text
ID  CLASS  WEIGHT   TYPE NAME
-2    hdd  0.02939  root default~hdd
-4    hdd  0.02939      host vm~hdd
 0    hdd  0.00980          osd.0
 1    hdd  0.00980          osd.1
 2    hdd  0.00980          osd.2
-1         0.02939  root default
-3         0.02939      host vm
```

To set a class on an OSD that has the wrong one, remove the old class first:

```bash
OSD_ID=12
NEW_CLASS=ssd
ceph osd crush rm-device-class osd.$OSD_ID
ceph osd crush set-device-class $NEW_CLASS osd.$OSD_ID
```

Without the `rm-device-class` step, the monitor refuses the new class. Captured against `osd.0`, which was still bound to `hdd`:

Lab output (19.2.3):

```text
Error EBUSY: osd.0 has already bound to class 'hdd', can not reset class to 'nvme'; use 'ceph osd crush rm-device-class <id>' to remove old class first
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

A rule that a pool still uses cannot be removed. Captured with `ceph osd crush rule rm replicated_rule`:

Lab output (19.2.3):

```text
Error EBUSY: crush rule replicated_rule (0) is in use
```

The pool then uses the rule. Changing a live pool's rule remaps every PG in it:

```bash
POOL=rbd-fast
ceph osd pool get $POOL crush_rule
ceph osd pool set $POOL crush_rule ssd-host-rule
```

Run this in a change window, with `ceph -s` showing `HEALTH_OK` and enough free space on the target class. Keep the
old rule name written in the change request so you can set it back.

## Test a rule before you use it

Test a rule offline against a copy of the CRUSH map before a pool uses it. Nothing moves:

```bash
RULE_ID=2
ceph osd getcrushmap -o crushmap.bin
crushtool -i crushmap.bin --test --rule "$RULE_ID" --num-rep 3 --show-bad-mappings
crushtool -i crushmap.bin --test --rule "$RULE_ID" --num-rep 3 --show-utilization
```

No output from `--show-bad-mappings` means that every input finds enough OSDs. A rule that cannot place all three replicas prints one line per failing input. Captured output for rule 2:

Lab output (19.2.3):

```text
bad mapping rule 2 x 0 num_rep 3 result []
bad mapping rule 2 x 1 num_rep 3 result []
```

Run `--show-bad-mappings` before you assign a new rule to a pool.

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

The monitor refuses a pool size of 1 by default. Captured output:

Lab output (19.2.3):

```text
Error EPERM: configuring pool size as 1 is disabled by default.
```

Quotas limit a pool by object count or bytes. Set `0` to remove a quota:

```bash
ceph osd pool set-quota $POOL max_bytes 1099511627776
ceph osd pool get-quota $POOL
```

Captured output for a pool whose quota was 5 objects and 10 MiB. These values are not the example values above:

Lab output (19.2.3):

```text
quotas for pool 'app-data':
  max objects: 5 objects  (current num objects: 0 objects)
  max bytes  : 10 MiB  (current num bytes: 0 bytes)
```

## Pool properties to review

```bash
ceph osd pool ls detail
ceph osd pool get $POOL size
```

Lab output (19.2.3):

```text
pool 6 'app-data' replicated size 3 min_size 2 crush_rule 0 object_hash rjenkins pg_num 1 pgp_num 1 autoscale_mode on last_change 31 flags hashpspool,bulk stripe_width 0 application myapp read_balance_score 3.00
```

## Add racks and move hosts

Empty buckets move no data. Moving a host that has OSDs into a rack changes placement, and that moves data. Hold the
movement with `norebalance` until all the hosts are in place, so the data moves once:

```bash
ceph osd set norebalance
ceph osd crush add-bucket rack-1 rack
ceph osd crush move rack-1 root=default
ceph osd crush move ceph-osd-01 rack=rack-1
ceph osd tree
ceph osd unset norebalance
```

`osd_crush_update_on_start` (default `true`) places an OSD under its host again when the OSD starts. With cephadm, a host
spec can set the initial CRUSH location with a `location` attribute. Later changes to `location` in the spec are ignored
([cephadm host management](../sop/installation/add-hosts-and-services.md)).

> **CAUTION** — `norebalance` holds data movement only. Unset it when the change is finished, or the cluster stays
> degraded in its old placement.

## Weights

| Weight | Command | Use |
|---|---|---|
| CRUSH weight | `ceph osd crush reweight osd.12 7.27` | Capacity in TiB. A weight of `0` drains the OSD |
| Override weight (0.0 to 1.0) | `ceph osd reweight 12 0.9` | A factor on top of the CRUSH weight; avoid it unless you have a reason |

Changing either weight moves data. Check `ceph -s` for the amount of misplaced data before and after.

## Tunables

```bash
ceph osd crush show-tunables
```

The output names the tunables profile. Changing the profile on an old cluster moves a large part of the data, and very
old kernel clients can lose access. Plan a profile change as a separate change with its own window.

## Roll back a CRUSH map

Keep a copy of the map before any change:

```bash
ceph osd getcrushmap -o crushmap.before.bin
```

Restore it with `setcrushmap`. The restore moves data back:

```bash
ceph osd setcrushmap -i crushmap.before.bin
```

Restore only when nobody changed the CRUSH map in the meantime. OSDs added or removed also change it.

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
