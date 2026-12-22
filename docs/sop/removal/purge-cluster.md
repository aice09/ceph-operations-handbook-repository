---
title: "Purge a cluster"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Purge a cluster

> **CRITICAL** — this destroys the cluster: every monitor, manager, OSD and gateway daemon of one fsid on every host, the
> monitor stores that hold every pool and map, and (with `--zap-osds`) the OSD data on the disks. Nothing in this page can
> be undone. Use it only to retire a cluster for good, after the data is gone or safely elsewhere.

## 1. Purpose

Remove one cephadm cluster completely from its hosts, so that the hardware can be reused or decommissioned. This is the
end of a cluster's life, not a maintenance step. For a planned power-down, use `cephadm cluster-shutdown` (see
[host maintenance](../lifecycle/host-maintenance-mode.md) and the cluster-shutdown section of the operations guide), which
keeps the data.

## 2. Scope

This page covers a cephadm cluster on the hosts that are part of it. It does not cover:

- a single daemon or host: use [remove a host](remove-host.md) or [remove a monitor](remove-monitor.md);
- package-based clusters: no tested procedure is written here. Record that in the change request;
- Kubernetes clients of the cluster (ceph-csi, COSI, Rook). Those must be removed first; see [ceph-csi removal](../../kubernetes/ceph-csi/removal.md).

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/cephadm/cephadm.py` (`rm-cluster` with `--fsid`, `--force`, `--keep-logs`, `--zap-osds`;
`_rm_cluster`; `_zap_osds`; `command_rm_cluster` which refuses without `--force`) and `doc/cephadm/operations.rst`
("Purging a cluster").

`doc/man/8/cephadm.rst` lists `rm-cluster` with `--fsid` and `--force` only. The `--zap-osds` and `--keep-logs` flags exist
in the source but are missing from the man page. This handbook follows the source.

> **UNVERIFIED** — the flags of `cephadm rm-cluster` in Squid 19.2.x and Tentacle 20.2.x. Run `cephadm rm-cluster --help`
> on each host before the change; the flags must match the release installed there.

## 4. Deployment method

cephadm. Run on every host of the cluster, with the cephadm binary of the release that deployed it.

## 5. Prerequisites

- The cluster is confirmed to be the one to retire: `ceph fsid` on a monitor host equals the fsid in the change request.
- Every client is removed or repointed. No `rbd` mapping, CephFS mount, RGW endpoint or Kubernetes PV refers to it.
- Backups of all data that must survive are taken and restored in a test, or the owner has signed the deletion.
- The hosts' OSD disks are recorded, and the decision for each disk (wipe, reuse, destroy) is in the change record.
- The cephadm SSH key and any access credentials used for the cluster are listed for revocation.
- Two operators are present for the whole run.

## 6. Required privileges

Root on every host of the cluster, and `client.admin` to read the fsid before the run.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Purge of the wrong cluster on a shared host | Low | Loss of another cluster's daemons | Check the fsid on each host with `cephadm ls` and the directory names under `/var/lib/ceph` |
| A host was missed | Medium | Orphan daemons remain | Use the host list from `ceph orch host ls`, plus hosts known to have daemons |
| Client still uses the cluster | Medium | Outage for that client | Clients removed in prerequisites; verify before step 2 |
| OSD disks wiped by mistake | Medium | Loss of data on devices reused elsewhere | Use `--zap-osds` only with the disk list approved |
| Cephadm restarts a daemon while purging | Low | Partial state | Disable the cephadm mgr module before the purge |
| Backup is incomplete | Medium | Permanent loss | Check backup contents against the object and pool inventory |

## 8. Pre-operation health checks

```bash
ceph fsid
ceph orch host ls
ceph orch ls
ceph orch ps | wc -l
ceph osd tree
cephadm ls
```

Record the output in the change request. `cephadm ls` on each host must show the expected fsid.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph fsid` matches the fsid in the change request, and `cephadm ls` on each host shows that fsid.
> - [ ] The cluster is retired by a decision of the owner, recorded with its approval reference.
> - [ ] Every client was removed or repointed, and the owners confirmed it in writing.
> - [ ] Backups of data to keep are confirmed and restored in a test.
> - [ ] The OSD disk list per host is approved: wipe with `--zap-osds`, or keep untouched.
> - [ ] The list of hosts comes from `ceph orch host ls` and has been checked against `cephadm ls` on each host.
> - [ ] Credentials used by the cluster (cephadm SSH key, client keys, RGW keys) are listed for revocation.
> - [ ] The purge is run by one operator, with a second watching the output.
> - [ ] There is no rollback. The change record says so.

