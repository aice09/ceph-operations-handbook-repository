---
title: "Shut down the whole cluster"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Shut down the whole cluster

> **CRITICAL** — stops all storage services. Every client loses its storage until the startup is complete.

## 1. Purpose

Stop a healthy cluster cleanly for planned work on power, cooling or the site, so that it starts again without recovery.

## 2. Scope

The whole cluster. One host: [rolling reboot](rolling-reboot.md). Getting back:
[cluster-startup](cluster-startup.md). Destroying: [purge-cluster](../removal/purge-cluster.md).

## 3. Applicable versions

| Series | Method |
|---|---|
| 21.2 | Path A, `cephadm cluster-shutdown`; Path B also works |
| 19.2, 20.2 | Path B. The `cluster-shutdown` command does not exist there |

## 4. Deployment method

Path A needs cephadm 21.2 on the admin host. Path B is for cephadm of any version, with the package-based unit names alongside.

## 5. Prerequisites

- An agreed window. Expect the shutdown to take longer than the clients' stopping time suggests.
- Out-of-band access (BMC) to every host, and a copy of this handbook that is **not** stored on this cluster.
- DNS, NTP, DHCP, authentication and the password store do not depend on this cluster, or a plan exists.
- Root SSH from the admin host to all hosts. Path A connects as `root@`, whatever user cephadm normally uses.
- Current backups, including `/etc/ceph` and the client configuration.

## 6. Required privileges

Root on all hosts and `client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A client still writes | Medium | Hung hosts, damaged guest file systems | Stop clients first and prove that I/O is zero |
| Shutdown while degraded | Low | If a disk does not come back, data may be lost | All PGs `active+clean`; do not use `--force` |
| Hosts do not start again | Medium for old disks | Reduced redundancy at startup | Spare disks on site; start in good time |
| Something needed for startup lives on this cluster | Medium | Deadlock | Check DNS, NTP, vault and VM hosts |
| Admin host is lost while down (Path A) | Low | State file and cached SSH key are lost | Path B start works without them |

## 8. Pre-operation health checks

Run the [pre-maintenance check](../../../scripts/pre-maintenance-check.sh) and confirm `ok-to-stop`, redundancy, capacity and clients. `HEALTH_OK` alone is not enough. For a full shutdown `ok-to-stop` does not apply; instead every PG must be clean and nobody may
be connected.

```bash
FSID=$(ceph fsid)
echo "$FSID"
ceph health detail
ceph pg stat
ceph osd pool stats
ceph fs status
ceph orch ps
ceph orch host ls
ceph orch upgrade status
ceph osd dump | grep '^flags'
```

Write down the FSID, host list and daemon placement on paper or outside this cluster.

## 9. Procedure

### Step 1 — Stop the clients

Stop virtual machines and scale down Kubernetes workloads. Unmount CephFS, unmap RBD, and stop S3 applications and
backup jobs. Unmounting matters: a host with a mounted CephFS or a mapped RBD can hang in its own shutdown when the
cluster is gone.

### Step 2 — Prove that they are gone

```bash
FS=cephfs
ceph osd pool stats
ceph tell "mds.$FS:0" session ls | grep -E '"(hostname|mount_point)"' || echo "no named CephFS client"
for IMG in $(rbd ls vms); do rbd status "vms/$IMG"; done
```

Some background I/O from MGR and RGW is normal. Repeat after a few minutes.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] All clients are stopped, and client I/O was near zero in two readings.
> - [ ] All PGs are `active+clean`, and no OSD, host or MON is down.
> - [ ] The FSID on the screen is the one in the change record.
> - [ ] Power-on, BMC access and startup staff are arranged.
> - [ ] This procedure is available while the cluster is off.

### Path A — 21.2: `cephadm cluster-shutdown`

Preview first, then run it on the host that has the `_admin` label:

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
cephadm cluster-shutdown --fsid "$FSID" --dry-run
cephadm cluster-shutdown --fsid "$FSID" --yes-i-really-mean-it
```

What it does, in order: checks health, caches the cephadm SSH key, pauses the orchestrator, sets `noout`, runs
`ceph fs fail` on each file system, stops `nvmeof`, `iscsi`, `nfs`, `smb`, `rgw` and `mds` daemons, writes the state
file, then disables and stops `ceph-FSID.target` on each host, the admin host last.

Points that are easy to miss, from the 21.2.2 source:

- It accepts only `HEALTH_OK` with all PGs `active+clean`. **Do not set `noout` yourself first**: that is a
  `HEALTH_WARN`, and the command refuses. Fix the warning; do not use `--force`, which the documentation calls dangerous.
- It stops whole hosts one after another, not daemon types. OSDs and MONs on shared hosts stop together. This is fine once
  clients and gateways are stopped.
- `ceph fs fail` does not flush the MDS journal; it is replayed at startup. If you prefer a clean journal, run step B2
  first. Then run `ceph fs set FS down false` after the start too, because `cluster-start` only sets `joinable`.
- The units are **disabled**. Powering the hosts on does not start Ceph. Use `cephadm cluster-start`.
- State file: `/var/lib/ceph/FSID/cluster-shutdown-state.json` on the admin host. The cached private key beside it,
  `.ssh_key`, gives access to all hosts. Protect that host while the cluster is down.

