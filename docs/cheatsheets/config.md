---
title: "Configuration cheatsheet"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Configuration cheatsheet

The monitors store the central configuration. A daemon combines several sources. The later one in this list wins:

1. Built-in default
2. Monitor database (`ceph config set`): `global`, then type (`osd`), then with mask (`osd/class:ssd`), then daemon (`osd.3`)
3. Local `ceph.conf`
4. Environment and command line of the daemon
5. Runtime override (`ceph tell … config set`), lost at restart

So a line in a local `ceph.conf` silently beats `ceph config set`. Check with `ceph config show`.

## Find a value

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph config dump` | Everything in the monitor database | SAFE | mon r | all | Can contain passwords of modules |
| `ceph config get WHO OPTION` | Value from the database or the default | SAFE | mon r | all | Not necessarily what the daemon uses |
| `ceph config show DAEMON` | What the daemon really uses, with the source | SAFE | mgr r | all | The daemon must be running |
| `ceph config show-with-defaults DAEMON` | The same with all defaults | SAFE | mgr r | all | Very long |
| `ceph config help OPTION` | Description, type, default, runtime or restart | SAFE | mon r | all | |
| `ceph tell DAEMON config diff` | Differences from the defaults | SAFE | admin | all | |

```bash
ceph config help osd_max_backfills
ceph config get osd osd_max_backfills
ceph config show osd.0 osd_max_backfills
ceph config dump
```

Lab output (19.2.3), shortened

```text
osd_max_backfills - Maximum number of concurrent local and remote backfills or recoveries per OSD
  (uint, advanced)
  Default: 1
  Can update at runtime: true
  Services: [osd]
  See also: [osd_mclock_override_recovery_settings]
```

`Can update at runtime: false` means that the daemon needs a restart.

## Change a value

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph config set WHO OPTION VALUE` | Sets it for good | CAUTION | mon rw | all | Affects all matching daemons at once |
| `ceph config rm WHO OPTION` | Back to the default | CAUTION | mon rw | all | |
| `ceph tell DAEMON config set OPTION VALUE` | Until the next restart | CAUTION | admin | all | Easy to forget. `config diff` finds it |
| `ceph config assimilate-conf -i FILE` | Imports a `ceph.conf` | CAUTION | mon rw | all | Prints the options that it could not import |

```bash
ceph config set osd.0 debug_osd 5/5
ceph config get osd.0
ceph config rm osd.0 debug_osd
ceph config set osd/class:hdd osd_max_scrubs 2
ceph config rm osd/class:hdd osd_max_scrubs
```

Lab output (19.2.3)

```text
WHO    MASK  LEVEL     OPTION     VALUE  RO
osd.0        advanced  debug_osd  5/5
```

The monitor checks the name and the range. In the lab, `ceph config set osd osd_memory_target 512M` failed with `EINVAL`, because the minimum is 939524096 bytes. A typing error in the option name fails too.

## See and undo changes

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph config log 10` | Last changes with time and values | SAFE | mon r | all | It does not record who made the change |
| `ceph config reset N` | Returns to version N of the history | CAUTION | mon rw | all | Undoes **all** changes after N, not only yours |

```bash
ceph config log 3
```

Lab output (19.2.3)

```text
--- 9 --- 2026-12-22T18:08:59.647876+0000 ---
+ osd.0/debug_osd = 5/5
--- 8 --- 2026-12-22T18:06:04.010057+0000 ---
- mgr/mgr/prometheus/exclude_perf_counters = false
```

`ceph config reset 0` empties the whole configuration. In the lab this moved the dashboard and the metrics endpoint back to their default ports. To undo one change, use `ceph config set` or `config rm`.

## Client configuration and secrets

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph config generate-minimal-conf` | `ceph.conf` for clients | SAFE | mon r | all | |
| `ceph config-key ls` | Names in the key/value store | SAFE | admin | all | Before 19.2.6 and 20.2.4 `mon r` was enough (CVE-2026-50152) |
| `ceph config-key get KEY` | One value | SAFE | admin | all | Can be a private key or password |
| `ceph config-key set KEY -i FILE` | Stores a value | CAUTION | admin | all | Do not put secrets on the command line |

```bash
ceph config generate-minimal-conf | sudo tee /etc/ceph/ceph.conf
```

Lab output (19.2.3)

```text
# minimal ceph.conf for f1eee601-5959-4891-b4d7-a0b80f1ef32d
[global]
	fsid = f1eee601-5959-4891-b4d7-a0b80f1ef32d
	mon_host = [v2:127.0.0.1:3370/0,v1:127.0.0.1:6779/0]
```

## Defaults that changed

| Option | 19, 20 | 21 |
|---|---|---|
| `mon_target_pg_per_osd` | 100 | 200 |
| `mon_max_pg_per_osd` | 250 | 500 |
| `osd_op_num_shards_hdd` | 5 | 1 |

A value that you set by hand years ago stays after an upgrade. Review `ceph config dump` before each upgrade, and remove settings that nobody can explain.

## Related pages

- <https://docs.ceph.com/en/umbrella/rados/configuration/ceph-conf/>
- [Upgrade pre-checks](../sop/upgrades/pre-upgrade-checks.md)
