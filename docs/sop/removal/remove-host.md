---
title: "Remove a host"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Remove a host

> **CRITICAL** — moves every daemon and all OSD data off a host. The offline variant purges OSDs without draining them.

## 1. Purpose

Retire a server from a cephadm cluster, or clean up after one that is lost for good.

## 2. Scope

Covers online drain and offline removal. To stop a host only for a while, use
[node shutdown and reboot](../lifecycle/node-shutdown-reboot.md). To clean the software off the server afterwards, use
[uninstall-host](uninstall-host.md).

## 3. Applicable versions

All. `ceph orch host drain stop` exists from 20.2; on 19.2 undo a drain by hand (section 12). In 21.2 a drain removes
OSDs whose daemon is in `error` state with force, so check those OSDs before you drain.

## 4. Deployment method

cephadm. For a package-based host, remove its daemons one by one ([OSD](remove-osd.md), [MON](remove-mon.md),
[MGR](remove-mgr.md)), then follow [remove-legacy-ceph](remove-legacy-ceph.md).

## 5. Prerequisites

- The remaining hosts satisfy the failure domain of every pool. With `size 3` and failure domain `host`, the cluster
  needs at least three OSD hosts **after** removal, and four to be able to heal afterwards. For erasure coding, count k+m hosts.
- Another host has the `_admin` label if this one has it.
- No service spec lists this host by name.
- MON count after removal stays at three or more, and odd.

## 6. Required privileges

`client.admin` on an admin host. Root on the target for cleanup.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Too few failure domains left | High on 3-host clusters | PGs stay undersized for ever; the drain never finishes | Count hosts per CRUSH rule first |
| Capacity runs out while draining | Medium | Backfill stops at 90 %, writes stop at 95 % | Check space with this host's OSDs excluded |
| Offline removal of the last copy | Low | Permanent data loss | All PGs `active+clean` without the host |
| Losing the only admin keyring | Low | No CLI access | Second `_admin` host |
| Service has no eligible host left | Medium | RGW, MDS, NFS or monitoring outage | Review `ceph orch ls` placements |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
HOST=ceph-osd-04
ceph orch host ls
ceph orch ps "$HOST"
ceph osd ls-tree "$HOST"
ceph osd df tree
ceph osd pool ls detail
ceph osd crush rule dump
ceph orch ls --export > services-before.yaml
grep -n "$HOST" services-before.yaml
```

The last command must print nothing except host entries. Clients that mount through this host (NFS, iSCSI, a
hard-coded MON or RGW address) must be moved to another endpoint first.

## 9. Procedure

### Step 1 — Move what the scheduler will not move well

```bash
HOST=ceph-osd-04
ceph mgr stat
ceph mgr fail
ceph orch host label add ceph-mon-02 _admin
```

Run `ceph mgr fail` only if the active MGR is on this host. Add `_admin` elsewhere only if this is the last one.

### Step 2 — Drain

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The host name is right, and the host is online (use step 5 if not).
> - [ ] The remaining hosts satisfy every CRUSH rule and have the capacity.
> - [ ] `--zap-osd-devices` is used only if the disks may be erased.
> - [ ] No other host is down, draining or in maintenance.

```bash
HOST=ceph-osd-04
ceph orch host drain "$HOST"
```

The host gets the labels `_no_schedule` and `_no_conf_keyring`. cephadm moves daemons away and queues every OSD for
removal, with the same semantics as `ceph orch osd rm`. Options: `--keep-conf-keyring` leaves `/etc/ceph` managed,
`--zap-osd-devices` erases the disks, `--force` skips the `_admin` and placement warnings.

### Step 3 — Wait

```bash
HOST=ceph-osd-04
ceph orch osd rm status
ceph orch ps "$HOST"
ceph pg stat
```

Continue only when no OSD of this host is queued, no daemon is listed, and all PGs are `active+clean`.

### Step 4 — Remove the host

```bash
HOST=ceph-osd-04
ceph orch host rm "$HOST" --rm-crush-entry
```

`--rm-crush-entry` deletes the empty host bucket. Without it the bucket stays with weight 0; remove it later with
`ceph osd crush rm`. Continue with [uninstall-host](uninstall-host.md).

### Step 5 — Offline host that will never return

`ceph orch host drain` cannot help here. Let the cluster heal first: the OSDs are marked `out` after
`mon_osd_down_out_interval` (10 minutes), unless a flag such as `noout` prevents it. Wait for full redundancy.

```bash
HOST=ceph-osd-04
ceph osd dump | grep '^flags'
ceph osd ls-tree "$HOST"
ceph osd safe-to-destroy $(ceph osd ls-tree "$HOST")
ceph pg stat
```

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The host is beyond repair. If its disks still work, moving them to another server is better.
> - [ ] Every OSD of the host passed `safe-to-destroy`, and all PGs are `active+clean`.
> - [ ] A MON on this host has been replaced, or quorum holds without it.

```bash
HOST=ceph-osd-04
ceph orch host rm "$HOST" --offline --force
```

This purges each OSD of the host **without any safety check** and removes the host from CRUSH. The documentation warns
that it can lose data. If the host was in maintenance mode when it died, first run (20.2 and later)
`ceph orch host maintenance exit HOST --offline --force`.

## 10. Expected output

Illustrative output:

```text
Scheduled to remove the following daemons from host 'ceph-osd-04'
type                 id
-------------------- ---------------
crash                ceph-osd-04
osd                  12
osd                  13
```

If daemons are still there, `ceph orch host rm` refuses and lists them. A CRUSH bucket that still holds OSDs refuses too.

Lab output (19.2.3):

```text
$ ceph osd crush rm vm
Error ENOTEMPTY: (39) Directory not empty
$ ceph osd crush rm oldhost
removed item id -5 name 'oldhost' from crush map
```

## 11. Validation

```bash
HOST=ceph-osd-04
ceph orch host ls
ceph osd tree
ceph orch ls
ceph mon stat
ceph health detail
```

The host is in neither list, every service runs its wanted number of daemons, and there is no `CEPHADM_STRAY_HOST`
or `CEPHADM_STRAY_DAEMON` warning.

## 12. Rollback

- **20.2 and later, while draining:** `ceph orch host drain stop HOST` removes both labels and stops the queued OSD removals.
- **19.2, while draining:** remove the labels `_no_schedule` and `_no_conf_keyring` with `ceph orch host label rm`, then
  run `ceph orch osd rm stop` with the queued IDs.
- **After removal:** add the host again. Its OSDs come back empty and data is backfilled.
- **After offline removal:** none. If the old disks turn out to be readable and data is missing, do not erase them; see
  [accidental OSD removal](../../runbooks/accidental-osd-removal.md).

## 13. Escalation

Escalate if the drain makes no progress for an hour with PGs in `active+remapped` (usually too few failure domains), if
any OSD reaches `backfillfull`, or if PGs are `inactive` or `unknown`. See [stuck PGs](../../runbooks/stuck-pgs.md).

## 14. Post-operation checks

- Update service placements, DNS, load balancers, `mon_host` lists of external clients, monitoring and the asset register.
- Clean the server with [uninstall-host](uninstall-host.md) before anyone plugs it in again: its daemons are gone, but
  LVs, `/var/lib/ceph` and the cluster's SSH key may remain.

## 15. Official references

- [cephadm host management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [cephadm OSD service](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [Monitor and OSD interaction](https://docs.ceph.com/en/umbrella/rados/configuration/mon-osd-interaction/)