Then go to step 3.

### Path B — manual, all versions

#### B1. Freeze the orchestrator and set `noout`

```bash
ceph orch pause
ceph osd set noout
```

#### B2. Take CephFS down cleanly

```bash
FS=cephfs
ceph fs set "$FS" down true
ceph fs status "$FS"
```

Wait until no rank is listed. In the lab an almost empty file system took 20 seconds; a busy one takes longer. Repeat for each file system.

#### B3. Stop the gateways, then the MDSs

Set the host lists once, and use them in every following block:

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
GW_HOSTS="ceph-rgw-01 ceph-rgw-02"
MDS_HOSTS="ceph-mon-01 ceph-mon-02"
for H in $GW_HOSTS; do
  ssh "root@$H" "systemctl stop 'ceph-$FSID@nvmeof.*' 'ceph-$FSID@iscsi.*' 'ceph-$FSID@nfs.*' 'ceph-$FSID@smb.*' 'ceph-$FSID@rgw.*'"
done
for H in $MDS_HOSTS; do ssh "root@$H" "systemctl stop 'ceph-$FSID@mds.*'"; done
```

Package-based: `ceph-radosgw.target` and `ceph-mds.target`.

#### B4. Stop the OSDs

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
OSD_HOSTS="ceph-osd-01 ceph-osd-02 ceph-osd-03"
ceph pg stat
for H in $OSD_HOSTS; do ssh "root@$H" "systemctl stop 'ceph-$FSID@osd.*'"; done
ceph osd stat
```

Package-based: `systemctl stop ceph-osd.target`. `ceph osd stat` must show `0 up`.

#### B5. Stop the MGRs, then the MONs

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
MON_HOSTS="ceph-mon-01 ceph-mon-02 ceph-mon-03"
for H in $MON_HOSTS; do ssh "root@$H" "systemctl stop 'ceph-$FSID@mgr.*'"; done
for H in $MON_HOSTS; do ssh "root@$H" "systemctl stop 'ceph-$FSID@mon.*'"; done
```

From here `ceph` commands hang. That is expected. Stop what is left (monitoring, crash) with the whole target:

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
ALL_HOSTS="ceph-mon-01 ceph-mon-02 ceph-mon-03 ceph-osd-01 ceph-osd-02 ceph-osd-03"
for H in $ALL_HOSTS; do ssh "root@$H" "systemctl stop ceph-$FSID.target; systemctl list-units 'ceph*' --state=running"; done
```

Path B leaves the units enabled, so Ceph starts when the hosts boot. If hosts will be booted during the work without
starting Ceph, also run `systemctl disable ceph-FSID.target` on them, and enable it again before the startup.

### Step 3 — Power off

Hosts first (`systemctl poweroff`), then disk enclosures, then switches.

## 10. Expected output

Lab output (19.2.3), Path B order. CephFS after `down true`:

```text
$ ceph fs set lab down true
lab marked down.
$ ceph fs get lab
max_mds	0
up	{}
failed
```

Illustrative output of `ceph -s` with only the MON still running. PG states are old values, because no MGR is left to update them:

```text
$ ceph -s
            noout flag(s) set
            3 osds down
  services:
    mon: 1 daemons, quorum lab1 (age 4m)
    osd: 3 osds: 0 up (since 4s), 3 in (since 9m)
         flags noout
    pgs:     100.000% pgs not active
             135 stale+undersized+degraded+peered
             109 stale+undersized+peered
```

Path A ends with `CLUSTER SHUTDOWN COMPLETE` and the command for the restart.

> **UNVERIFIED** — Path A was checked against the 21.2.2 documentation and source, not run. Try `--dry-run`, and rehearse
> it on a test cluster first.

## 11. Validation

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
systemctl list-units "ceph-$FSID*" --state=running
cephadm cluster-status --fsid "$FSID"
```

No unit runs on any host. The second command exists on 21.2 only and must say `Cluster state: SHUTDOWN`.

## 12. Rollback

At any point, start again with [cluster-startup](cluster-startup.md). Before step B4 it is enough to undo B1 to B3: start
the gateway and MDS units, `ceph fs set FS down false`, `ceph osd unset noout`, `ceph orch resume`.

## 13. Escalation

- An OSD does not stop within a few minutes: read its journal. Do not power the host off yet.
- Path A stopped halfway: do not start it again with `--force`. Compare `cephadm cluster-status` with the real units on
  each host, then continue by hand with Path B.
- PGs become degraded before B4: something failed. Stop, and recover first.

## 14. Post-operation checks

Record the final `ceph -s`, the flags that you set, who holds the startup procedure, and the time of power-off. Keep
monitoring silenced for a limited time only, so that it wakes up again.

## 15. Official references

- [cephadm operations: cluster-wide shutdown and startup](https://docs.ceph.com/en/umbrella/cephadm/operations/)
- [Operating a cluster with systemd](https://docs.ceph.com/en/umbrella/rados/operations/operating/)
- [CephFS: taking the cluster down](https://docs.ceph.com/en/umbrella/cephfs/administration/)
- [OSD flags in health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
