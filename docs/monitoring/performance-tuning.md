---
title: "Performance tuning: mClock profiles, memory, BlueStore cache, scrubs and RGW threads"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (option names and defaults from the 21.2.2 option definitions and mclock-config-ref)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Performance tuning: mClock profiles, memory, BlueStore cache, scrubs and RGW threads

> **CAUTION** — tuning changes behaviour for every client and for recovery. Change one option at a time, on one
> daemon class, measure before and after with the dashboards in [dashboards](dashboards.md), and keep the revert
> command next to the change.

This page lists only options confirmed in the 21.2.2 option definitions and the upstream mClock and BlueStore pages.
Values marked "dev default" are the defaults in the source; check your release before you copy them.

## Before you tune

1. Confirm the bottleneck. Use `ceph -s` for client and recovery rates, the OSD latency metrics in
   [metrics guide](metrics-guide.md), and `ceph health detail` for slow ops.
2. Check the current value and its source:

```bash
ceph config get osd osd_mclock_profile
ceph config help osd_mclock_profile
ceph config show osd.0 osd_mclock_profile
```

3. Write down the old value. Revert with `ceph config rm <who> <option>`, which returns the setting to its default.

## mClock scheduler and profiles

The OSD op queue defaults to `mclock_scheduler`. The profile decides how client I/O, recovery and scrubs share the
device.

| Option | Default | Allowed values |
|---|---|---|
| `osd_op_queue` | `mclock_scheduler` | mClock scheduler |
| `osd_mclock_profile` | `balanced` | `balanced`, `high_recovery_ops`, `high_client_ops`, `custom` |
| `osd_mclock_override_recovery_settings` | false | Must be true before manual recovery limits take effect |
| `osd_max_backfills` | 1 | Backfills per OSD |
| `osd_recovery_max_active` | 0 | 0 lets the profile decide |
| `osd_recovery_sleep_hdd` | 0.1 | Seconds of sleep between recovery ops on HDD |

Pick a profile before you set individual recovery values. The profile settings take precedence unless you enable
overrides:

```bash
ceph config set osd osd_mclock_profile high_client_ops
ceph config rm osd osd_mclock_profile
```

Use `high_recovery_ops` only during a planned rebuild with the owner's approval; client latency rises while it runs.
Use `custom` only with the mClock configuration reference open, because it changes the meaning of the recovery and
client limits. Source: [mClock config reference](https://docs.ceph.com/en/umbrella/rados/configuration/mclock-config-ref/).

**CAUTION** — `osd_mclock_override_recovery_settings` true lets manual recovery values override the profile. Set it
only for a planned window, and set it back to false (`ceph config rm osd osd_mclock_override_recovery_settings`)
afterwards.

## Memory and BlueStore cache

| Option | Dev default | Notes |
|---|---|---|
| `osd_memory_target` | 4G | Target memory per OSD. Size the host so that `OSD count x target` plus OS, mons and RGW fit in RAM with headroom. |
| `bluestore_cache_autotune` | true | Lets BlueStore divide the memory target between caches. Leave on. |
| `bluestore_cache_size_hdd` | 1G | Cache used when the device is an HDD and autotune is off. |
| `bluestore_cache_size_ssd` | 3G | Cache used when the device is an SSD and autotune is off. |

Check a host's total memory before raising `osd_memory_target`:

```bash
ceph config set osd osd_memory_target 4294967296
ceph config get osd osd_memory_target
```

`osd_memory_target` is in bytes. The value above is 4 GiB. Do not set it above the RAM you can give each OSD.

## Scrubs

| Option | Default | Effect |
|---|---|---|
| `osd_scrub_load_threshold` | 10.0 | Scrubs wait while the host load is above this value. |
| `mon_max_pg_per_osd` | 500 | Limit used by the PG-per-OSD health check (see [alerts](alerts.md), `CephPGsHighPerOSD`). |

Scrubs that fall behind raise `PG_NOT_SCRUBBED` and `PG_NOT_DEEP_SCRUBBED`. Do not disable scrubs to clear the
alert; the checks exist to find silent corruption. Scrub flags are in the [cluster flags](../cheatsheets/osd-pg.md)
cheatsheet; the flags are `noscrub` and `nodeep-scrub`.

## RGW threads and concurrency

| Option | Default | Notes |
|---|---|---|
| `rgw_thread_pool_size` | 128 | Threads for request processing. |
| `rgw_max_concurrent_requests` | 1024 | Upper bound on concurrent requests per gateway. |
| `rgw_frontends` | `beast port=7480` | The frontend and port. |

Raise these only after you have shown that requests queue in RGW, not in the OSDs. Check the RGW dashboards first
([dashboards](dashboards.md)). Each gateway runs in its own container under cephadm, so change the setting with
`ceph config set client.rgw.<name> ...` for the service's name (check it with `ceph orch ls rgw`).

## Find slow requests and slow OSDs

Start with per-OSD latency. A single OSD with high commit latency points to its device or host; many OSDs at once point to
load or the network.

```bash
ceph osd perf
ceph osd pool stats
```

Lab output (19.2.3), idle cluster

```text
osd  commit_latency(ms)  apply_latency(ms)
  2                   0                  0
  1                   0                  0
  0                   0                  0
```

Then ask the OSD which requests are slow and where they wait. These commands are read-only and go through
`ceph tell`:

```bash
OSD_ID=0
ceph tell "osd.$OSD_ID" dump_blocked_ops
ceph tell "osd.$OSD_ID" dump_historic_ops_by_duration
```

`dump_blocked_ops` lists requests older than `osd_op_complaint_time`. `dump_historic_ops_by_duration` lists the slowest
recent requests with their stages. The lab run below had no blocked requests.

Lab output (19.2.3), from `dump_blocked_ops`

```json
{
    "ops": [],
    "complaint_time": 30,
    "num_blocked_ops": 0
}
```

Check the BlueStore allocator on the same OSD. A high fragmentation rating means that free space is split into small
pieces:

```bash
ceph tell "osd.$OSD_ID" bluestore allocator score block
```

Lab output (19.2.3), from `allocator score`

```json
{
    "fragmentation_rating": 8.3831243040345151e-05
}
```

Network problems between OSDs show up in `dump_osd_network`; see [network troubleshooting](../networking/network-troubleshooting.md).

## Measure after each change

- Re-run the same benchmark from [benchmarking](benchmarking.md) on a test pool, not on production data.
- Compare OSD commit and apply latency, client read and write latency, and recovery rate for the same load window.
- Keep the change only if the target metric improves and no alert appears (see [alerts](alerts.md)).

## Related

- [Capacity planning](capacity-planning.md) for memory per OSD and full-ratio limits.
- [mClock configuration reference](https://docs.ceph.com/en/umbrella/rados/configuration/mclock-config-ref/) and
  [BlueStore configuration reference](https://docs.ceph.com/en/umbrella/rados/configuration/bluestore-config-ref/).
- [Config and auth cheatsheet](../cheatsheets/config-and-auth.md) for `config get`, `set` and `rm`.
