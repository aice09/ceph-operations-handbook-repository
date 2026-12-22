---
title: "Start the whole cluster"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Start the whole cluster

> **CAUTION** — brings all services back. Clients must wait until PGs are active and gateways answer.

## 1. Purpose

Start a cluster that was shut down cleanly, and open it to clients only after it is proven healthy.

## 2. Scope

After [cluster-shutdown](cluster-shutdown.md). After an uncontrolled stop, begin with
[power-failure-recovery](power-failure-recovery.md).

## 3. Applicable versions

Path A for a 21.2 cluster that was stopped with `cephadm cluster-shutdown`. Path B for everything else, and as fallback.

## 4. Deployment method

cephadm; package-based unit names are given alongside.

## 5. Prerequisites

- Power, cooling and network are stable. Switches are up, and VLANs, bonds and MTU are as before.
- NTP works. MONs need clocks within 0.05 s of each other (`mon_clock_drift_allowed`).
- Clients stay off until step 6.

## 6. Required privileges

Root on all hosts and `client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| No MON quorum | Low | Nothing starts | Network and clocks first, then MONs |
| Disks failed while powered off | Medium | Degraded PGs | Keep `noout` until you know what is missing; spare disks ready |
| Clients start too early | High if automatic | Hung mounts, crash loops | Hold them back |
| A flag is forgotten | Medium | The next failure does not heal | Clear flags in step 5 and check |

## 8. Pre-operation health checks

`HEALTH_OK` cannot help here, because there is no cluster to ask yet. Check the foundations on every host:

```bash
chronyc tracking
ip -br link
ip -br addr
lsblk
systemctl --failed
df -h /var/lib/ceph
```

## 9. Procedure

### Step 1 — Order of power-on

Network, then disk enclosures, then MON hosts, then OSD hosts, then gateway hosts.

### Path A — 21.2

On the admin host, after all hosts are up:

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
cephadm cluster-status --fsid "$FSID"
cephadm cluster-start --fsid "$FSID" --dry-run
cephadm cluster-start --fsid "$FSID"
```

It enables and starts the target on the admin host first, then on up to five hosts in parallel (`--parallel`). It waits up to
120 s for the cluster and up to 300 s for clean PGs, removes `noout`, sets the file systems joinable, resumes the
orchestrator, and deletes the state file and the cached SSH key. Note: after the 300 s it **continues anyway** and removes
`noout`, even if hosts are missing. On a large cluster, or if hosts are known to be late, use Path B or set `noout` again
at once. Continue with step 6.

### Path B — manual

#### Step 2 — MONs and quorum

If the hosts booted with enabled units, Ceph is already starting, and you only check. Otherwise start the MONs first:

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
MON_HOSTS="ceph-mon-01 ceph-mon-02 ceph-mon-03"
for H in $MON_HOSTS; do ssh "root@$H" "systemctl start ceph-$FSID@mon.$H"; done
ceph mon stat
ceph time-sync-status
```

Package-based: `systemctl start ceph-mon.target`. Do not go on without quorum; go to
[MON quorum loss](../../runbooks/mon-quorum-loss.md) if it does not form.

#### Step 3 — Everything on the MON hosts, then the OSD hosts

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
MON_HOSTS="ceph-mon-01 ceph-mon-02 ceph-mon-03"
OSD_HOSTS="ceph-osd-01 ceph-osd-02 ceph-osd-03"
for H in $MON_HOSTS $OSD_HOSTS; do ssh "root@$H" "systemctl enable --now ceph-$FSID.target"; done
ceph mgr stat
ceph osd tree down
ceph pg stat
```

Start the target, not single OSD units: a wildcard with `systemctl start` matches only units that are already loaded.
Package-based: `ceph-mgr.target`, then `ceph-osd.target`.

#### Step 4 — Wait for the PGs

```bash
ceph osd stat
ceph pg stat
ceph health detail
```

All OSDs `up`, all PGs `active+clean`. PGs that are `down`, `peering` or `stale` in the first minutes are normal while
OSDs still join.

#### Step 5 — CephFS, gateways, flags, orchestrator

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
FS=cephfs
GW_HOSTS="ceph-rgw-01 ceph-rgw-02"
for H in $GW_HOSTS; do ssh "root@$H" "systemctl enable --now ceph-$FSID.target"; done
ceph fs set "$FS" down false
ceph fs set "$FS" joinable true
ceph fs status "$FS"
ceph osd unset noout
ceph orch resume
```

If OSDs are missing, decide first: leave `noout` set while someone works on them for a short time, or clear it so that Ceph rebuilds.

### Step 6 — Clients

Test one client of each kind, then let the others back in groups.

## 10. Expected output

Lab output (19.2.3), cluster with 3 OSDs. Directly after the OSDs started:

```text
    health: HEALTH_WARN
            noout flag(s) set
            Reduced data availability: 122 pgs inactive, 128 pgs down
    osd: 3 osds: 3 up (since 0.18955s), 3 in (since 10m)
             128 down
             67  active+undersized+degraded
             49  active+undersized
```

`down` PGs at this moment are waiting for the other OSDs. Less than a minute later:

```text
244 pgs: 244 active+clean; 96 MiB data, 440 MiB used, 30 GiB / 30 GiB avail
$ ceph fs set lab down false
lab marked up, max_mds = 1
$ ceph osd unset noout
noout is unset
$ ceph health detail
HEALTH_OK
```

> **UNVERIFIED** — `cephadm cluster-start` was checked in the 21.2.2 source and documentation, not run.

## 11. Validation

```bash
ceph -s
ceph osd dump | grep '^flags'
ceph osd tree down
ceph orch status
ceph orch ps
ceph fs status
ceph orch host ls
curl -sS -o /dev/null -w '%{http_code}\n' http://s3.example.com/
```

- The flags contain none of `noout`, `pauserd`, `pausewr`, `norecover`, `nobackfill`, `norebalance`, `noup`, `nodown`.
- `ceph orch status` does not report `Paused: Yes`. The pause survives a restart.
- `max_mds` has its old value again; `down false` restores it.
- A write and a read succeed over RBD, CephFS and S3.

## 12. Rollback

If power or network is unstable, stop the clients and shut down again. Repeated half starts are worse than waiting.

## 13. Escalation

- No quorum: [MON quorum loss](../../runbooks/mon-quorum-loss.md).
- OSDs do not start: [multiple OSD failures](../../runbooks/multiple-osd-failures.md). Do not zap or mark `lost`.
- PGs stay inactive after all OSDs are up: [inactive PGs](../../runbooks/inactive-pgs.md).

## 14. Post-operation checks

- After a day: `ceph crash ls-new`, SMART data and scrub results. Many disks fail at power-on.
- Remove monitoring silences. If Path A failed halfway, check that `/var/lib/ceph/FSID/.ssh_key` is gone.
- Write down the timings for the next window.

## 15. Official references

- [cephadm operations: starting the cluster](https://docs.ceph.com/en/umbrella/cephadm/operations/)
- [Operating a cluster with systemd](https://docs.ceph.com/en/umbrella/rados/operations/operating/)
- [Health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
