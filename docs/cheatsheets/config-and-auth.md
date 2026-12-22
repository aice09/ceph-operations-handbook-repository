---
title: "Cheatsheet: configuration, debug levels, CephX auth and config-key"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# Cheatsheet: configuration, debug levels, CephX auth and config-key

> **CAUTION** — the central config database, auth keys and `config-key` store control every daemon and client. A
> wrong `auth caps` or `auth rm` locks clients out. `auth wipe-rotating-service-keys`, `config-key rm` on LUKS or
> cephadm secrets, and `config reset` on an old version are CRITICAL and are in [danger commands](danger-commands.md).

Background: [CephX users and caps](../security/cephx-users-and-caps.md), [key rotation](../security/key-rotation.md),
[configuration changes SOP](../sop/lifecycle/configuration-changes.md), [logging](../monitoring/logging.md).

```bash
WHO=osd.12
CLIENT=client.webapp
```

## Central configuration

The monitors store settings in one database. `who` is `global`, a daemon type (`mon`, `mgr`, `osd`, `mds`, `client`,
`rgw`), or a single daemon (`osd.12`). A more specific entity wins over a broader one.

| Command | What it does | Class |
|---|---|---|
| `ceph config get <who> [key]` | Effective value for an entity, or all values for it. | SAFE |
| `ceph config dump` | Every value stored in the central database. | SAFE |
| `ceph config show <daemon> [key]` | Values a running daemon uses, including its source. | SAFE |
| `ceph config show-with-defaults <daemon>` | Same, with defaults shown. | SAFE |
| `ceph config help <key>` | Description, type and default of an option. | SAFE |
| `ceph config ls` | Every option name the cluster knows. | SAFE |
| `ceph config log [num]` | Recent history of changes made through `config set`. | SAFE |
| `ceph config set <who> <key> <value> [--force]` | Sets a value for an entity. Applied to running daemons if the option is runtime-changeable. | CAUTION |
| `ceph config rm <who> <key>` | Removes a value; the entity falls back to the broader value. | CAUTION |
| `ceph config assimilate-conf` | Moves options from a local `ceph.conf` into the database and prints a minimal file. Review the output first. | CAUTION |
| `ceph config generate-minimal-conf` | Prints a minimal `ceph.conf` for clients. Read only. | SAFE |
| `ceph config reset <num>` | Reverts the whole database to an earlier version from `config log`. | CRITICAL (see danger commands) |

Example: lower a single OSD's log level, then remove the override:

```bash
ceph config set "$WHO" debug_osd 1/5
ceph config rm "$WHO" debug_osd
```

Check the result with `ceph config get "$WHO" debug_osd`. Not every option applies at runtime; `ceph config help`
says whether a restart is needed.

