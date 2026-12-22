---
title: "Remove package-based (legacy) Ceph"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "package-based"
verified: "2026-12-23"
---

# Remove package-based (legacy) Ceph

> **CRITICAL** — removes Ceph installed from packages, or leftovers from ceph-deploy, ceph-ansible or an adopted cluster.

## 1. Purpose

Remove daemons, units, files, LVM volumes and packages that cephadm does not manage.

## 2. Scope

Hosts installed with packages, `ceph-deploy` or `ceph-ansible`, and leftovers after
[adoption to cephadm](../installation/adopt-legacy-cluster.md).

## 3. Applicable versions

Written for 19.2 to 21.2 packages. Older releases use the same unit and directory names since systemd support arrived.

> **UNVERIFIED** — the `ceph-volume` flags on this page, the claim about older releases, and the `ceph-volume` source were not
> in the 21.2.2 source tree checked for this handbook. Confirm each with `ceph-volume lvm zap --help` on the host.

## 4. Deployment method

Package-based. For cephadm hosts use [uninstall-host](uninstall-host.md).

## 5. Prerequisites

- The daemons on this host have left the cluster ([OSD](remove-osd.md), [MON](remove-monitor.md), [MGR](remove-manager-or-service.md),
  [MDS](remove-mds.md), [RGW](remove-rgw.md)), **or** the entire cluster is being destroyed.
- On an adopted host, cephadm units (`ceph-FSID@…`) run beside legacy leftovers. Do not match both with one wildcard.

## 6. Required privileges

Root on each host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A wildcard also hits cephadm daemons | High on adopted hosts | Outage | Name the legacy targets explicitly |
| Package removal breaks dependants | Medium | Hypervisors lose `librbd`, for example | Read the transaction before you confirm |
| MON database deleted while still needed | Low | Loss of cluster maps and keys | Archive it first |

## 8. Pre-operation health checks

Run the [pre-maintenance check](../../../scripts/pre-maintenance-check.sh) first.

```bash
systemctl list-units --all 'ceph*'
systemctl list-unit-files 'ceph*' | grep enabled
ls /var/lib/ceph /var/lib/ceph/osd /var/lib/ceph/mon 2>/dev/null
ceph-volume lvm list
rpm -qa | grep -iE 'ceph|rados|rbd' || dpkg -l | grep -iE 'ceph|rados|rbd'
```

`ceph-ID@…` units with an FSID belong to cephadm. `ceph-osd@12` units belong to packages.

## 9. Procedure

### Step 1 — Stop and disable the legacy units

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The host has no daemon that the cluster still needs, or the whole cluster is being destroyed.
> - [ ] On an adopted host: `cephadm ls` shows no daemon with style `legacy` that is still in use.
> - [ ] MON databases and keyrings are archived if anyone may need them.
> - [ ] For every OSD device, you have decided to keep or erase it.

```bash
systemctl stop ceph-radosgw.target ceph-mds.target ceph-osd.target ceph-mgr.target ceph-mon.target
systemctl disable ceph-radosgw.target ceph-mds.target ceph-osd.target ceph-mgr.target ceph-mon.target
```

On hosts that never ran cephadm also stop and disable `ceph.target`. On adopted hosts leave it: cephadm uses it.

### Step 2 — Release the OSD devices

```bash
OSD_ID=12
umount "/var/lib/ceph/osd/ceph-$OSD_ID"
systemctl disable "ceph-osd@$OSD_ID"
systemctl list-unit-files 'ceph-volume@*'
```

Disable each listed `ceph-volume@lvm-…` unit. Otherwise it tries to activate the OSD at every boot. To erase the data:

```bash
OSD_ID=12
ceph-volume lvm zap --destroy --osd-id "$OSD_ID"
```

### Step 3 — Remove packages

```bash
dnf remove ceph ceph-base ceph-common ceph-mon ceph-mgr ceph-osd ceph-mds ceph-radosgw ceph-volume
```

On Debian and Ubuntu:

```bash
apt-get purge ceph ceph-base ceph-common ceph-mon ceph-mgr ceph-osd ceph-mds radosgw ceph-volume
```

Read the list of extra packages before you answer. Libraries (`librados2`, `librbd1`) are used by QEMU and Samba;
leave them on hypervisors. On adopted hosts keep `ceph-common` and `cephadm` if you use the CLI there.

### Step 4 — Remove files

Only when no Ceph of any kind remains on the host:

```bash
tar -czf /root/ceph-leftovers.tgz /etc/ceph /var/lib/ceph/mon /var/lib/ceph/bootstrap-osd
rm -rf /etc/ceph /var/lib/ceph /var/log/ceph /run/ceph
rm -f /etc/yum.repos.d/ceph.repo /etc/apt/sources.list.d/ceph.list
systemctl daemon-reload
systemctl reset-failed
```

The archive contains secret keys. Store it encrypted, or skip it. Also look for `/etc/sysctl.d` and
`/etc/security/limits.d` entries, udev rules, firewall services, and the `ceph-deploy` working directory with its keyrings.

### Automation

The `ceph-ansible` repository has `purge-cluster.yml` (**UNVERIFIED**: not in the sources checked for this handbook), which removes packages, configuration **and all data** on every
host of the inventory. Use it only for a complete decommission, and read it first.

## 10. Expected output

Illustrative output:

```text
UNIT LOAD ACTIVE SUB DESCRIPTION
0 loaded units listed.
```

## 11. Validation

```bash
systemctl list-units --all 'ceph*'
command -v ceph ceph-osd ceph-mon || echo "no Ceph binaries"
lsblk -o NAME,TYPE,FSTYPE
getent passwd ceph
```

The `ceph` system user (UID 167 on RPM systems, 64045 on Debian; **UNVERIFIED** against the packages) may stay. Removing it leaves files without an owner.

## 12. Rollback

Reinstall the packages and restore `/etc/ceph` and the keyrings from the archive. OSDs that were not zapped can be
started again with `ceph-volume lvm activate --all`, if the cluster still knows them. Zapped OSDs are gone.

## 13. Escalation

If a wildcard stopped cephadm daemons on an adopted host, start them with `systemctl start ceph.target`, and check
`ceph orch ps` before you go on.

## 14. Post-operation checks

Reboot the host and check that no unit fails. `ceph health detail` must show no `CEPHADM_STRAY_DAEMON`.

## 15. Official references

- [Operating a cluster with systemd](https://docs.ceph.com/en/umbrella/rados/operations/operating/)
- [ceph-volume lvm zap](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/zap/)
- [Converting an existing cluster to cephadm](https://docs.ceph.com/en/umbrella/cephadm/adoption/)
- [ceph-ansible purge-cluster.yml](https://github.com/ceph/ceph-ansible/blob/main/infrastructure-playbooks/purge-cluster.yml)
