---
title: "Cheatsheet: cephadm and the orchestrator (ceph orch)"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Cheatsheet: cephadm and the orchestrator (`ceph orch`)

> **CAUTION** — orchestrator commands start, stop, redeploy and place daemons. Removing an OSD, zapping a device,
> removing a host and draining with zap are CRITICAL; they are in [danger commands](danger-commands.md).

Background: [host management](https://docs.ceph.com/en/umbrella/cephadm/host-management/),
[operations](https://docs.ceph.com/en/umbrella/cephadm/operations/), and the repository's
[lifecycle SOPs](../sop/lifecycle/README.md) and [removal SOPs](../sop/removal/README.md).

Command names below come from `src/pybind/mgr/orchestrator/module.py` and `src/pybind/mgr/cephadm/module.py` in the
21.2.2 tree. Some `orch` subcommands only work with cephadm; the orchestrator returns an error for others.

## Status and inventory

| Command | What it does | Class |
|---|---|---|
| `ceph orch status` | Orchestrator backend and whether it is paused. | SAFE |
| `ceph orch ls [service] [--format json]` | Services and their placement. | SAFE |
| `ceph orch ps [host] [--daemon_type T]` | Daemons with host, status and version. | SAFE |
| `ceph orch host ls` | Hosts, labels and status. | SAFE |
| `ceph orch device ls [host] [--refresh]` | Storage devices and whether they are usable for OSDs. | SAFE |
| `ceph orch host ok-to-stop <host>` | Would stopping every daemon on this host be safe? Check only. | SAFE |
| `ceph orch osd rm status` | Progress of OSD removals queued by the orchestrator. | SAFE |
| `ceph orch upgrade status` | Progress of a running upgrade. | SAFE |
| `ceph orch upgrade check [--image I]` | Pre-flight checks for an upgrade target. Read only. | SAFE |
| `ceph orch certmgr cert ls` / `ceph orch certmgr cert check` | Certificates managed by cephadm. | SAFE |
| `ceph cephadm check-host <host>` | Runs host checks for cephadm prerequisites. | SAFE |
| `ceph cephadm config-check status` | Whether configuration checks are enabled. | SAFE |

On a host, `cephadm check-host` runs the same prerequisite checks without the orchestrator. Lab output (19.2.3), on a host with
no time service:

```bash
sudo cephadm check-host
```

```text
docker (/usr/bin/docker) is present
systemctl is present
lvcreate is present
No time sync service is running; checked for ['chrony.service', 'chronyd.service', 'systemd-timesyncd.service', 'ntpd.service', 'ntp.service', 'ntpsec.service', 'openntpd.service', 'timemaster.service']
ERROR: No time synchronization is active
```

The check reports `ERROR: No time synchronization is active`. Start a time service on that host and run the check again
before you add the host to the cluster.

## Pausing the orchestrator

| Command | What it does | Class |
|---|---|---|
| `ceph orch pause` | Stops cephadm from making changes (it keeps observing). | CAUTION |
| `ceph orch resume` | Resumes orchestration. | CAUTION |
| `ceph orch set-unmanaged <service>` | Stops cephadm from managing a service. Its daemons keep running. | CAUTION |
| `ceph orch set-managed <service>` | Returns a service to cephadm management. | CAUTION |

## Hosts

| Command | What it does | Class |
|---|---|---|
| `ceph orch host add <host> [<addr>] [--labels ...]` | Adds a host over SSH. Requires the cephadm SSH key on the host. | CAUTION |
| `ceph orch host label add <host> <label>` / `label rm` | Labels control placement. | CAUTION |
| `ceph orch host maintenance enter <host> [--force] [--yes-i-really-mean-it]` | Stops every Ceph daemon on the host and disables them. Run `host ok-to-stop` first. | CAUTION |
| `ceph orch host maintenance exit <host>` | Brings the host's daemons back. | CAUTION |
| `ceph orch host drain <host> [--keep-conf-keyring]` | Moves daemons off the host, OSDs included. Does not zap devices unless `--zap-osd-devices` is passed (CRITICAL). | CAUTION |
| `ceph orch host drain stop <host>` | Cancels a drain in progress. | CAUTION |
| `ceph orch host set-addr <host> <addr>` | Changes the address cephadm uses. | CAUTION |
| `ceph orch host rescan <host>` | Re-scans devices on a host. | SAFE |

Maintenance and the drain workflow are in [host maintenance mode](../sop/lifecycle/host-maintenance-mode.md). The
`--yes-i-really-mean-it` flag is a prompt for a human decision, not a shortcut.

## Services and placement

| Command | What it does | Class |
|---|---|---|
| `ceph orch apply <service-type> ...` | Applies a service spec (for example `mon`, `mgr`, `rgw`, `mds`, `nfs`, `nvmeof`, `smb`). | CAUTION |
| `ceph orch apply -i <spec.yaml>` | Applies a YAML spec file. Specs are declarative: services not listed are not removed. | CAUTION |
| `ceph orch apply osd --all-available-devices` | Creates OSDs on every available device. Use a spec file on real clusters. | CAUTION |
| `ceph orch apply osd --unmanaged=true` | Stops automatic OSD creation. | CAUTION |
| `ceph orch daemon start\|stop\|restart\|reconfig <daemon>` | Acts on one daemon, for example `osd.12`. `stop` on an OSD does not make it safe; check `osd ok-to-stop`. | CAUTION |
| `ceph orch daemon redeploy <daemon> [--image I]` | Recreates one daemon's container, optionally with another image. | CAUTION |
| `ceph orch rm <service> [--force]` | Removes a whole service and its daemons. | CRITICAL (see danger commands) |

Example spec for a host-scoped placement. Verify fields against the
[service spec reference](https://docs.ceph.com/en/umbrella/cephadm/services/) for your release before applying:

```yaml
service_type: rgw
service_id: photos
placement:
  count: 2
  label: rgw
```

## Upgrades

| Command | What it does | Class |
|---|---|---|
| `ceph orch upgrade start --image <image>` | Starts a staggered upgrade. Its order and checks are in the [cephadm upgrade SOP](../sop/upgrades/cephadm-upgrade.md). | CAUTION |
| `ceph orch upgrade pause` / `resume` | Pauses or continues the upgrade between daemons. | CAUTION |
| `ceph orch upgrade stop` | Stops the upgrade. Daemons already upgraded stay upgraded. | CAUTION |

Upgrades are covered in the [upgrade SOPs](../sop/upgrades/README.md). `HEALTH_OK` does not authorise an upgrade.

## Key management

| Command | What it does | Class |
|---|---|---|
| `ceph cephadm get-pub-key` | Prints the public key cephadm uses to reach hosts. Public. | SAFE |
| `ceph cephadm get-user` | SSH user used by cephadm. | SAFE |
| `ceph cephadm generate-key` | Generates a new SSH key pair for cephadm. Hosts must accept the new public key before the old one is removed. | CAUTION |
| `ceph cephadm clear-key` | Removes the SSH private key from the mgr store. cephadm can no longer reach hosts. | CAUTION |
| `ceph orch daemon rotate-key <daemon>` | **Not supported in 21.2.2.** The option appears in the [cephadm operations doc](https://docs.ceph.com/en/umbrella/cephadm/operations/), but the orchestrator rejects `rotate-key` and cephadm raises "not supported in this release". Key rotation happens during an upgrade; see [key rotation](../security/key-rotation.md). | SAFE (rejected) |

> **UNVERIFIED** — whether `orch daemon rotate-key` works on Squid or Tentacle. The upstream cephadm operations page
> documents it, but the 21.2.2 source rejects it. Check `ceph orch daemon --help` on the target release.

## Related

- [OSD and PG operations](osd-pg.md), [danger commands](danger-commands.md), [config and auth](config-and-auth.md).
- Upstream: [orchestrator CLI](https://docs.ceph.com/en/umbrella/mgr/orchestrator/),
  [cephadm](https://docs.ceph.com/en/umbrella/cephadm/).
