---
title: "Cheatsheet: OSD flags, weights and PG operations"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Cheatsheet: OSD flags, weights and PG operations

> **CAUTION** — these commands change data placement, recovery or scrubbing. Each one is recoverable, but most cause
> client-visible load or movement. The destructive OSD commands (`osd lost`, `osd purge`, `osd destroy`, `osd rm`,
> `force-create-pg`, `mark_unfound_lost`) are in [danger commands](danger-commands.md), not here.

Before any change that can stop an OSD, run the checks in [cluster status](cluster-status.md) and read the
[OSD flags and weights SOP](../sop/osd/osd-flags-and-weights.md). `ceph osd ok-to-stop` answers one question only.

## Cluster flags

Set with `ceph osd set <key>`, clear with `ceph osd unset <key>`. Both take the keys listed below from the command
table (`osd set` also takes an optional `yes_i_really_mean_it` argument).

| Key | Effect | Class |
|---|---|---|
| `noout` | OSDs that go down are not marked out, so no data moves. Use it for planned restarts. | CAUTION |
| `norebalance` | No data rebalancing while PGs are active. | CAUTION |
| `norecover` | No recovery I/O. | CAUTION |
| `nobackfill` | No backfill I/O. | CAUTION |
| `noscrub` / `nodeep-scrub` | No scrubs. Scrub debt grows; do not leave these set. | CAUTION |
| `noup` / `nodown` / `noin` | Block OSDs from being marked up, down or in. | CAUTION |
| `pause` | Stops all client I/O and recovery. Clients block. | CAUTION |
| `full` | Marks the cluster full; writes block. | CAUTION |
| `notieragent`, `nosnaptrim` | Stop cache-tier agent work and snapshot trimming. | CAUTION |
| `pglog_hardlimit` | Caps PG log growth. Check the release notes before setting it. | CAUTION |
| `noautoscale` | Stops the PG autoscaler from changing pg_num. | CAUTION |

Group form for a list of OSDs or CRUSH nodes: `ceph osd set-group <flags> <who>...` and
`ceph osd unset-group <flags> <who>...`. Flags are limited to `noup, nodown, noin, noout`.

```bash
HOST=ceph-osd-01
ceph osd set-group noout "$HOST"
ceph osd dump | grep flags
ceph osd unset-group noout "$HOST"
```

Lab output (19.2.3), captured with the commands above; the line that each command printed was not kept

```text
noout is set
noout is unset
```

## OSD state and weight

| Command | What it does | Class |
|---|---|---|
| `ceph osd out <id> [<id>...]` | Marks OSDs out. Data moves away from them. | CAUTION |
| `ceph osd in <id> [<id>...]` | Marks OSDs in. Data moves back. | CAUTION |
| `ceph osd down <id> [<id>...]` | Marks OSDs down in the map. The daemon re-announces itself unless it is stopped. | CAUTION |
| `ceph osd reweight <id> <0.0-1.0>` | Temporary override weight (0 to 1). | CAUTION |
| `ceph osd reweightn '{"<id>": <weight>}'` | Several overrides at once. | CAUTION |
| `ceph osd primary-affinity <id> <0.0-1.0>` | Lowers the chance an OSD is chosen as primary. | CAUTION |
| `ceph osd crush reweight <name> <weight>` | Changes the CRUSH weight of one item. Moves data. | CAUTION |
| `ceph osd crush set-device-class <class> <id>...` | Sets the device class (for example `ssd`, `hdd`). Moves data if rules use it. | CAUTION |
| `ceph osd crush rm-device-class <id>...` | Clears the device class. | CAUTION |
| `ceph osd reweight-by-utilization` | Automatic override reweight for overfull OSDs. Use `test-reweight-by-utilization` first. | CAUTION |
| `ceph osd test-reweight-by-utilization` | Dry run of the line above. | SAFE |
| `ceph osd stop <id>...` | Stops the OSD daemons and marks them down. | CAUTION |

`ceph osd out` on an OSD that still holds the last copy of data causes PGs to go inactive. Check
`ceph osd ok-to-stop` first.

## Safety checks (read only)

