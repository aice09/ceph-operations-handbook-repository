---
title: "Post-installation validation"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Post-installation validation

> **CAUTION** — the failure tests stop daemons on purpose, and the benchmark loads the cluster. Run this page **before** the cluster holds production data.

## 1. Purpose

Prove that a new cluster does what the plan says before clients use it: redundancy, speed, client access and recovery. `HEALTH_OK` alone does not show any of these. Record the result of every step.

## 2. Scope

A new cephadm cluster, after [bootstrap](cephadm-bootstrap.md), [adding hosts and services](add-hosts-and-services.md) and, where used, [adoption](adopt-legacy-cluster.md). It covers the test pool and the first client test. It does not cover the day-two checks, which are in [daily and weekly checks](../lifecycle/daily-weekly-checks.md).

## 3. Applicable versions

All three series. Commands were checked against the Umbrella 21.2.2 source tree. The `ceph daemon ... dump_osd_network` form is the one in the upstream monitoring documentation (`doc/rados/operations/monitoring.rst`).

## 4. Deployment method

cephadm. For package-based clusters, run the same checks with the same commands; the orchestrator lines in sections 9 and 10 do not apply.

## 5. Prerequisites

- Every host is in `ceph orch host ls` and every daemon is running (`ceph orch ps` shows no `error`).
- The test client is a **real** client of each kind you will offer (RBD, CephFS, RGW, Kubernetes), not the cluster node itself.
- A change record exists, and the operator knows which tests stop daemons.

## 6. Required privileges

`client.admin` on an admin host. Root on the hosts for the network and failure tests. Client access for the interface tests.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A failure test is run with the cluster already in use | Low | Client I/O errors | Run before production data arrives |
| A failure test leaves a daemon stopped | Medium | Reduced redundancy | Section 10 lists the restart for each test |
| The benchmark saturates the network | Medium | Slow management traffic | Run in a quiet window; use `-t` and `-b` as written |
| A test file is left behind | Low | Clutter | Remove the test pool in section 12 |

## 8. Pre-operation health checks

Run these before any test. Record the output.

```bash
ceph -s
ceph health detail
ceph versions
ceph quorum_status -f json-pretty | grep -A8 '"quorum_names"'
ceph mgr stat
ceph osd tree
ceph osd df tree
ceph pg stat
ceph orch host ls
ceph orch ps
```

Pass when:

| Check | Pass |
|---|---|
| Health | `HEALTH_OK`, or every warning explained |
| Versions | One version for all daemons |
| Monitors | All in quorum, odd number |
| Managers | One active, at least one standby |
| OSDs | All `up` and `in`, right host, rack and device class |
| PGs | All `active+clean` |
| Orchestrator | No host offline and no daemon in `error` |

## 9. Procedure

### Step 1 — Configuration

```bash
ceph config dump
ceph osd pool ls detail
ceph osd crush rule dump
ceph osd dump | grep -E '^osd\.' | head
ceph auth ls | grep -E '^(client|mgr|osd|mds)'
```

- Pools have the intended `size` and `min_size`. For replicated pools with three hosts, `size 3` and `min_size 2`.
- The failure domain in the CRUSH rule is `host` or larger, not `osd`. An `osd` domain is only right in a one-host lab.
- OSD addresses lie in the expected public and cluster networks.
- No test users are left over from the installation.

### Step 2 — Network and time

- The MTU, bond and throughput tests from [bonding, VLAN and MTU](../../networking/bonding-vlan-mtu.md) passed between all hosts.
- Heartbeat times show no outlier. On the active manager host, with its admin socket path replaced:

  ```bash
  ceph daemon /var/run/ceph/REPLACE_WITH_MGR_ASOK dump_osd_network 0
  ceph time-sync-status
  ```

### Step 3 — Data path

Use a pool made for the test.

```bash
POOL=validation
ceph osd pool create "$POOL" 32
ceph osd pool application enable "$POOL" validation
OBJ_IN=$(mktemp)
OBJ_OUT=$(mktemp)
head -c 4M /dev/urandom > "$OBJ_IN"
rados -p "$POOL" put obj1 "$OBJ_IN"
rados -p "$POOL" get obj1 "$OBJ_OUT"
cmp "$OBJ_IN" "$OBJ_OUT" && echo identical
ceph osd map "$POOL" obj1
rm -f "$OBJ_IN" "$OBJ_OUT"
```

The last command shows the acting OSDs. They must be on different hosts.

Then test each interface you will offer:

