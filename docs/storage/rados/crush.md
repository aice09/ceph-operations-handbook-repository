---
title: "CRUSH: topology, rules and device classes"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CRUSH: topology, rules and device classes

CRUSH calculates where each PG lives. The hierarchy (root, rack, host, OSD) must match the real failure domains. **Most CRUSH changes move data at once.** Test them offline first. For the full change procedure, see [CRUSH verification](../../sop/osd/crush-verification.md).

## Inspect

```bash
ceph osd crush tree --show-shadow
ceph osd crush class ls
ceph osd crush rule ls
ceph osd crush rule dump replicated_rule
```

```text
Lab output (19.2.3)
ID  CLASS  WEIGHT   TYPE NAME
-2    hdd  0.02939  root default~hdd
-4    hdd  0.02939      host vm~hdd
 0    hdd  0.00980          osd.0
 1    hdd  0.00980          osd.1
 2    hdd  0.00980          osd.2
-1         0.02939  root default
-3         0.02939      host vm
```

`default~hdd` is a shadow tree. Ceph maintains one for each device class. Do not edit it.

## Add racks

New empty buckets move nothing. Moving a host with OSDs into a rack changes placement and moves data.

```bash
ceph osd set norebalance
ceph osd crush add-bucket rack-1 rack
ceph osd crush move rack-1 root=default
ceph osd crush move ceph-osd-01 rack=rack-1
ceph osd tree
ceph osd unset norebalance
```

`norebalance` holds the movement until all hosts are in place, so data moves once. `osd_crush_update_on_start` (default true) puts an OSD back under its own host at start. cephadm can set the location from the host spec (`location:`).

## Rules and device classes

```bash
ceph osd crush rule create-replicated ssd-rack default rack ssd
ceph osd pool set rbd-prod crush_rule ssd-rack
```

Arguments: rule name, root, failure domain, device class. The first command moves nothing. The second moves the whole pool if the placement differs.

An OSD detects its class at first start. To change it, remove the old class first:

```bash
ceph osd crush rm-device-class osd.12
ceph osd crush set-device-class nvme osd.12
```

```text
Lab output (19.2.3)
Error EBUSY: osd.0 has already bound to class 'hdd', can not reset class to 'nvme'; use 'ceph osd crush rm-device-class <id>' to remove old class first
```

Give every pool a rule with a class. If some rules use `default` and others `default~ssd`, the [autoscaler stops](placement-groups.md#the-output-is-empty) on releases before 21.2.1.

A rule that is in use cannot be removed:

```text
Lab output (19.2.3)
Error EBUSY: crush rule replicated_rule (0) is in use
```

## Test a rule before you use it

```bash
RULE_ID=2
ceph osd getcrushmap -o crushmap.bin
crushtool -i crushmap.bin --test --rule "$RULE_ID" --num-rep 3 --show-bad-mappings
crushtool -i crushmap.bin --test --rule "$RULE_ID" --num-rep 3 --show-utilization
```

No output from `--show-bad-mappings` means that every PG finds enough OSDs. A rack rule in a cluster without racks fails the test:

```text
Lab output (19.2.3)
bad mapping rule 2 x 0 num_rep 3 result []
bad mapping rule 2 x 1 num_rep 3 result []
```

A pool with such a rule has inactive PGs: its clients hang.

> **Note** — `crushtool --compare` in 19.2.3 aborted with `std::length_error` when a rule gave no mappings. Run `--show-bad-mappings` first.

## Failure domain and minimum hosts

| Pool | Domains needed | Domains to self-heal after one loss |
|---|---|---|
| Replicated size 3 | 3 | 4 |
| EC k=4 m=2 | 6 | 7 |
| EC k=8 m=3 | 11 | 12 |

With exactly the minimum, a failed host leaves PGs degraded until it returns.

Squid added MSR rules, which put more than one EC chunk in each failure domain (`crush-osds-per-failure-domain` in an EC profile). They need clients and daemons of Squid or later.

## Weights

| Weight | Command | Use |
|---|---|---|
| CRUSH weight | `ceph osd crush reweight osd.12 7.27` | Capacity in TiB. `0` drains the OSD |
| Override weight (0 to 1) | `ceph osd reweight 12 0.9` | Avoid it. It works against the balancer |

## Tunables

`ceph osd crush show-tunables` should report the `jewel` profile. Changing the profile on an old cluster moves a large part of the data and can lock out very old kernel clients. Plan it as a separate change.

## Roll back

Keep the map from before the change. This restores it and moves data back:

```bash
ceph osd setcrushmap -i crushmap.bin
```

Only do this if nobody changed the CRUSH map in the meantime (OSDs added or removed also change it).

## Official references

- [CRUSH maps](https://docs.ceph.com/en/umbrella/rados/operations/crush-map/)
- [Manually editing the CRUSH map](https://docs.ceph.com/en/umbrella/rados/operations/crush-map-edits/)