| Command | What it does | Class |
|---|---|---|
| `ceph osd ok-to-stop <id>...` | Whether these OSDs can stop without making PGs unavailable. | SAFE |
| `ceph osd safe-to-destroy <id>...` | Whether these OSDs hold no needed data. | SAFE |
| `ceph osd ok-to-upgrade` | Upgrade-safety check (see the upgrade SOPs). | SAFE |
| `ceph mon ok-to-stop <id>...` | Whether monitors can stop without losing quorum. | SAFE |

Lab output (19.2.3), `ok-to-stop` and `safe-to-destroy` on a three-OSD lab cluster, shortened. The command returns a
non-zero exit code when the answer is no, so a script can use it directly.

```bash
ceph osd ok-to-stop 0
ceph osd ok-to-stop 0 1
ceph osd safe-to-destroy 0
ceph mon ok-to-stop lab1
```

```text
{block(ceph,2)}
```

## PG operations

| Command | What it does | Class |
|---|---|---|
| `ceph pg scrub <pgid>` | Starts a light scrub. | CAUTION |
| `ceph pg deep-scrub <pgid>` | Starts a deep scrub (reads all data). | CAUTION |
| `ceph pg repair <pgid>` | Repairs PG inconsistencies found by scrub. Read [inconsistent PGs](../runbooks/inconsistent-pgs.md) first. | CAUTION |
| `ceph pg force-recovery <pgid>...` | Moves PGs to the front of the recovery queue. | CAUTION |
| `ceph pg force-backfill <pgid>...` | Moves PGs to the front of the backfill queue. | CAUTION |
| `ceph pg cancel-force-recovery <pgid>...` | Restores normal recovery priority. | CAUTION |
| `ceph pg cancel-force-backfill <pgid>...` | Restores normal backfill priority. | CAUTION |
| `ceph osd scrub <id>` / `ceph osd deep-scrub <id>` | Scrubs every PG on one OSD. | CAUTION |
| `ceph osd pool scrub <pool>` / `ceph osd pool deep-scrub <pool>` | Scrubs every PG of one pool. | CAUTION |
| `ceph pg dump` | Full PG map dump. Read only. | SAFE |

Example for one slow PG, with the flag and the scrub kept in separate steps:

```bash
PGID=2.1f
ceph pg "$PGID" query | head -50
ceph pg force-recovery "$PGID"
ceph pg cancel-force-recovery "$PGID"
```

Cancel forced priority once the PG recovers. A forced PG keeps its priority across later events.

```bash
ceph mgr module ls | head -20
ceph balancer status
```

Lab output (19.2.3), `ceph balancer status`

```json
{
    "active": true,
    "last_optimize_duration": "0:00:00.001455",
    "last_optimize_started": "Tue Dec 22 18:08:19 2026",
    "mode": "upmap",
    "no_optimization_needed": true,
    "optimize_result": "Unable to find further optimization, or pool(s) pg_num is decreasing, or distribution is already perfect",
    "plans": []
}
```

```bash
ceph osd map raw o1
```

Lab output (19.2.3)

```text
osdmap e121 pool 'raw' (8) object 'o1' -> pg 8.cf0d001e (8.1e) -> up ([1,0,2], p1) acting ([1,0,2], p1)
```

## Upmap (manual placement)

| Command | What it does | Class |
|---|---|---|
| `ceph osd pg-upmap-items <pgid> <from> <to> [...]` | Moves individual PG replicas. The balancer uses the same mechanism. | CAUTION |
| `ceph osd rm-pg-upmap-items <pgid>` | Removes the mapping and returns the PG to CRUSH placement. | CAUTION |

The `pg-upmap` family is marked "developers only" in the command help. Prefer the
[balancer](https://docs.ceph.com/en/umbrella/rados/operations/balancer/) over hand-written upmaps.

## Related

- [Danger commands](danger-commands.md).
- [OSD flags and weights SOP](../sop/osd/osd-flags-and-weights.md), [OSD down runbook](../runbooks/osd-down.md).
- Upstream: [OSD and PG monitoring](https://docs.ceph.com/en/umbrella/rados/operations/monitoring-osd-pg/),
  [placement groups](https://docs.ceph.com/en/umbrella/rados/operations/placement-groups/).