### Step 1 — Record the fsid and stop orchestration

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
ceph fsid
ceph mgr module disable cephadm
```

Disabling the cephadm manager module stops orchestration, so cephadm does not start new daemons while the purge runs.
Confirm the fsid printed by `ceph fsid` equals `FSID` before you continue.

### Step 2 — Purge each host

Run this on every host of the cluster, one host at a time:

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
cephadm rm-cluster --force --zap-osds --fsid "$FSID"
```

`--force` is required; the command refuses without it. `--zap-osds` zaps the OSD devices of this fsid on the host. Leave
the flag out to keep the disks untouched.

What the command does, in order, from `src/cephadm/cephadm.py`:

1. stops every cephadm daemon unit of the fsid, its sidecars, the cluster target and its slice;
2. if `--zap-osds` is given, zaps the LVM devices whose ceph-volume metadata names this fsid;
3. removes the unit files and the drop-in directories of the fsid;
4. removes `/var/lib/ceph/<fsid>` (the data directory: monitor stores, daemon data, configs);
5. removes the logs for the fsid unless `--keep-logs` was given;
6. removes the logrotate file for the fsid;
7. if no other fsid remains on the host, removes the shared `ceph.target` files and the cephadm logrotate file.
8. removes the `90-ceph-<fsid>-*.conf` sysctl files and the `/run/ceph/<fsid>` and `/var/run/ceph/<fsid>` directories.

What `rm-cluster` does **not** erase:

- **Disks**, unless `--zap-osds` is given. Even with it, only LVM volumes tagged with this fsid are zapped. Partitions,
  other LVM volumes, and devices of other clusters are left alone.
- **Logs**, when `--keep-logs` is given.
- **Client files in `/etc/ceph`**, when the host's `ceph.conf` does not carry this fsid. If it does, `rm-cluster` removes
  `ceph.conf`, `ceph.pub` and the keyring (`CEPH_DEFAULT_CONF`, `CEPH_DEFAULT_PUBKEY`, `CEPH_DEFAULT_KEYRING`) and
  `/etc/ceph/podman-auth.json`. If the fsid does not match, it leaves them and logs a warning. Check the fsid before the
  purge, because a host that is also a client of another cluster must keep its files.
- **Container images** and the cephadm binary or packages on the host.
- **Data outside the hosts**: backups, clients' local copies, Kubernetes PersistentVolumes, DNS names and firewall rules.
- **The cephadm SSH public key on other hosts.** `rm-cluster` runs on one host and does not reach the others.
  Remove the key from each host's `authorized_keys` by hand; this is not covered by the command.

### Step 3 — Confirm each host is clean

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
cephadm ls
ls /var/lib/ceph
```

`cephadm ls` must not list the fsid. `/var/lib/ceph` must not contain the fsid directory.

### Step 4 — Account for the disks

Record the device list before step 1, while the orchestrator still answers: `ceph orch device ls` lists the devices of each
host. After step 1 the orchestrator no longer works, so take the list from the change record. The disks that were not
zapped still hold their old LVM data and must be wiped or destroyed by the hardware owner under the approved method. That
is not part of this SOP.

## 10. Expected output

```text
Illustrative output of cephadm rm-cluster on one host
INFO: Deleting cluster with fsid: 5c5a50ae-272a-455d-99e9-32c6a013e694
INFO: Stopping ceph-5c5a50ae-272a-455d-99e9-32c6a013e694@mon.ceph-mon-01.service
INFO: Stopping ceph-5c5a50ae-272a-455d-99e9-32c6a013e694@osd.3.service
```

The text is shaped after the logging in `src/cephadm/cephadm.py`; exact messages vary by release.

## 11. Validation

```bash
cephadm ls
ls /var/lib/ceph
ls /var/log/ceph
systemctl list-units "ceph-*" --no-pager
```

Each host must show no unit, directory or log for the fsid. Disks that were not zapped still carry LVM tags and must be
recorded as "not wiped" in the change record.

## 12. Rollback

There is none. `rm-cluster` deletes the monitor stores and the data directories. A new cluster can be bootstrapped, but it
has a new fsid and none of the old data. Restoration means restoring backups into the new cluster.

## 13. Escalation

- `rm-cluster` fails on a host: note the error, do not retry blindly with different flags, and check whether the host has
  another fsid's daemons. Stop the run until the owner decides.
- A host that was not in the list shows daemons of the fsid: stop; add it to the plan; finish that host before any other.
- Any surprise about the fsid or the host list: stop the run at once.

## 14. Post-operation checks

- Revoke the credentials listed in the prerequisites, including the cephadm SSH key on each host.
- Remove the cluster from monitoring, the status pages, the inventory and the backup jobs.
- Remove the cluster's mon addresses from DNS, the firewall and any Kubernetes secrets that refer to it.
- Update the disk inventory with the wipe decision for each disk.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/operations/#purging-a-cluster>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/#cluster-wide-shutdown-and-startup>
- <https://docs.ceph.com/en/umbrella/man/8/cephadm/>