| Interface | Smallest useful test |
|---|---|
| RBD | Create an image, map it on a real client, write, unmap, map on another client, read |
| CephFS | Mount with a restricted user, write, read from a second client |
| RGW | Create a user, make a bucket, put and get an object through the virtual IP |
| Kubernetes | Create a PVC, write from a pod, delete the pod, read from a new one |

A test with the real clients matters because old kernels may be unable to authenticate. Check the key types first ([CephX key migration](../upgrades/cephx-key-migration.md)).

### Step 4 — Baseline performance

```bash
POOL=validation
rados bench -p "$POOL" 60 write -b 4M -t 16 --no-cleanup
rados bench -p "$POOL" 60 seq -t 16
rados bench -p "$POOL" 60 write -b 4K -t 64
rados -p "$POOL" cleanup
ceph osd perf
```

Keep the numbers. They are the reference when somebody later says the storage is slow. An OSD with much higher latency than its neighbours points to a bad drive or cable. Details are in [benchmarking](../../monitoring/benchmarking.md).

### Step 5 — Failure tests

While a client writes, run these one at a time. Wait for `active+clean` in between.

| Test | How (cephadm) | Pass |
|---|---|---|
| One OSD | `ceph orch daemon stop osd.0`, later `ceph orch daemon start osd.0` | Client I/O continues; PGs degraded, then clean |
| One host | `ceph orch host maintenance enter HOST`, later `ceph orch host maintenance exit HOST`; or reboot it | As above; quorum stays |
| Active MGR | `ceph mgr fail` | The standby takes over |
| Active MDS | `ceph mds fail cephfs:0` | A standby takes over; mounts recover |
| Virtual IP | Stop the keepalived daemon on its host | The IP moves; S3 works |
| Network link | Disable one bond member at the switch | No loss of service |

Stop if PGs become `inactive` or clients get errors: the redundancy is not what you planned. Also practise one disk replacement before production: [replace a failed disk](../osd/replace-failed-disk.md).

### Step 6 — Monitoring and alerts

- The dashboard opens and Grafana panels show data.
- All Prometheus targets are up.
- A test alert reaches a person: stop one OSD and wait for the message.

### Step 7 — Handover

- [ ] FSID, image digest, service specifications and network plan are documented.
- [ ] Admin keyring and monitor details are stored offline.
- [ ] The dashboard password is changed and personal accounts exist.
- [ ] The firewall is active on all hosts ([ports and firewall](../../networking/ports-and-firewall.md)).
- [ ] A backup plan exists for RBD, CephFS and RGW data. Replication is not a backup.
- [ ] On-call staff know the [runbooks](../../runbooks/README.md).

## 10. Expected output

Expected results, one per step:

| Step | Expected |
|---|---|
| 8 | The pass table in section 8 is complete |
| 9 | Pools and CRUSH rules match the plan; no `osd` failure domain |
| 9, Step 3 | `cmp` prints `identical`; `ceph osd map` lists OSDs on different hosts |
| 9, Step 4 | Numbers recorded; no OSD with latency far above its neighbours |
| 9, Step 5 | Each test passes its column; the cluster is `active+clean` before the next test |

Illustrative output of the data path check:

```text
identical
osdmap e42 pool 'validation' (3) object 'obj1' -> pg 3.5 (3.5) -> up ([7,2,11], p7) acting ([7,2,11], p7)
```

## 11. Validation

The validation is complete when every row of section 10 passed, the test pool is removed (section 12), and the handover checklist (section 9, Step 7) is signed by the operator and a second person.

## 12. Rollback

Nothing in this procedure changes the production configuration. To remove the test pool, use [remove a pool](../removal/remove-pool.md), which carries its own confirmations. Restart any daemon that a failure test left stopped (`ceph orch daemon start`, or `ceph orch host maintenance exit`), then check section 8 again.

## 13. Escalation

- PGs stay `inactive`, or a client gets I/O errors during a test: stop the test, and use [inactive PGs](../../runbooks/inactive-pgs.md).
- A daemon does not come back after a test: check `ceph orch ps` and the daemon's logs, and use [OSD down](../../runbooks/osd-down.md) or [CephFS and MDS issues](../../runbooks/cephfs-mds-issues.md).
- A bad drive or cable shows up in `ceph osd perf`: replace it before production.

## 14. Post-operation checks

- Keep the benchmark numbers and the section 8 output with the change record.
- Schedule the day-two checks in [daily and weekly checks](../lifecycle/daily-weekly-checks.md).
- Re-run section 8 after the first real maintenance window.

## 15. Official references

- [Monitoring a cluster](https://docs.ceph.com/en/umbrella/rados/operations/monitoring/)
- [Health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [cephadm operations](https://docs.ceph.com/en/umbrella/cephadm/operations/)
