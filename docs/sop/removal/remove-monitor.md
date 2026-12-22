---
title: "Remove a monitor"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Remove a monitor

> **CRITICAL** — a monitor is a vote in Paxos. Removing one from a cluster that has no spare quorum margin stops the
> cluster: no map changes, no new OSDs, no orchestrator commands. Remove a monitor only after the remaining monitors
> form a quorum that survives the next failure.

## 1. Purpose

Remove one `ceph-mon` daemon from the cluster, for example when a monitor host is retired or when the monitor count is
reduced from five to three.

## 2. Scope

This page removes a healthy monitor from a cluster that has quorum. It does not:

- replace a monitor with a new one on another host. Add the new monitor first, wait for it to join quorum, then remove
  the old one. That order keeps quorum at every step.
- recover a cluster that has lost quorum. Use [monitor quorum loss](../../runbooks/mon-quorum-loss.md) and
  [monitor store recovery](../../runbooks/mon-store-recovery.md). Those runbooks edit the monmap and are not part of
  this SOP.

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/mon/MonCommands.h` (`mon rm`, `mon remove` marked deprecated, `quorum_status`,
`mon stat`) and `src/pybind/mgr/orchestrator/module.py` (`orch daemon rm`, which requires `--force` for a mon).

> **UNVERIFIED** — whether `ceph mon rm` is accepted by Squid 19.2.x and Tentacle 20.2.x in the same form. Check
> `ceph mon rm --help` on the target cluster.

## 4. Deployment method

cephadm: `ceph orch daemon rm`. Package-based clusters use `ceph mon rm` and `systemctl`, shown in step 2b.

## 5. Prerequisites

- The cluster has an odd number of monitors (three or five), and the monitors left after the removal are still a
  majority of the new count. Going from three monitors to two leaves no failure margin: add the replacement first and
  remove the old one afterwards.
- All remaining monitors are `in` quorum, and their clocks are synchronised. Check
  [clock skew](../../runbooks/clock-skew.md) if the health report mentions skew.
- A replacement monitor is planned if the cluster should keep its monitor count.
- The monitor is not the one the client configuration points to; update `mon_host` in client configs first.

## 6. Required privileges

`client.admin` in `cephadm shell`. For the package-based path, root on the monitor host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Quorum lost by removing the wrong monitor | Medium | Cluster-wide outage | Check `quorum_status` before and after; remove one at a time |
| cephadm redeploys the removed monitor | High, if the placement still lists it | Monitor returns | Update `ceph orch apply mon` placement first |
| Clients keep using the removed address | High | Connection retries and slow starts | Update `mon_host` in `ceph.conf` and client keyrings |
| Mon data directory deleted too early | Low | Monitor cannot rejoin | Keep the directory until the cluster has been stable for a week |
| Clock skew during the change | Low | Monitor refuses to join | Check time sync on every monitor host |

## 8. Pre-operation health checks

```bash
MON_NAME=mon-03
ceph -s
ceph quorum_status --format json-pretty | grep -E '"quorum_names"|"quorum_leader_name"'
ceph mon ok-to-stop "$MON_NAME"
ceph mon stat
ceph orch ps --daemon_type mon
```

Before going on, `quorum_names` must list every monitor, and `ceph mon stat` must show the expected count.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph quorum_status` lists every monitor in `quorum_names`, and the output is saved to the change record.
> - [ ] After the removal, the remaining monitors still form a majority of the new count, with one spare failure allowed.
> - [ ] `ceph -s` shows no `MON_CLOCK_SKEW`, `MON_DOWN` or `MON_DISK_*` warning.
> - [ ] The orchestrator placement for `mon` is updated so that the removed host is no longer listed.
> - [ ] `mon_host` in client configuration no longer names the removed monitor, or the clients were checked.
> - [ ] The monitor's data directory will be archived (step 4) before anything is deleted. cephadm moves the store aside; it does not delete it (step 2).
> - [ ] Client owners and the on-call operator were notified of the window.
> - [ ] The rollback is understood: a removed monitor is re-added as a new daemon, with a new data directory.

### Step 1 — cephadm: update the placement

```bash
ceph orch apply mon --placement="mon-01 mon-02 mon-04"
```

Replace the host list with the monitors that stay. Without this, cephadm redeploys the monitor you remove. The
`--placement` syntax is the one in `doc/cephadm/services/mon.rst`.

### Step 2 — cephadm: remove the daemon

```bash
MON_NAME=mon-03
ceph orch daemon rm "mon.${MON_NAME}" --force
```

The `--force` flag is required for a monitor daemon. The orchestrator refuses the command without it.