```bash
ceph config help osd_max_backfills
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

```bash
ceph config get osd.0
```

Lab output (19.2.3)

```text
WHO    MASK  LEVEL     OPTION     VALUE  RO
osd.0        advanced  debug_osd  5/5
```

The monitor checks the name and the range of a value. In the lab, `ceph config set osd osd_memory_target 512M` failed
with `EINVAL`, because the minimum is 939524096 bytes. A typing error in the option name fails too.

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

`ceph config reset 0` empties the whole database. In the lab this moved the dashboard and the metrics endpoint back to
their default ports. To undo one change, use `ceph config set` or `ceph config rm`.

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

## Runtime debug and daemon settings

| Command | What it does | Class |
|---|---|---|
| `ceph tell osd.<id> config set <name> <value>` | Changes one daemon's running value only (not stored). Lost on restart. | CAUTION |
| `ceph tell osd.\* config set <name> <value>` | Same for all OSDs. The `*` wildcard is accepted for daemon IDs. | CAUTION |
| `ceph tell <daemon> config get <name>` | Running value of one option on one daemon. | SAFE |
| `ceph daemon <name> config show` | Via the admin socket on the daemon's host. Use when the monitors are unreachable. | SAFE |
| `ceph daemon <name> config set <name> <value>` | Admin socket form of the runtime change. Run on the host. | CAUTION |

Debug levels use the form `log/memory`, for example `debug_osd 0/5` (the upstream example). To return to the default,
read it with `ceph config help debug_osd` and set that value again, or remove the central override with
`ceph config rm`. Restore debug levels after the investigation; they fill disks quickly.

## Cluster log

| Command | What it does | Class |
|---|---|---|
| `ceph log last [num] [debug\|info\|sec\|warn\|error] [channel]` | Recent cluster log lines, optionally filtered. | SAFE |
| `ceph log <text>` | Writes a line to the monitor log. Useful as a change marker. | CAUTION |
| `ceph -w` | Follows the cluster log live. | SAFE |

## CephX authentication

| Command | What it does | Class |
|---|---|---|
| `ceph auth ls` | Every entity with its caps. Prints keys: do not paste the output into tickets. | CAUTION |
| `ceph auth get <entity>` | Key and caps of one entity. Prints the key. | CAUTION |
| `ceph auth print-key <entity>` | Prints only the key. | CAUTION |
| `ceph auth export [entity]` | Writes a keyring for one entity or all of them. | CAUTION |
| `ceph auth add <entity> [caps...]` | Creates an entity; fails if it exists. | CAUTION |
| `ceph auth get-or-create <entity> [caps...]` | Creates the entity, or returns the existing key. For an existing entity the given caps must match its current caps (command help); it does not change them. | CAUTION |
| `ceph auth get-or-create-key <entity> [caps...]` | Same, printing only the key. | CAUTION |
| `ceph auth caps <entity> <daemon> '<cap>' ...` | Replaces all caps of an entity. Caps not repeated are removed. | CAUTION |
| `ceph auth rm <entity>` | Deletes the entity. Its clients are rejected at the next reconnect. | CAUTION |
| `ceph auth rotate <entity> [--key-type=<type>]` | Generates a new key and retires the old one at once. Stop the daemon first. | CAUTION |
| `ceph auth get-or-create-pending <entity>` | Creates a pending key for an entity; the active key is unchanged. | CAUTION |
| `ceph auth commit-pending <entity>` | Makes the pending key the active key. | CAUTION |
| `ceph auth clear-pending <entity>` | Discards the pending key. | CAUTION |
| `ceph auth import -i <keyring>` | Loads entities from a keyring file. | CAUTION |
| `ceph auth dump-keys` | Prints every key in the cluster. Read only, but it exposes every secret; never run it in a shared shell or log. | CAUTION |

`ceph auth rotate-pending` is **not** in 19.2.8, 20.2.6 or 21.2.2. It exists on the `main` branch of the
documentation only. Use the `get-or-create-pending`, `commit-pending` and `clear-pending` commands above, as the
[key rotation page](../security/key-rotation.md) describes.

The `--key-type` values and the procedure for moving to `aes256k` are in the
[CephX key migration SOP](../sop/upgrades/cephx-key-migration.md). Do not duplicate that procedure here.

## config-key store

The monitors keep secrets in the config-key store, including OSD LUKS passphrases and the cephadm SSH key. Treat it as a
secret store.

| Command | What it does | Class |
|---|---|---|
| `ceph config-key ls` | Key names only. | SAFE |
| `ceph config-key exists <key>` | Checks whether a key is present. | SAFE |
| `ceph config-key set <key> [<value>]` | Writes a value. Use a file or stdin for secrets, never the command line. | CAUTION |
| `ceph config-key get <key>` | Prints a value. The output is secret. | CAUTION |
| `ceph config-key dump [prefix]` | Prints every key and value under a prefix. | CAUTION |
| `ceph config-key rm <key>` | Removes a key. Removing a LUKS or SSH secret breaks the daemon or host that needs it. | CRITICAL (see danger commands) |

CVE-2026-50152 showed that any CephX key with `mon allow r` could read this store on unpatched releases. See
[audit and CVE tracking](../security/audit-and-cve-tracking.md).

## Manager modules

| Command | What it does | Class |
|---|---|---|
| `ceph mgr module ls` | Enabled and available modules. | SAFE |
| `ceph mgr module enable <module>` | Enables a module. | CAUTION |
| `ceph mgr module disable <module>` | Disables a module. Its commands and metrics stop. | CAUTION |
| `ceph mgr fail [name]` | Fails over the active mgr. Dashboards and the prometheus endpoint move. | CAUTION |
| `ceph mgr stat` | Basic manager state. | SAFE |

`ceph mgr module force disable` exists for always-on modules. Do not use it without a written reason.

## Related

- [Cluster status](cluster-status.md), [cephadm and orchestrator](cephadm-orch.md), [danger commands](danger-commands.md).
- Upstream: [CephX configuration](https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/),
  [config database](https://docs.ceph.com/en/umbrella/rados/configuration/ceph-conf/),
  [log and debug](https://docs.ceph.com/en/umbrella/rados/troubleshooting/log-and-debug/).
