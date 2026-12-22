---
title: "CRUSH map verification"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# CRUSH map verification

> **CAUTION** — steps 1 to 4 are offline and change nothing in the cluster. Injecting the map in step 5 can move most of
> the data in the cluster.

## 1. Purpose

Show, before a change goes live, that a CRUSH rule can place every replica, how even the result is, and how much data
would move.

## 2. Scope

Rules, weights, buckets and tunables in the CRUSH map as a whole. Routine weight changes on one OSD are in
[OSD flags and weights](osd-flags-and-weights.md). Concepts and pool-to-rule mapping are in
[pools and CRUSH](../../storage/pools-and-crush.md).

## 3. Applicable versions

Squid 19.2, Tentacle 20.2 and Umbrella 21.2. The commands were checked against the 21.2.2 documentation. The `crushtool`
source is not in the scratch source tree, so its behaviour is taken from the manual page where possible.

## 4. Deployment method

Any. `crushtool` and `osdmaptool` run inside the Ceph container on cephadm clusters: use `cephadm shell`. On a package-based
cluster they run on any host with the Ceph packages installed.

## 5. Prerequisites

A scratch directory and a saved copy of the current map. The saved copy is your rollback.

## 6. Required privileges

Read access for steps 1 to 4. `client.admin` or an equivalent key with the monitor `rw` capability for step 5.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The rule cannot find enough failure domains | Medium | PGs undersized or inactive | `--show-bad-mappings` must print nothing |
| The map is changed by someone else in the meantime | Medium | Their change is lost | Compare `crush_version` just before injecting |
| Most of the data moves | High | Hours of backfill | Estimate in step 4, then set `norebalance` |

## 8. Pre-operation health checks

```bash
ceph pg stat
ceph osd dump | grep crush_version
ceph osd crush show-tunables
```

> **UNVERIFIED** — whether `ceph osd dump` prints the `crush_version` field on 21.2.2. The field name is listed in the
> OSD map version notes. Check it on a test cluster; if the line is missing, use the version printed by `setcrushmap`
> instead.

## 9. Procedure

### Step 1 — Export and decompile

```bash
ceph osd getcrushmap -o crush.bin
cp crush.bin crush.backup.bin
crushtool -d crush.bin -o crush.txt
```

### Step 2 — Edit and compile

Prefer the `ceph osd crush` commands for single changes. Edit the text map only for what those commands cannot do.

```bash
cp crush.txt crush.new.txt
vi crush.new.txt
crushtool -c crush.new.txt -o crush.new.bin
```

The compiler checks syntax, not meaning. A misspelt keyword stops the compile:

`Lab output (19.2.3)`: the compiler's answer to a misspelt keyword:

```text
bad.txt:30 error: parse error at '# buckets'
```

### Step 3 — Test the rule

Use the rule ID and the pool's `size`. For erasure-coded pools use `k+m`:

```bash
RULE=0
SIZE=3
crushtool -i crush.new.bin --test --rule $RULE --num-rep $SIZE --show-bad-mappings --min-x 0 --max-x 1023
crushtool -i crush.new.bin --test --rule $RULE --num-rep $SIZE --show-utilization --min-x 0 --max-x 1023
```

The first command must print **nothing**. Any line it prints is a placement that the rule cannot make. In the lab, the rule
asked for three hosts in a cluster that had one. The lab output below used rule 1, not rule 0; set `RULE` to the rule you
are testing:

`Lab output (19.2.3)`: `--show-bad-mappings` for a rule that asks for three hosts in a one-host cluster:

```text
bad mapping rule 1 x 0 num_rep 3 result [0]
bad mapping rule 1 x 1 num_rep 3 result [0]
bad mapping rule 1 x 2 num_rep 3 result [1]
```

Such a pool would keep only one copy of its data. If bad mappings appear only now and then in a wide erasure-coded rule,
raise the choose tries in that rule. The `choose-total-tries` setting is described in the crushtool manual page, which
also documents `--show-choose-tries` for finding the value needed.

### Step 4 — Estimate the movement

Compare the new map with the current one, then test the real pools with `osdmaptool`:

```bash
crushtool -i crush.bin --compare crush.new.bin --num-rep 3 --min-x 0 --max-x 1023
ceph osd getmap -o osdmap.bin
osdmaptool osdmap.bin --test-map-pgs --pool 6
```

> **UNVERIFIED** — the `--compare` option of `crushtool`. It is not in the 21.2.2 crushtool manual page, and the tool's source
> is not in the scratch tree. The lab run used it and got the output below. Check the option with `crushtool --help` first.

`Lab output (19.2.3)`: `--compare` and the `osdmaptool` test of pool 6:

```text
rule 0 had 257/1024 mismatched mappings (0.250977)
warning: maps are NOT equivalent
```

In that lab run about a quarter of the PGs would have moved. In the lab, `--compare` without `--num-rep` stopped with a
`std::length_error`, so pass `--num-rep` as shown. `osdmaptool --test-map-pgs --pool` uses the real pools, `reweight`
values and upmap entries, so its result is the more accurate estimate.

### Step 5 — Apply

Check the version, stop data movement, inject the map, and check the result. Keep `norebalance` set until the estimate from
step 4 has been reviewed with the owners:

```bash
ceph osd dump | grep crush_version
ceph osd set norebalance
ceph osd setcrushmap -i crush.new.bin
ceph pg stat
ceph osd unset norebalance
```

If the version differs from the pre-check, somebody changed the map. Start again from step 1.

## 10. Expected output

`setcrushmap` takes the new map in one step. The PGs peer for a few seconds, then show as misplaced, not degraded.

## 11. Validation

```bash
ceph osd crush tree
ceph osd crush rule dump
ceph pg dump_stuck unclean
```

## 12. Rollback

Inject the saved map:

```bash
ceph osd setcrushmap -i crush.backup.bin
```

Going back is as large a data movement as going forward, if the backfill has already started.

## 13. Escalation

Escalate when PGs are `undersized` or inactive after the change. Roll back first, then investigate.

## 14. Post-operation checks

Store the new text map in version control. Check that the balancer is active again, if it was on before:
`ceph balancer status`.

## 15. Official references

- [crushtool manual page](https://docs.ceph.com/en/umbrella/man/8/crushtool/)
- [Manually editing the CRUSH map](https://docs.ceph.com/en/umbrella/rados/operations/crush-map-edits/)
- [CRUSH maps](https://docs.ceph.com/en/umbrella/rados/operations/crush-map/)
- [osdmaptool manual page](https://docs.ceph.com/en/umbrella/man/8/osdmaptool/)
