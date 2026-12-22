---
title: "CRUSH cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CRUSH cheatsheet

Almost every change here moves data. Before a change, set `norebalance`, make all changes, check the result, then clear the flag, so that the data moves once.

## Look

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph osd crush tree --show-shadow` | Hierarchy with device classes | SAFE | mon r | all | |
| `ceph osd crush rule ls`, `rule dump NAME` | Rules | SAFE | mon r | all | |
| `ceph osd crush class ls` | Device classes | SAFE | mon r | all | |
| `ceph osd crush show-tunables` | Tunables profile | SAFE | mon r | all | |
| `ceph osd pool get POOL crush_rule` | Rule of a pool | SAFE | mon r | all | |

```bash
ceph osd crush tree --show-shadow
ceph osd crush rule ls
```

Lab output (19.2.3)

```text
ID  CLASS  WEIGHT   TYPE NAME
-2    hdd  0.02939  root default~hdd
-4    hdd  0.02939      host vm~hdd
 0    hdd  0.00980          osd.0
 1    hdd  0.00980          osd.1
 2    hdd  0.00980          osd.2
-1         0.02939  root default
-3         0.02939      host vm
 0    hdd  0.00980          osd.0
 1    hdd  0.00980          osd.1
 2    hdd  0.00980          osd.2
```

## Hierarchy

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph osd crush add-bucket rack1 rack` | New empty bucket | CAUTION | mon rw | all | No data moves yet |
| `ceph osd crush move rack1 root=default` | Moves a bucket with everything below it | CAUTION | mon rw | all | Moves data if it contains OSDs |
| `ceph osd crush swap-bucket A B` | Exchanges two buckets, for a host replacement | CAUTION | mon rw | all | |
| `ceph osd crush rm NAME` | Removes an empty bucket | CAUTION | mon rw | all | |
| `ceph osd crush reweight osd.N W` | Permanent weight, normally the size in TiB | CAUTION | mon rw | all | Moves data. 0 empties the OSD |

```bash
ceph osd set norebalance
ceph osd crush add-bucket rack1 rack
ceph osd crush move rack1 root=default
ceph osd crush move ceph-osd-01 rack=rack1
ceph osd crush tree
ceph osd unset norebalance
```

By default an OSD puts itself under its host when it starts (`osd_crush_update_on_start`). With cephadm, set the location in the host specification.

## Device classes and rules

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph osd crush rm-device-class osd.N` | Removes the class. Needed before a new one | CAUTION | mon rw | all | Pools with a class rule lose this OSD until you set the new class |
| `ceph osd crush set-device-class nvme osd.N` | Sets the class | CAUTION | mon rw | all | Moves data |
| `ceph osd crush rule create-replicated NAME ROOT DOMAIN CLASS` | Rule for replicated pools | CAUTION | mon rw | all | No effect until a pool uses it |
| `ceph osd crush rule create-erasure NAME PROFILE` | Rule for erasure coding | CAUTION | mon rw | all | |
| `ceph osd pool set POOL crush_rule NAME` | Changes the rule of a pool | CAUTION | mon rw | all | Can move **all** data of the pool |

```bash
ceph osd crush rule create-replicated replicated-ssd default host ssd
ceph osd pool set vms crush_rule replicated-ssd
```

## Test offline before you change

```bash
ceph osd getcrushmap -o crush.bin
crushtool -d crush.bin -o crush.txt
cp crush.bin crush.backup
crushtool -c crush.txt -o crush.new
crushtool -i crush.new --test --show-utilization --rule 0 --num-rep 3 --min-x 0 --max-x 1023
crushtool -i crush.new --test --show-bad-mappings --rule 0 --num-rep 3 --min-x 0 --max-x 1023
crushtool -i crush.bin --compare crush.new --rule 0 --num-rep 3 --min-x 0 --max-x 1023
```

Give `--num-rep` to `--compare`: without it, `crushtool` 19.2.3 crashed in the lab. For an unchanged map it prints `maps appear equivalent`. The mismatch ratio is an estimate of the data that would move.

Lab output (19.2.3), `--show-utilization`

```text
rule 0 (replicated_rule), x = 0..1023, numrep = 3..3
rule 0 (replicated_rule) num_rep 3 result size == 3:	1024/1024
  device 0:		 stored : 1024	 expected : 1024
  device 1:		 stored : 1024	 expected : 1024
  device 2:		 stored : 1024	 expected : 1024
```

Any line from `--show-bad-mappings` means that CRUSH cannot find enough OSDs, and PGs would stay undersized. Asking for four copies on three OSDs shows it:

Lab output (19.2.3)

```text
bad mapping rule 0 x 0 num_rep 4 result [0,2,1]
bad mapping rule 0 x 1 num_rep 4 result [0,2,1]
```

> **STOP — CONFIRM**
> `ceph osd setcrushmap` replaces the whole map. A wrong file can make all PGs inactive. Keep `crush.backup`, and prefer the single commands above.

```bash
ceph osd setcrushmap -i crush.new
```

Undo: `ceph osd setcrushmap -i crush.backup`.

## Weights and balance

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph balancer status` | State of the balancer | SAFE | mgr r | all | |
| `ceph osd set-require-min-compat-client reef` | Allows newer features such as `upmap-read` | CAUTION | mon rw | all | Older clients cannot connect any more. Check `ceph features` |
| `ceph osd crush tunables optimal` | Changes the tunables | CRITICAL | mon rw | all | Can move most of the data |
| `ceph osd rm-pg-upmap-items PGID` | Removes one exception of the balancer | CAUTION | mon rw | all | |

## Related pages

- [CRUSH](../storage/rados/crush.md), [CRUSH verification](../sop/osd/crush-verification.md), [Reweight an OSD](../sop/osd/reweight-osd.md)
- <https://docs.ceph.com/en/umbrella/rados/operations/crush-map/>
- <https://docs.ceph.com/en/umbrella/man/8/crushtool/>
