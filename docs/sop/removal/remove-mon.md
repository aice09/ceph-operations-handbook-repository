---
title: "Remove a MON"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Remove a MON

> **CRITICAL** — shrinks the monitor quorum. One removal too many stops the whole cluster.

## 1. Purpose

Remove a monitor, or replace one, without losing quorum.

## 2. Scope

Healthy quorum only. If quorum is lost, use [MON quorum loss](../../runbooks/mon-quorum-loss.md). Restarting or
compacting a MON is in [MON and MGR maintenance](../lifecycle/mon-mgr-maintenance.md).

## 3. Applicable versions

All. The command is `ceph mon rm`; `ceph mon remove` is a deprecated alias.

## 4. Deployment method

Path A for cephadm, Path B for package-based clusters.

## 5. Prerequisites

- When replacing, add the new MON **first** and wait until it is in quorum.
- Know which clients have this MON's address in `mon_host`, `/etc/fstab`, libvirt secrets or CSI configuration.
- In a stretch cluster, do not remove the tiebreaker with this page; replace it as the stretch-mode documentation describes.

## 6. Required privileges

`client.admin`; root on the MON host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Quorum loss | Low with `ok-to-rm` | All client I/O and all management stop | Check `ok-to-rm`; one MON at a time |
| An even or too small MON count | Medium | No tolerance for the next failure | Go back to three or five |
| Clients know only the removed address | Medium | New mounts fail; running ones continue | Update `mon_host` first |
| cephadm redeploys the MON | High if the spec is unchanged | The removal is undone | Change the placement, not the daemon |

Quorum needs a strict majority of the MONs **in the monmap**, whether they run or not:

| MONs in map | Needed | Failures tolerated |
|---|---|---|
| 5 | 3 | 2 |
| 4 | 3 | 1 |
| 3 | 2 | 1 |
| 2 | 2 | 0 |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
MON=ceph-mon-03
ceph mon stat
ceph quorum_status --format json-pretty
ceph mon ok-to-rm "$MON"
ceph mon ok-to-stop "$MON"
ceph time-sync-status
```

Compare the quorum list with the monmap yourself. In the lab, `ceph health` still said `HEALTH_OK` eight seconds after
a MON had stopped.

## 9. Procedure

### Path A — cephadm

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph mon ok-to-rm` reports the removal safe, and every other MON is in quorum right now.
> - [ ] At least three MONs remain, or the change record accepts the reduced tolerance.
> - [ ] Clients have the addresses of the remaining MONs.

Change the placement. cephadm removes the surplus MON, after its own quorum check:

```bash
ceph orch ls mon --export > mon-spec-before.yaml
ceph orch apply mon --placement="ceph-mon-01,ceph-mon-02,ceph-mon-04" --dry-run
ceph orch apply mon --placement="ceph-mon-01,ceph-mon-02,ceph-mon-04"
```

`ceph orch daemon rm mon.ceph-mon-03 --force` also works, but cephadm recreates the MON unless the service is unmanaged
or the host no longer matches.

### Path B — package-based

On the MON host:

```bash
systemctl disable --now "ceph-mon@$(hostname -s)"
```

From an admin host, straight afterwards:

```bash
MON=ceph-mon-03
ceph mon ok-to-rm "$MON"
ceph mon rm "$MON"
```

Remove the MON from `mon_host` and `mon_initial_members` in every `ceph.conf`.

### Cleanup

Keep the MON database until the remaining quorum has been stable for some days. It is a last resort if other databases
are lost. cephadm moves it to `/var/lib/ceph/FSID/removed/`; a package-based MON leaves it in `/var/lib/ceph/mon/`.
It contains all CephX keys, so protect it and shred it later.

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

`ceph mon rm` prints nothing on success. `ok-to-rm` can pass where `ok-to-stop` fails: with two MONs you may remove one
(one of one is a majority), but you may not stop one. The last MON cannot be removed:
`Error EINVAL: error: refusing removal of last monitor lab1`.

## 11. Validation

```bash
ceph mon dump
ceph quorum_status --format json-pretty
ceph orch ps --daemon-type mon
ceph config generate-minimal-conf
```

Every MON in the monmap is in `quorum_names`, and the generated `mon_host` lists only live addresses.

## 12. Rollback

Re-apply `mon-spec-before.yaml`, or deploy a new MON. It synchronises from the quorum. Do not start the old daemon with
its old database: it is no longer in the monmap.

## 13. Escalation

If commands hang after the removal, quorum is gone. Go straight to [MON quorum loss](../../runbooks/mon-quorum-loss.md) and
do not remove or restart any other MON.

## 14. Post-operation checks

- Distribute the new minimal `ceph.conf` to clients that cephadm does not manage.
- Update CSI, OpenStack and libvirt MON lists, and firewall rules for ports 3300 and 6789.

## 15. Official references

- [Adding and removing monitors](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-mons/)
- [cephadm MON service](https://docs.ceph.com/en/umbrella/cephadm/services/mon/)
- [Stretch mode](https://docs.ceph.com/en/umbrella/rados/operations/stretch-mode/)
