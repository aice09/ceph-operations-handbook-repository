---
title: "CRUSH map verification"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CRUSH map verification

> **CAUTION** — steps 1 to 4 are offline and safe. Injecting the map in step 5 can move most of the data in the cluster.

## 1. Purpose

Show, before a change goes live, that a CRUSH rule can place every replica, how even the result is, and how much
data will move.

## 2. Scope

Rules, weights, buckets and tunables. Everyday weight changes: [reweight an OSD](reweight-osd.md). Concepts:
[CRUSH](../../storage/rados/crush.md).

## 3. Applicable versions

19.2, 20.2, 21.2.

## 4. Deployment method

Any. `crushtool` and `osdmaptool` are in the Ceph container: use `cephadm shell`.

## 5. Prerequisites

A scratch directory and a saved copy of the current map. This is your rollback.

## 6. Required privileges

Read access for steps 1 to 4, `client.admin` for step 5.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Rule cannot find enough hosts | Medium | PGs undersized or inactive | `--show-bad-mappings` prints nothing |
| Map changed by someone else meanwhile | Medium | Their change is lost | Compare `crush_version` just before injecting |
| Massive movement | High | Hours of backfill | `--compare`, then `norebalance` |

## 8. Pre-operation health checks

```bash
ceph pg stat
ceph osd dump | grep crush_version
ceph osd crush show-tunables
```

## 9. Procedure

### Step 1 — Export and decompile

```bash
ceph osd getcrushmap -o crush.bin
cp crush.bin crush.backup.bin
crushtool -d crush.bin -o crush.txt
```

### Step 2 — Edit and compile

Prefer `ceph osd crush ...` commands for single changes; edit the text only for what they cannot do.

```bash
cp crush.txt crush.new.txt
vi crush.new.txt
crushtool -c crush.new.txt -o crush.new.bin
```

The compiler catches syntax, not meaning. A misspelt keyword gives:

`Lab output (19.2.3)`

```text
bad.txt:30 error: parse error at '# buckets'
```

### Step 3 — Test the rule

Use the rule ID and the pool's `size` (for erasure coding, `k+m`):

```bash
RULE=0
SIZE=3
crushtool -i crush.new.bin --test --rule $RULE --num-rep $SIZE --show-bad-mappings --min-x 0 --max-x 1023
crushtool -i crush.new.bin --test --rule $RULE --num-rep $SIZE --show-utilization --min-x 0 --max-x 1023
```

The first command must print **nothing**. Here a rule asks for three hosts in a cluster that has one:

`Lab output (19.2.3)`

```text
bad mapping rule 1 x 0 num_rep 3 result [0]
bad mapping rule 1 x 1 num_rep 3 result [0]
bad mapping rule 1 x 2 num_rep 3 result [1]
```

Such a pool would have one copy of its data. For bad mappings that appear only now and then in wide erasure-coded
rules, raise `set_choose_tries` in the rule.

### Step 4 — Estimate the movement

```bash
crushtool -i crush.bin --compare crush.new.bin --num-rep 3 --min-x 0 --max-x 1023
ceph osd getmap -o osdmap.bin
osdmaptool osdmap.bin --test-map-pgs --pool 6
```

`Lab output (19.2.3)`

```text
rule 0 had 257/1024 mismatched mappings (0.250977)
warning: maps are NOT equivalent
```

About a quarter of the PGs change. Always pass `--num-rep` to `--compare`: without it, 19.2.3 aborted in the lab with
`std::length_error`. `osdmaptool` runs the same test with real pools, `reweight` values and upmaps.

### Step 5 — Apply

```bash
ceph osd dump | grep crush_version
ceph osd set norebalance
ceph osd setcrushmap -i crush.new.bin
ceph pg stat
ceph osd unset norebalance
```

If `crush_version` differs from the pre-check, somebody changed the map: start again from step 1.

## 10. Expected output

`setcrushmap` prints the new `crush_version`. PGs peer for a few seconds, then show as misplaced, not degraded.

## 11. Validation

```bash
ceph osd crush tree
ceph osd crush rule dump
ceph pg dump_stuck unclean
```

## 12. Rollback

```bash
ceph osd setcrushmap -i crush.backup.bin
```

While `norebalance` is set, going back moves almost nothing. Later, the data has to travel back.

## 13. Escalation

Escalate when PGs are `undersized` or inactive after the change. Roll back first, then investigate.

## 14. Post-operation checks

Store the new text map in version control, and check that the balancer is active again.

## 15. Official references

- [crushtool -- CRUSH map manipulation tool](https://docs.ceph.com/en/umbrella/man/8/crushtool/)
- [Manually editing the CRUSH Map](https://docs.ceph.com/en/umbrella/rados/operations/crush-map-edits/)
- [CRUSH Maps](https://docs.ceph.com/en/umbrella/rados/operations/crush-map/)
- [osdmaptool -- ceph osd cluster map manipulation tool](https://docs.ceph.com/en/umbrella/man/8/osdmaptool/)
