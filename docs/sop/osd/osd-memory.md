---
title: "OSD memory: osd_memory_target and autotune"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# OSD memory: osd_memory_target and autotune

> **CAUTION** — a target that is too high can push a host into swap or out-of-memory kills. A target that is too low
> shrinks BlueStore caches and raises read latency.

## 1. Purpose

Set and check how much memory each OSD may use, and understand what the cephadm autotuner does with it.

## 2. Scope

The per-OSD memory target and its autotuning on cephadm-managed hosts. Host-level sizing is in
[planning and hardware](../installation/planning-and-hardware.md) and [capacity planning](../../monitoring/capacity-planning.md).

## 3. Applicable versions

Squid 19.2.x, Tentacle 20.2.x and Umbrella 21.2.x. In the 21.2.2 source, `osd_memory_target` defaults to 4 GiB and
`osd_memory_target_autotune` defaults to `false` in the core option table. cephadm turns autotuning on by default for
its managed OSDs, and `mgr/cephadm/autotune_memory_target_ratio` defaults to `0.7`.

> **UNVERIFIED** — whether the cephadm defaults above are the same on Squid 19.2.x and Tentacle 20.2.x. Check the
> `cephadm` manager module at each release tag.

## 4. Deployment method

cephadm sets the target automatically. Package-based clusters set `osd_memory_target` in the central config by hand.

## 5. Prerequisites

- Host RAM and the number of OSDs per host are known.
- Nothing else on the host uses a large share of the RAM. Autotuning assumes dedicated OSD hosts.
- Monitoring for memory on the host (see [metrics guide](../../monitoring/metrics-guide.md)).

## 6. Required privileges

`client.admin` for `ceph config` changes. Read access to `ceph orch ps` output.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Autotune on a converged host (compute and Ceph on the same node) | Medium | Host memory exhaustion | Set `osd_memory_target_autotune` to `false` for those OSDs and set an explicit target |
| Target set below `osd_memory_base` plus `osd_memory_cache_min` | Low | Caches cannot be sized | Keep the target at or above the minimum |
| Too many OSDs on one host after a change | Medium | OOM kills of OSDs | Check the per-OSD limit after every hardware change |
| Change applied while OSDs are busy | Low | Brief OSD restarts | Change in a quiet window, one host at a time |

## 8. Pre-operation health checks

```bash
ceph config get osd osd_memory_target
ceph config get osd osd_memory_target_autotune
ceph orch ps --daemon-type osd
free -g                                # on the OSD host
ceph -s
```

## 9. Procedure

### Step 1 — Read the current target and the usage

`ceph orch ps` shows the memory used and the limit per daemon, in the `MEM USED` and `MEM LIMIT` columns.

Illustrative output:

```text
NAME    HOST       PORTS  STATUS         REFRESHED  AGE  MEM USED  MEM LIMIT  VERSION  IMAGE ID      CONTAINER ID
osd.1   ceph-osd-01       running (3h)   10s ago    3h   2870M     6.4G       19.2.x   EXAMPLE_ID    EXAMPLE_CID
osd.2   ceph-osd-01       running (81m)  10s ago    81m  2701M     6.4G       19.2.x   EXAMPLE_ID    EXAMPLE_CID
```

Version and image values are placeholders in this example.

### Step 2 — Understand what autotune does

With autotuning on, cephadm takes `mgr/cephadm/autotune_memory_target_ratio` (default `0.7`) of the host's memory, subtracts
the memory of daemons that are not autotuned, and divides the rest by the number of OSDs. The result is written to the
central config per host, with a mask. Illustrative output of `ceph config dump` for two hosts:

```text
WHO   MASK      LEVEL  OPTION             VALUE
osd   host:foo  basic  osd_memory_target  126092301926
osd   host:bar  basic  osd_memory_target  6442450944
```

If `osd_memory_target_cgroup_limit_ratio` is set, the default target follows the cgroup memory limit instead. That option
is in the option table of the 21.2.2 source.

### Step 3 — Pin a target for one OSD

Exclude one OSD from autotuning and set its target:

```bash
OSD_ID=123
ceph config set osd.$OSD_ID osd_memory_target_autotune false
ceph config set osd.$OSD_ID osd_memory_target 16G
```

Apply the same to every OSD on a converged host, or set the autotune ratio lower so that the compute workload keeps its
share:

```bash
ceph config set mgr mgr/cephadm/autotune_memory_target_ratio 0.6
```

### Step 4 — Check the result

```bash
ceph config get osd.$OSD_ID osd_memory_target
ceph orch ps --daemon-type osd | grep "osd.$OSD_ID "
```

The `MEM LIMIT` column changes after the OSD restarts with the new target. A change to the autotuned value can take a
reconcile cycle to appear; a change you set by hand applies when the OSD reads the option (see the option's runtime
flag in `ceph config help osd_memory_target`).

## 10. Expected output

After Step 3, `ceph config get osd.123 osd_memory_target` returns `17179869184` (16 GiB, in bytes), and the OSD's
`MEM LIMIT` matches.

## 11. Validation

```bash
ceph config dump | grep osd_memory             # the targets you set
ceph orch ps --daemon-type osd                  # MEM USED under MEM LIMIT for every OSD
free -g                                         # host has headroom, no swap in use
ceph health detail                              # no new OSD or host warnings
```

Watch host memory for at least one scrub cycle after a change.

## 12. Rollback

- Return one OSD to autotuning: `ceph config rm osd.$OSD_ID osd_memory_target` and
  `ceph config rm osd.$OSD_ID osd_memory_target_autotune`.
- Restore the ratio: `ceph config rm mgr mgr/cephadm/autotune_memory_target_ratio`.

## 13. Escalation

OSDs killed by the kernel out-of-memory killer, `MEM USED` at or above `MEM LIMIT` on most OSDs, or swap activity on the
host. Stop the change, restore the previous values, and escalate to the storage owner.

## 14. Post-operation checks

- Record the final `osd_memory_target` values and the host RAM in the inventory.
- Review after any RAM upgrade, OSD addition or removal, because autotune divides memory by the OSD count.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/bluestore-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/osd-config-ref/>