Before it removes anything, cephadm checks the quorum that would remain. If the remaining monitors would not be a
majority, the command fails with `Removing mon.<name> would break mon quorum`. That check is in
`src/pybind/mgr/cephadm/services/cephadmservice.py`; do not work around it. When the check passes, cephadm runs
`mon rm` for the monitor and then stops and removes the daemon. It keeps the monitor keyring on the host.

### Step 2b — Package-based: remove from the monmap and stop

```bash
MON_NAME=mon-03
ceph mon ok-to-stop "$MON_NAME"
ssh ceph-mon-03 sudo systemctl stop "ceph-mon@${MON_NAME}"
ceph mon rm "$MON_NAME"
```

`ceph mon ok-to-stop` is a read-only check that the monitor can be stopped without reducing availability
(`src/mon/MonCommands.h`). It must succeed before the stop. The order then follows the upstream procedure: stop the
monitor, then remove it from the monmap. Do not run `mon rm` while the monitor is still running on its host.

`ceph mon remove` still works, but it is marked deprecated in `src/mon/MonCommands.h`. Use `ceph mon rm`.

Then remove the `[mon.<name>]` entry from `ceph.conf` on every host, and copy the file to the others.

### Step 3 — Check quorum

```bash
ceph quorum_status --format json-pretty | grep -E '"quorum_names"|"quorum_leader_name"'
ceph mon stat
```

The removed name must be absent from `quorum_names`.

### Step 4 — Archive the monitor data (after the stability window)

The monitor's data directory is the only copy of that monitor's store. Keep it for at least a week. The example below
is for a package-based host; cephadm paths are given after it.

```bash
MON_NAME=mon-03
ssh ceph-mon-03 sudo tar -czf "/root/mon-${MON_NAME}-retired.tgz" "/var/lib/ceph/mon/ceph-${MON_NAME}"
```

cephadm hosts keep the store under `/var/lib/ceph/<fsid>/mon.<name>` until removal. After `orch daemon rm`, cephadm moves
that data to `/var/lib/ceph/<fsid>/removed/` with a timestamp in the name, instead of deleting it. The orchestrator passes
only `--force` to `cephadm rm-daemon` (`src/pybind/mgr/cephadm/serve.py`), and `--force-delete-data` is what would delete it.
Archive the moved directory the same way. Deleting the
archived directory is destructive and is not included as a command here. Do it only after the archive is checked and the
change owner has agreed.

## 10. Expected output

Lab output (19.2.3), three MONs with `mon.c` stopped:

```text
$ ceph mon ok-to-rm c
safe to remove mon.c
$ ceph mon ok-to-rm b
Error EBUSY: removing mon.b would break quorum
$ ceph mon rm c
$ ceph mon stat
e4: 2 mons at {b=[v2:127.0.0.1:3331/0,v1:127.0.0.1:6731/0],lab1=[v2:127.0.0.1:3330/0,v1:127.0.0.1:6739/0]} removed_ranks: {2} disallowed_leaders: {}, election epoch 20, leader 0 lab1, quorum 0,1 lab1,b
$ ceph mon ok-to-stop b
Error EBUSY: not enough monitors would be available (lab1) after stopping mons [b]
```

The epoch increases with each monmap change. `quorum` lists the remaining members only.

## 11. Validation

```bash
ceph -s
ceph mon stat
ceph orch ps --daemon_type mon
ceph health detail
```

Expect the new monitor count, no `MON_DOWN` warning, and no `MON_*` warnings that were not present before.

## 12. Rollback

- **Before the daemon is removed:** nothing to undo. Keep the placement change and re-add the monitor later if needed.
- **After removal:** add the monitor back as a new daemon. cephadm: `ceph orch daemon add mon <host>:<ip>` (see
  [add hosts and services](../installation/add-hosts-and-services.md)). Package-based: follow the adding monitors procedure
  in the upstream manual. The old monitor's store cannot be merged back.
- **Quorum lost during the change:** stop removing monitors. Restart the stopped monitor if the host is reachable and go
  to [monitor quorum loss](../../runbooks/mon-quorum-loss.md).

## 13. Escalation

- Quorum drops below the majority of the new count: stop; do not remove a second monitor; open the quorum-loss runbook.
- A monitor refuses to join after restart because of clock skew: see [clock skew](../../runbooks/clock-skew.md).
- Any client reports `EACCES` or connection timeouts that continue after the change: check `mon_host` on the client.

## 14. Post-operation checks

- Update `mon_host` and the monitor list in `ceph.conf` and in Kubernetes secrets or Helm values that carry it.
- Confirm DNS names and firewall rules for the removed host are retired (see [ports and firewall](../../networking/ports-and-firewall.md)).
- Run [cluster-health.sh](../../../scripts/cluster-health.sh).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-mons/#removing-monitors>
- <https://docs.ceph.com/en/umbrella/cephadm/services/mon/>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/>
- <https://docs.ceph.com/en/umbrella/man/8/ceph/#mon>
