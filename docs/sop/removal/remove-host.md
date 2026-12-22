---
title: "Remove a host"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Remove a host

> **CRITICAL** — a removed host loses every daemon on it. Draining a host moves all of its OSDs out of the cluster, one by
> one, and removing it from cephadm does not put back any monitor, OSD or RGW that was lost with it. A host that is offline
> and removed with `--offline --force` purges its OSDs immediately and can lose data.

## 1. Purpose

Retire a physical or virtual host from a cephadm cluster: drain its daemons, remove its OSDs through the normal safe
path, and take the host out of the orchestrator inventory.

## 2. Scope

This page covers a host that is online and can be drained, and a host that is permanently offline. It does not cover:

- a host that is only down for a while: use [host maintenance mode](../lifecycle/host-maintenance-mode.md);
- a single OSD: use [remove an OSD](remove-osd.md);
- a single monitor on a host that stays: use [remove a monitor](remove-monitor.md).

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/pybind/mgr/orchestrator/module.py` (`orch host drain`, `orch host rm`,
`orch host drain stop`), `src/pybind/mgr/cephadm/module.py` (`remove_host`, `drain_host`) and `doc/cephadm/host-management.rst`.

`--offline`, `--rm-crush-entry` and `--keep-conf-keyring` are present in the Umbrella source.
> **UNVERIFIED** — Squid and Tentacle signatures for these flags. Check `ceph orch host rm --help` on the target cluster.

Package-based clusters have no host inventory to remove. Remove the host's daemons with the procedures on
[remove a monitor](remove-monitor.md) and [remove an OSD](remove-osd.md), then stop the host's ceph units.

## 4. Deployment method

cephadm only. Commands in this page are `ceph orch`.

## 5. Prerequisites

- The host is not the last host with the `_admin` label, or another host has the label first. `ceph orch host rm`
  refuses to remove the last `_admin` host unless `--force` is given.
- `ceph orch host ok-to-stop <host>` succeeds for the host, or the failing items are understood and accepted in writing.
- Enough capacity remains for the host's data (see [capacity-report.sh](../../../scripts/capacity-report.sh)).
- Replacement hardware or capacity is planned where the host held a monitor or the only copy of a failure domain.
- Each service spec that places daemons on this host is updated; otherwise cephadm may try to place them back.

## 6. Required privileges

`client.admin` in `cephadm shell` on a host with the `_admin` label.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Draining moves a large amount of data | High | Slow clients | Drain in a quiet window; throttle with mClock |
| A monitor on the host was the last of its rank | Medium | Quorum loss | Add or move the monitor first ([remove a monitor](remove-monitor.md)) |
| `--offline --force` purges OSDs that still hold data | Medium | Data loss | Use only when the host will never return; check PG copies first |
| `--zap-osd-devices` erases a device that another OSD uses | Low | Data loss | Check device paths with `ceph orch device ls` |
| A service spec re-places daemons on the host | Medium | Daemons return to a host being removed | Remove the host from the spec before the host rm |
| The host is still in the CRUSH map | High | Empty bucket remains | Use `--rm-crush-entry` once all its OSDs are gone |

## 8. Pre-operation health checks

```bash
HOST=ceph-osd-07
ceph orch host ls
ceph orch ps "$HOST"
ceph orch host ok-to-stop "$HOST"
ceph osd tree
ceph pg stat
```

`ok-to-stop` must succeed, or every reported failure is in the change record with an owner. `HEALTH_OK` alone does not
authorise the removal.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph orch host ok-to-stop "$HOST"` succeeds, and its output is in the change record.
> - [ ] `ceph pg stat` shows `active+clean` for all PGs, or every non-clean PG is explained and accepted.
> - [ ] No monitor on this host is needed for quorum after the removal (`ceph quorum_status` checked).
> - [ ] `capacity-report.sh` shows the remaining OSDs can take the data of this host below the nearfull ratio.
> - [ ] A backup of every pool that has data on this host is confirmed and restorable.
> - [ ] The owners of every service on this host (RGW, NFS, ingress, dashboards) have been notified.
> - [ ] Service specs that list this host are updated, and the host is not in any `placement` list.
> - [ ] `--offline --force` is used only if the host will never return, and the purge is approved in writing.
> - [ ] The rollback is understood: an orchestrator drain can be stopped, but a removed host has to be re-added.

### Step 1 — Stop placement on the host and drain

```bash
HOST=ceph-osd-07
ceph orch host drain "$HOST"
```

Drain applies the `_no_schedule` and `_no_conf_keyring` labels, so cephadm places no new daemons there and removes
its managed `ceph.conf` and keyring. The orchestrator queues every OSD on the host for removal (see
[remove an OSD](remove-osd.md)).

Flags of `ceph orch host drain`, as defined in the orchestrator module:

| Flag | Effect |
|---|---|
| `--keep-conf-keyring` | Keep `ceph.conf` and the keyring on the host. Applies `_no_schedule` only. |
| `--zap-osd-devices` | Zap the devices of the OSDs being removed. Erases their data. |
| `--force` | Skips two refusals: the host is the last `_admin` host, and the host is named explicitly in a service spec. Do not use it to get past either. |

