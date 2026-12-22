---
title: "ceph orch cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# ceph orch cheatsheet

`ceph orch` describes the state you want. The cephadm module of the active manager makes it true, some time later. So a command that returns "Scheduled" has not finished. All reading commands need `mgr r`, all others `mgr rw`.

> **UNVERIFIED** — The lab has no orchestrator. Syntax was checked against the 19.2.3 signatures and the 19.2.8, 20.2.6 and 21.2.2 sources. Outputs are illustrative.

## See the state

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph orch status` | Backend, available, paused | SAFE | mgr r | all | `No orchestrator configured` in a package-based cluster |
| `ceph orch ls` | Services: wanted and running | SAFE | mgr r | all | |
| `ceph orch ps` | Daemons with host, state, version | SAFE | mgr r | all | Cached. `--refresh` asks the hosts again |
| `ceph orch host ls` | Hosts, addresses, labels | SAFE | mgr r | all | |
| `ceph orch device ls` | Disks and why they are rejected | SAFE | mgr r | all | `--wide`, `--refresh` |
| `ceph -W cephadm`, `ceph log last cephadm` | What cephadm does | SAFE | mon r | all | |
| `ceph orch ls --export` | All specifications as YAML | SAFE | mgr r | all | Can contain passwords. Save it before changes |

```bash
ceph orch status
ceph orch ls
HOST=ceph-osd-01
ceph orch ps "$HOST" --refresh
ceph orch ls --export > /root/ceph-specs.yaml
```

Illustrative output

```text
NAME   PORTS   RUNNING  REFRESHED  AGE  PLACEMENT
mon                3/3  4m ago     30d  count:3
mgr                2/2  4m ago     30d  count:2
osd.hdd             24  4m ago     30d  label:osd
```

If `RUNNING` differs from the wanted number for more than a few minutes, look at `ceph orch ps` and `ceph log last cephadm`.

## Services

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph orch apply -i FILE --dry-run` | Shows what would change | SAFE | mgr rw | all | Run it twice for OSDs: the first call only starts the preview |
| `ceph orch apply -i FILE` | Applies the specification | CAUTION | mgr rw | all | OSD specifications can use every matching disk, also future ones |
| `ceph orch apply mon --placement 'count:5'` | Sets one service | CAUTION | mgr rw | all | Replaces the old placement |
| `ceph orch apply mgmt-gateway`, `oauth2-proxy` | New services | CAUTION | mgr rw | 20+ | |
| `ceph orch rm SERVICE` | Removes a service and its daemons | CRITICAL | mgr rw | all | For an OSD service, the OSDs stay and are no longer managed |
| `ceph orch pause`, `resume` | Stops all background work | CAUTION | mgr rw | all | Failed daemons are not replaced while paused |
| `ceph orch set-unmanaged SERVICE` | Stops changes for one service | CAUTION | mgr rw | all | `set-managed` undoes it |

```bash
ceph orch apply -i service.yaml --dry-run
ceph orch apply -i service.yaml
ceph orch ls --service_name mgr
```

## Daemons

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph orch daemon restart NAME` | Restarts one daemon | CAUTION | mgr rw | all | `ok-to-stop` first |
| `ceph orch daemon redeploy NAME` | New container, optional `--image` | CAUTION | mgr rw | all | |
| `ceph orch daemon reconfig NAME` | Writes the config file again | CAUTION | mgr rw | all | |
| `ceph orch restart SERVICE` | Restarts all daemons of a service | CRITICAL | mgr rw | all | Not one by one with checks. For OSDs, restart them one at a time |
| `ceph orch daemon rm NAME` | Removes a daemon | CRITICAL | mgr rw | all | cephadm deploys it again if the specification wants it |
| `ceph orch daemon rotate-key NAME` | **Refused in all three releases** | | | none | See [Key rotation](../security/key-rotation.md#commands-that-look-right-but-are-not) |

```bash
ceph osd ok-to-stop 3 && ceph orch daemon restart osd.3
```

## Hosts

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph orch host add HOST IP` | Adds a host | CAUTION | mgr rw | all | The cephadm SSH key must be there. OSD specifications can use its disks at once |
| `ceph orch host label add HOST LABEL` | Labels drive placement | CAUTION | mgr rw | all | `_admin` copies the admin key to the host |
| `ceph orch host ok-to-stop HOST` | Tests whether the host may stop | SAFE | mgr rw | all | |
| `ceph orch host maintenance enter HOST` | Stops the daemons and sets `noout` for the host | CAUTION | mgr rw | all | `--force` skips warnings |
| `ceph orch host maintenance exit HOST` | Starts them again | CAUTION | mgr rw | all | `--force`, `--offline` from 20 |
| `ceph orch host drain HOST` | Moves all daemons away, including OSD data | CRITICAL | mgr rw | all | Check the free space. `host drain stop` from 20 |
| `ceph orch host rm HOST` | Removes an empty host | CAUTION | mgr rw | all | `--offline --force` for a dead host: its daemons are given up |

