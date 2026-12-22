---
title: "Decommission a cluster"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Decommission a cluster

> **CRITICAL** — destroys the whole cluster and, with `--zap-osds`, all data in it. There is no undo.

## 1. Purpose

End the life of a cluster: move the data, prove nobody uses it, destroy it, and clean every host.

## 2. Scope

A complete cephadm cluster. For package-based clusters replace step 5 with [remove-legacy-ceph](remove-legacy-ceph.md)
on every host. Single hosts: [uninstall-host](uninstall-host.md).

## 3. Applicable versions

All. In 21.2, `rm-cluster --zap-osds` also erases raw OSD devices.

## 4. Deployment method

cephadm.

## 5. Prerequisites

- Written approval from the data owners, and a retention decision for backups.
- Data migrated, and checksums or object counts compared at the target.
- An inventory of clients: RBD, CephFS, S3, NFS, iSCSI, NVMe-oF, Kubernetes, backup, monitoring.
- A decision on media: reuse, certified erasure, or physical destruction.

## 6. Required privileges

`client.admin` and root on all hosts.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Unknown consumer | High on old clusters | Outage and data loss | Freeze period with I/O blocked, before anything is deleted |
| Wrong cluster | Low | Total loss of a live cluster | Compare the FSID on every host, out loud, with a second person |
| Data remains on disks | Medium | Confidentiality breach | Certified erasure; destroy failed disks |
| Mirror peer follows the deletion | Medium | Data also disappears at the target | Break RBD, CephFS and RGW replication first, on purpose |

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
ceph fsid
ceph -s
ceph df
ceph osd pool ls detail
ceph osd pool stats
ceph features
ceph fs status
ceph orch host ls
ceph orch ps
ceph nfs cluster ls
radosgw-admin bucket list | head
```

`ceph features` counts connected clients by feature release. Clients should be zero, apart from gateways and your own CLI.

## 9. Procedure

### Step 1 — Migrate and disconnect

Move each workload to its new storage. Stop replication so that the target becomes independent: promote RBD images,
break CephFS mirroring, and move the RGW zone out of the zonegroup ([remove-rgw-zone](remove-rgw-zone.md)).

### Step 2 — Freeze

Block all client I/O, but keep the cluster. This is the last step that is easy to undo:

```bash
ceph osd pause
ceph osd pool stats
```

`pause` stops reads and writes in the entire cluster. Leave it for the agreed time (two to four weeks is usual) and
treat each complaint as an unknown consumer. `ceph osd unpause` gives everything back.

### Step 3 — Save what has to outlive the cluster

```bash
FSID=$(ceph fsid)
umask 077
mkdir -p "/root/decommission-$FSID"
cd "/root/decommission-$FSID"
ceph report > report.json
ceph osd getcrushmap -o crushmap.bin
ceph orch ls --export > services.yaml
ceph orch host ls --format json-pretty > hosts.json
ceph config dump > config.txt
ceph osd tree > osd-tree.txt
```

These files are for the audit trail and contain no data keys. Store dm-crypt keys only if policy asks for them. They are
in the MON store: when the MONs are destroyed, encrypted OSDs become unreadable. That is useful as extra protection.

### Step 4 — Stop the orchestrator

```bash
ceph fsid
ceph mgr module disable cephadm
```

Otherwise cephadm recreates daemons while you delete them.

### Step 5 — Destroy, host by host

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The FSID printed by `ceph fsid` equals the FSID in the approval, and equals the FSID in `/etc/ceph/ceph.conf` on the host.
> - [ ] The freeze period is over with no open complaint.
> - [ ] The migrated data was verified at the target by its owner.
> - [ ] All replication to other clusters is broken.
> - [ ] `--zap-osds` is intended: it erases every OSD of this cluster on the host.

On **every** host. Start with the OSD hosts, end with the MON hosts:

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
hostname -f
cephadm ls --no-detail | grep '"fsid"' | sort | uniq -c
cephadm rm-cluster --force --zap-osds --fsid "$FSID"
```

Leave out `--zap-osds` if the disks go to certified erasure or destruction anyway, or if they are evidence.

With `cephadm-ansible`, the playbook `cephadm-purge-cluster.yml` runs steps 4 and 5 and removes the packages. It always
uses `--zap-osds`.

### Step 6 — Clean the hosts and the media

Follow steps 3 and 4 of [uninstall-host](uninstall-host.md#9-procedure) on each host. Then erase or destroy the media and
file the certificates.

## 10. Expected output

Illustrative output, per host:

```text
Deleting cluster with fsid: 11111111-2222-3333-4444-555555555555
```

After the MON hosts are done, `ceph -s` hangs or reports that no monitor can be reached.

## 11. Validation

On each host:

```bash
ls /var/lib/ceph 2>/dev/null
systemctl list-units --all 'ceph*'
lsblk -o NAME,SIZE,TYPE,FSTYPE
pvs | grep ceph || echo "no Ceph PVs"
```

No FSID directory, no units, no Ceph LVs.

## 12. Rollback

| After | Way back |
|---|---|
| Step 2 | `ceph osd unpause` |
| Step 4 | `ceph mgr module enable cephadm` |
| Step 5, some hosts | If quorum and enough OSDs remain, the cluster may still recover. Stop at once and assess |
| Step 5, all hosts, no zap | OSD devices are intact but the MON databases are gone. Rebuilding the MON store from OSDs is expert work with no guarantee |
| Step 5 with zap | None |

## 13. Escalation

Any doubt about the FSID, or one unexplained client, stops the procedure. If the wrong cluster was hit, stop all hosts
from going further and start [cluster outage](../../runbooks/cluster-outage.md).

## 14. Post-operation checks

- Remove DNS, load balancers, VLANs, firewall rules, monitoring, backup jobs, CSI secrets and StorageClasses.
- Revoke certificates, and remove the cluster's SSH key from all hosts.
- Destroy the material of step 3 when its retention ends. Close licences, support contracts and asset records.

## 15. Official references

- [cephadm operations: purging a cluster](https://docs.ceph.com/en/umbrella/cephadm/operations/)
- [Control commands: pause](https://docs.ceph.com/en/umbrella/rados/operations/control/)
- [cephadm-ansible](https://github.com/ceph/cephadm-ansible)
