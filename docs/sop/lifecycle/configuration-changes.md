---
title: "Central configuration changes"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Central configuration changes

> **CAUTION** — a change in the central configuration database applies to every daemon that matches its `who` target,
> often at once. A wrong value can slow or stop I/O, and some options take effect only after a restart. Keep a copy of
> the configuration before every change, and never store secrets in the configuration or in `config-key`.

## 1. Purpose

Change, check and roll back Ceph options that live in the monitors' configuration database, and move legacy `ceph.conf`
settings into it.

## 2. Scope

This page covers `ceph config` and `ceph config-key`, and assimilating an old configuration file. It does not cover:

- `ceph.conf` entries that must stay on the host (for example the monitor addresses a client needs before it reaches the
  monitors). Those are read before the monitors answer;
- mClock throttling for backfill, which has its own rules: see [scale-out](scale-out.md);
- the monitor-side pool guard, which is covered by [remove a pool](../removal/remove-pool.md).

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/mon/MonCommands.h` (`config set` with `force`, `config rm`, `config get`, `config dump`,
`config help`, `config log`, `config reset`, `config assimilate-conf`, `config ls`, and the `config-key` set),
`src/mgr/MgrCommands.h` (`config show`, `config show-with-defaults`), `doc/man/8/ceph.rst`, and
`doc/rados/configuration/ceph-conf.rst`.

`ceph config diff` is not a `ceph config` subcommand in the checked tables. Compare dumps instead (step 3). The daemon-level `ceph daemon <name> config diff` is documented in `doc/rados/configuration/ceph-conf.rst` and shows the values of one running daemon, not the central database.

> **UNVERIFIED** — the `config set ... --force` behaviour is not described in the checked documentation. Do not use it
> until its effect is confirmed in the release notes.

## 4. Deployment method

Any.

## 5. Prerequisites

- The option name is confirmed with `ceph config help <option>`. The output gives the default, the type and whether a
  restart is needed for the change.
- The target (`who`) is known: `global`, `mon`, `mgr`, `osd`, `osd.<id>`, a host name, or a class.
- Restart needs are planned. A change that needs a restart is scheduled with [restart daemons](restart-daemons.md).

## 6. Required privileges

`client.admin`, or a key with the `config` capability for the monitors.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wrong value applied to all OSDs at once | Medium | Slow or stopped I/O | Apply to one daemon first with `who` set to `osd.<id>` |
| Option needs a restart that did not happen | Medium | Old value still in use | Check `config show` on the daemon |
| Secret stored in config or `config-key` | Low | Exposure to any key with `mon allow r` | Never store secrets there (see step 6) |
| Legacy file overrides central value | Low | Confusing behaviour | Assimilate and clean the file |
| No record of the old value | Medium | Hard rollback | Save `config dump` before each change |

## 8. Pre-operation health checks

```bash
OPTION=osd_max_backfills
BEFORE=/root/config-dump-before.txt
ceph config help "$OPTION"
ceph config get osd "$OPTION"
ceph config show osd.0 "$OPTION"
ceph config dump > "$BEFORE"
ceph config log 5
```

`ceph config dump` is saved to a file for comparison after the change. Keep it with the change record.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph config help` for the option was read, and the restart requirement is known.
> - [ ] The `who` target was chosen, and a canary daemon is named if the target is wide.
> - [ ] The current value was saved with `ceph config dump` before the change.
> - [ ] The new value is in the change record with its reason.
> - [ ] The change contains no secret, key or password.
> - [ ] The rollback is understood: `ceph config rm` or `ceph config reset <version>`.

### Step 1 — Set the option on a canary first

```bash
OPTION=osd_max_backfills
ceph config set osd.0 "$OPTION" 2
ceph config show osd.0 "$OPTION"
```

`config show` reports the value the running daemon uses. `config set` alone does not prove the daemon picked it up.

### Step 2 — Apply it to the target

```bash
OPTION=osd_max_backfills
ceph config set osd "$OPTION" 2
```

`who` is a section: `global`, a daemon type (`mon`, `mgr`, `osd`), or a daemon (`osd.12`). A host name or a CRUSH device class is a mask on a section, not a section of its own (`doc/rados/configuration/ceph-conf.rst`, "Sections and Masks"). More specific targets override less specific ones.

### Step 3 — Compare before and after

```bash
BEFORE=/root/config-dump-before.txt
AFTER=/root/config-dump-after.txt
ceph config dump > "$AFTER"
diff "$BEFORE" "$AFTER"
```

Use `diff` on the saved dumps; `ceph config diff` is not a `ceph config` subcommand in the checked tables. `BEFORE` is the file saved in section 8;
for a second change, save under a new name so that the earlier dump is kept.

### Step 4 — Assimilate a legacy configuration file (one time)

On a host with a legacy `ceph.conf`, move the options it holds into the monitors' database and write the leftovers to a
minimal file:

```bash
ceph config assimilate-conf < /etc/ceph/ceph.conf > /root/ceph.conf.minimal
```

Review the output before you replace the file. Options the monitors cannot manage stay in the minimal file. Do not replace
`/etc/ceph/ceph.conf` on any host until the minimal file has been reviewed and the monitor addresses are in it.

### Step 5 — Look up a value or a history entry

```bash
ceph config get osd.0 osd_max_backfills
ceph config log 10
```

### Step 6 — Config-key (only for non-secret data)

`config-key` is a general key-value store in the monitors. cephadm and some modules use it. Do not use it for
configuration, and never for a password, a key or a token.

```bash
ceph config-key exists "example/key"
```

> **Security note** — CVE-2026-50152 (see the [release support matrix](../../releases/release-support-matrix.md)) allows any
> cephx key with `mon allow r` to read the monitor config-key store, including LUKS passphrases and the cephadm SSH key. Upgrade
> to a fixed release and rotate those secrets. Do not list or dump `config-key` on a cluster that has not been fixed.

## 10. Expected output

```text
Illustrative output of ceph config show osd.0 osd_max_backfills
2
```

```text
Illustrative output of ceph config log 5
 1  2026-12-23T09:12:44.102+0000 ... osd osd_max_backfills = 2
```

## 11. Validation

```bash
ceph config get osd osd_max_backfills
ceph config show osd.0 osd_max_backfills
ceph -s
```

The value shows on the daemon, not only in the database. `ceph -s` shows no new warning.

## 12. Rollback

- Remove the central override: `ceph config rm osd osd_max_backfills`. The daemon falls back to its default or to the
  next more general value.
- Restore a previous state: `ceph config log` shows numbered history entries, and `ceph config reset <num>` reverts the
  database to that version. This reverts every change after that entry, not only this one; check the log first.
- A file replaced in step 4: restore the saved copy of `/etc/ceph/ceph.conf` on that host.

## 13. Escalation

- Clients or daemons slow after the change: roll back at once and check [slow ops](../../runbooks/slow-ops.md).
- A daemon does not take the value after restart: compare `config show` with `config get`; escalate the option name to the
  owner of the release notes.
- A secret was put in the config or in `config-key`: treat it as exposed, rotate it, and go to [key rotation](../../security/key-rotation.md).

## 14. Post-operation checks

- Keep the saved dumps with the change record.
- Remove the temporary dump files from the admin host after the retention period.
- Run [cluster-health.sh](../../../scripts/cluster-health.sh).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/configuration/ceph-conf/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph/#config>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