```bash
HOST=ceph-osd-01
ceph orch host ok-to-stop "$HOST"
ceph orch host maintenance enter "$HOST"
ceph orch host maintenance exit "$HOST"
```

## OSDs and devices

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph orch daemon add osd HOST:DEVICE` | One OSD | CRITICAL | mgr rw | all | Uses the whole disk |
| `ceph orch osd rm ID --replace` | Drains, then destroys. Keeps the ID | CAUTION | mgr rw | all | The normal way to replace a disk |
| `ceph orch osd rm ID --zap` | Drains, purges and erases | CRITICAL | mgr rw | all | |
| `ceph orch osd rm ID --force` | Does not wait until the data is safe | CRITICAL | mgr rw | all | **Can lose data** |
| `ceph orch osd rm status`, `osd rm stop ID` | Progress, cancel | SAFE, CAUTION | mgr r, rw | all | |
| `ceph orch device zap HOST DEVICE --force` | Erases a disk | CRITICAL | mgr rw | all | Compare the serial number |
| `ceph orch device light on DEVID` | Identification light | SAFE | mgr rw | all | Needs hardware support |

> **STOP — CONFIRM**
> `device zap` destroys the content. Read the serial number from `ceph orch device ls --wide` and from the disk itself.

```bash
OSD_ID=12
ceph orch osd rm "$OSD_ID" --replace
ceph orch osd rm status
HOST=ceph-osd-01
DEVICE=/dev/sdk
ceph orch device ls "$HOST" --wide
ceph orch device zap "$HOST" "$DEVICE" --force
```

## Upgrade

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph orch upgrade check IMAGE` | Which daemons would change | SAFE | mgr rw | all | |
| `ceph orch upgrade start --ceph-version V` | Starts it | CRITICAL | mgr rw | all | No downgrade afterwards |
| `… --daemon-types`, `--hosts`, `--services`, `--limit` | Upgrade in stages | CRITICAL | mgr rw | all | The order is still fixed: mgr, mon, others |
| `… --crush_bucket_type`, `--crush_bucket_name` | OSDs by CRUSH bucket | CRITICAL | mgr rw | 21 | |
| `ceph orch upgrade status` | Progress. `--format` from 20 | SAFE | mgr r | all | |
| `ceph orch upgrade pause`, `resume`, `stop` | Control | CAUTION | mgr rw | all | `stop` leaves mixed versions |

```bash
ceph orch upgrade status
ceph versions
```

Procedure: [cephadm upgrade](../sop/upgrades/cephadm-upgrade.md).

## Certificates

| Command | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|
| `ceph orch certmgr cert ls` | SAFE | mgr r | 20+ | 19 has `ceph orch cert-store cert ls`, which is gone in 20 |
| `ceph orch certmgr cert check` | SAFE | mgr r | 20+ | |
| `ceph orch certmgr cert get NAME` | SAFE | mgr r | 20+ | The documentation still shows `ceph orch sd dump cert`, which is gone in 20 |
| `ceph orch certmgr cert set …`, `key set …` | CAUTION | mgr rw | 20+ | Then reconfigure the service |

## When nothing happens

1. `ceph orch status`: paused?
2. `ceph health detail`: `CEPHADM_HOST_CHECK_FAILED`, `CEPHADM_STRAY_DAEMON`, `CEPHADM_APPLY_SPEC_FAIL`?
3. `ceph log last 50 debug cephadm`
4. `ceph cephadm check-host HOST`
5. `ceph mgr fail`. This restarts the module on a standby and is safe for client I/O.

## Related pages

- <https://docs.ceph.com/en/umbrella/mgr/orchestrator/>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
- <https://docs.ceph.com/en/umbrella/cephadm/host-management/>