Drain refuses by default when the host is the last `_admin` host, or when a service spec lists the host explicitly; update
the spec first. Use `--zap-osd-devices` only when the devices must be reused. Erasure cannot be undone.

### Step 2 — Wait for the OSDs and daemons to leave

```bash
HOST=ceph-osd-07
ceph orch osd rm status
ceph orch ps "$HOST"
```

Wait until `ceph orch osd rm status` shows no OSD on this host and `ceph orch ps` lists no daemon on it.
A stuck drain is covered in [section 13](#13-escalation).

To stop the drain before it finishes, run `ceph orch host drain stop "$HOST"`. This command exists in the Umbrella
orchestrator module. Daemons already removed stay removed.

### Step 3 — Remove the host from the inventory

```bash
HOST=ceph-osd-07
ceph orch host rm "$HOST"
```

Without `--offline`, the command refuses while any daemon is still on the host. The refusal lists the daemons.

To also remove the host bucket from CRUSH, add `--rm-crush-entry`. The removal fails if OSDs still map to the host bucket,
and cephadm then keeps the host under its control.

```bash
HOST=ceph-osd-07
ceph orch host rm "$HOST" --rm-crush-entry
```

### Step 4 — Offline host (only if it will never return)

```bash
HOST=ceph-osd-07
ceph orch host rm "$HOST" --offline --force
```

For each OSD of the offline host, cephadm runs `osd purge-actual` and then `osd crush rm` for the host. The OSDs are not
drained first. This is the data-loss path. The `--offline` flag is refused for a host that is online, and it requires
`--force`.

A captured run on a disposable 19.2.3 cluster shows the CRUSH guard. A bucket that still holds OSDs is refused, and an empty one is removed:

Lab output (19.2.3):

```text
$ ceph osd crush rm vm
Error ENOTEMPTY: (39) Directory not empty
$ ceph osd crush rm oldhost
removed item id -5 name 'oldhost' from crush map
```

After the offline removal, update every service spec that still names the host.

### Step 5 — Clean up the host

On the host itself, stop the cluster target and remove the managed files:

```bash
HOST=ceph-osd-07
FSID=REPLACE_WITH_CLUSTER_FSID
ssh "$HOST" sudo systemctl disable --now "ceph-${FSID}.target"
```

`FSID` is the cluster fsid from `ceph fsid`; replace the placeholder before you run it. Removing the data directory is covered by
[purge a cluster](purge-cluster.md); for a single host, do not delete `/var/lib/ceph` without checking that no other
daemon of the cluster is on the host.

## 10. Expected output

```text
Illustrative output of ceph orch host drain ceph-osd-07
Scheduled to drain ceph-osd-07...
```

```text
Illustrative output of ceph orch host rm ceph-osd-07 with daemons still running
Error EINVAL: Not allowed to remove ceph-osd-07 from cluster. The following daemons are running in the host:
type                 id
-------------------- ---------------
osd                  7
crash                ceph-osd-07
Please run 'ceph orch host drain ceph-osd-07' to remove daemons from host
```

The second block is shaped after the refusal message in `src/pybind/mgr/cephadm/module.py`. Wording and spacing change
between releases.

## 11. Validation

```bash
HOST=ceph-osd-07
ceph orch host ls | grep -c "$HOST"        # expect 0
ceph osd tree | grep -c "$HOST"            # expect 0 unless the CRUSH bucket was kept on purpose
ceph -s
ceph pg stat
```

Monitor, MGR and OSD counts must match the plan. `ceph pg stat` must return to `active+clean`.

## 12. Rollback

- **During the drain:** `ceph orch host drain stop "$HOST"`. Then remove the labels the drain added:
  `ceph orch host label rm "$HOST" _no_schedule` and, unless `--keep-conf-keyring` was used,
  `ceph orch host label rm "$HOST" _no_conf_keyring`.
- **After the host is removed from the inventory:** `ceph orch host add "$HOST" <address>`, then reapply the specs.
  The OSDs removed during the drain are not restored. Add new OSDs with [add OSD](../osd/add-osd.md).
- **After `--offline --force`:** no rollback. The OSDs are purged; data must be rebuilt from other copies or restored
  from backup.
- **After `--zap-osd-devices`:** the device data is gone.

## 13. Escalation

- The drain does not finish in one scrub cycle, or `ceph orch osd rm status` shows an OSD stuck in `draining`: stop,
  check the OSD (see [OSD down](../../runbooks/osd-down.md)), and do not force the removal.
- Quorum is lost during the procedure: stop immediately and go to [monitor quorum loss](../../runbooks/mon-quorum-loss.md).
- Clients report errors that continue after the data has moved: stop and page the change owner.

## 14. Post-operation checks

- Confirm that no service spec still lists the host.
- Update inventory and rack records.
- Run [cluster-health.sh](../../../scripts/cluster-health.sh) and [osd-inventory.sh](../../../scripts/osd-inventory.sh).
- Record the change in the change request template.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/host-management/#removing-hosts>
- <https://docs.ceph.com/en/umbrella/cephadm/host-management/#removing-a-host-from-the-crush-map>
- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/#remove-an-osd>
- <https://docs.ceph.com/en/umbrella/mgr/orchestrator/>
