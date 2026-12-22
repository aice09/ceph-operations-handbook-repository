---
title: "Uninstall Ceph from a cephadm host"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Uninstall Ceph from a cephadm host

> **CRITICAL** — deletes all files of the cluster on one host. With the wrong option, or on the wrong host, it destroys daemons and data.

## 1. Purpose

Return a host that already left the cluster to a clean operating system.

## 2. Scope

One host after [remove-host](remove-host.md). The whole cluster is covered by [purge a cluster](purge-cluster.md),
hosts installed from packages by [remove-legacy-ceph](remove-legacy-ceph.md).

## 3. Applicable versions

All. In 21.2, `--zap-osds` also zaps raw (non-LVM) OSD devices (`src/cephadm/cephadm.py`, `_zap_osds`). On earlier versions check raw devices by hand.

> **UNVERIFIED** — behaviour of `--zap-osds` on releases before 21.2 was not checked against source.

## 4. Deployment method

cephadm with Podman or Docker.

## 5. Prerequisites

- `ceph orch host ls` no longer lists the host, and `ceph orch ps HOST` shows nothing.
- No other cluster uses the host. Check `cephadm ls` for more than one FSID.

## 6. Required privileges

Root on the host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Run on a host that is still a member | Low | All its daemons and its MON database are destroyed | Check membership and `cephadm ls` first |
| `--zap-osds` erases disks someone still needs | Medium | Permanent loss | Leave the option out unless the drain is proven complete |
| Archived MON or OSD directories are deleted | Certain | `removed/` is inside the FSID directory | Copy it away first if policy requires |

## 8. Pre-operation health checks

Run the [pre-maintenance check](../../../scripts/pre-maintenance-check.sh) first. From an admin host:

```bash
HOST=ceph-osd-04
ceph orch host ls
ceph orch ps "$HOST"
ceph osd tree
ceph pg stat
```

On the host to clean:

```bash
hostname -f
cephadm ls --no-detail
cephadm ceph-volume -- lvm list
ls /var/lib/ceph
grep fsid /etc/ceph/ceph.conf
```

## 9. Procedure

### Step 1 — Remove the cluster files

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `hostname -f` shows the host you mean to clean.
> - [ ] The host is not in `ceph orch host ls`, and `cephadm ls` lists no running daemon of the cluster.
> - [ ] All PGs of the cluster are `active+clean` without this host.
> - [ ] You have decided about the disks. Without `--zap-osds`, OSD data stays on them.

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
cephadm rm-cluster --force --fsid "$FSID"
```

Despite its name, the command affects only this host. It stops and disables the units, then deletes the unit files,
`/var/lib/ceph/FSID`, `/var/log/ceph/FSID` (keep it with `--keep-logs`), logrotate and sysctl files, and
`/etc/ceph/ceph.conf`, `ceph.pub` and `ceph.client.admin.keyring` if `ceph.conf` belongs to this FSID.

### Step 2 — Erase the disks, only if the data must go

Either add `--zap-osds` to step 1, or zap device by device, which is easier to check:

```bash
DEVICE=/dev/sdX
lsblk -o NAME,SIZE,SERIAL,TYPE,MOUNTPOINT "$DEVICE"
cephadm ceph-volume -- lvm zap --destroy "$DEVICE"
```

`--zap-osds` skips a device that also carries LVs of something else, and logs `Not zapping LVs (not implemented)`.
Remove those LVs by hand.

### Step 3 — Remove what rm-cluster leaves behind

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
ls -la /etc/ceph /var/lib/ceph /var/log/ceph
systemctl list-units --all 'ceph*'
ls /etc/systemd/system | grep ceph
pvs -o pv_name,vg_name | grep ceph
vgs | grep ceph
podman images | grep -i ceph
grep -n "ceph-$FSID" /root/.ssh/authorized_keys
```

Then delete only what you recognise: other files in `/etc/ceph`, stale `ceph-…` volume groups (`vgremove`), container
images, and the cluster's public key in `authorized_keys`. That key gives the cluster root access to the host.

### Step 4 — Remove the packages

```bash
cephadm rm-repo
dnf remove cephadm ceph-common
```

On Debian and Ubuntu use `apt-get purge cephadm ceph-common`. Keep `lvm2`, `chrony` and Podman if anything else needs them.

## 10. Expected output

Illustrative output:

```text
Deleting cluster with fsid: 11111111-2222-3333-4444-555555555555
```

Without `--force` the command refuses: `ERROR: must pass --force to proceed: this command may destroy precious data!`

## 11. Validation

```bash
systemctl list-units --all 'ceph*'
ls -d /etc/ceph /var/lib/ceph 2>/dev/null
lsblk
ss -tlnp | grep -E ':(3300|6789|68[0-9][0-9]|7[0-3][0-9][0-9])' || echo "no Ceph ports"
```

## 12. Rollback

None for deleted files. If the disks were not zapped and the host belongs back in the cluster, add the host again and
[activate or recreate the OSDs](../osd/recreate-osd.md). OSDs that were already purged cannot simply rejoin.

## 13. Escalation

If you ran it on an active member, treat it as an incident: do not repeat it elsewhere, check quorum with
[MON quorum loss](../../runbooks/mon-quorum-loss.md) and PG state with [inactive PGs](../../runbooks/inactive-pgs.md), and rebuild the host.

## 14. Post-operation checks

On the cluster: no stray host or daemon warnings. On the host: reboot once, and check that nothing of Ceph starts.

## 15. Official references

- [cephadm operations: purging a cluster](https://docs.ceph.com/en/umbrella/cephadm/operations/)
- [Host management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [cephadm(8)](https://docs.ceph.com/en/umbrella/man/8/cephadm/)
