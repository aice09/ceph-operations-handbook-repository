---
title: "Post-installation validation"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Post-installation validation

> **CAUTION** — the failure tests stop daemons on purpose, and the benchmark loads the cluster. Run this page **before** the cluster holds production data.

`HEALTH_OK` alone does not make a cluster ready. It says nothing about redundancy, speed or your ability to recover. Record the result of every step.

## 1. State

```bash
ceph -s
ceph health detail
ceph versions
ceph quorum_status -f json-pretty | grep -A8 '"quorum_names"'
ceph mgr stat
ceph osd tree
ceph osd df tree
ceph pg stat
```

| Check | Pass |
|---|---|
| Health | `HEALTH_OK`, or every warning explained |
| Versions | One version for all daemons |
| Monitors | All in quorum, odd number |
| Managers | One active, at least one standby |
| OSDs | All `up` and `in`, right host, rack and device class |
| PGs | All `active+clean` |

With cephadm, also run `ceph orch host ls` and `ceph orch ps`: no host offline and no daemon in `error`.

## 2. Configuration

```bash
ceph config dump
ceph osd pool ls detail
ceph osd crush rule dump
ceph osd dump | grep -E '^osd\.' | head
ceph auth ls | grep -E '^(client|mgr|osd|mds)'
```

- Pools: `size 3`, `min_size 2`, and the intended CRUSH rule.
- The failure domain in the rule is `host` or larger, not `osd` (only right in a one-host lab).
- OSD addresses lie in the expected public and cluster networks.
- No forgotten test users.

## 3. Network and time

- MTU, bond and throughput tests of [bonding-vlan-mtu.md](../../networking/bonding-vlan-mtu.md) passed between all hosts.
- Heartbeat times show no outlier:

  ```bash
  ceph tell mgr dump_osd_network 0 | grep -A12 '"average"' | head -40
  ceph time-sync-status
  ```

## 4. Data path

Use a pool made for the test.

```bash
POOL=validation
ceph osd pool create "$POOL" 32
ceph osd pool application enable "$POOL" validation
head -c 4M /dev/urandom > /tmp/obj.in
rados -p "$POOL" put obj1 /tmp/obj.in
rados -p "$POOL" get obj1 /tmp/obj.out
cmp /tmp/obj.in /tmp/obj.out && echo identical
ceph osd map "$POOL" obj1
```

The last command shows the acting OSDs. They must be on different hosts.

Then test each interface you will offer:

| Interface | Smallest useful test |
|---|---|
| RBD | Create an image, map it on a **real client**, write, unmap, map elsewhere, read |
| CephFS | Mount with a restricted user, write, read from a second client |
| RGW | Create a user, make a bucket, put and get an object through the virtual IP |
| Kubernetes | Create a PVC, write from a pod, delete the pod, read from a new one |

A test with the real clients matters because old kernels may be unable to authenticate ([CephX](cephadm-bootstrap.md#cephx-key-type-on-new-clusters)).

## 5. Baseline performance

```bash
POOL=validation
rados bench -p "$POOL" 60 write -b 4M -t 16 --no-cleanup
rados bench -p "$POOL" 60 seq -t 16
rados bench -p "$POOL" 60 write -b 4K -t 64
rados -p "$POOL" cleanup
ceph osd perf
```

Keep the numbers. They are the reference when somebody later says that the storage is slow. An OSD with much higher latency than its neighbours is a bad drive or cable: replace it now. Details: [benchmarking](../../monitoring/benchmarking.md).

## 6. Failure tests

While a client writes, do the following one at a time. Wait for `active+clean` in between.

| Test | How (cephadm) | Pass |
|---|---|---|
| One OSD | `ceph orch daemon stop osd.0`, later `start` | Client I/O continues; PGs degraded, then clean |
| One host | `ceph orch host maintenance enter ceph-node-05`, later `exit`; or reboot it | As above; quorum stays |
| Active MGR | `ceph mgr fail` | The standby takes over |
| Active MDS | `ceph mds fail cephfs:0` | A standby takes over; mounts recover |
| Virtual IP | Stop the keepalived daemon on its host | The IP moves; S3 works |
| Network link | Disable one bond member at the switch | No loss of service |

Stop if PGs become `inactive` or clients get errors: the redundancy is not what you planned.

Also practise once before production: [replace a disk](../osd/replace-disk.md).

## 7. Monitoring and alerts

- The dashboard opens and Grafana panels show data.
- All Prometheus targets are up.
- A test alert reaches a person: stop one OSD and wait for the message.

## 8. Handover

- [ ] FSID, image digest, specifications and network plan documented.
- [ ] Admin keyring and monitor details stored offline.
- [ ] Dashboard password changed, personal accounts created.
- [ ] Firewall active on all hosts.
- [ ] Backup plan for RBD, CephFS and RGW data. Replication is not a backup.
- [ ] On-call staff know the [runbooks](../../runbooks/README.md).

Remove the test pool with [remove-rbd-pool](../removal/remove-rbd-pool.md), which has the needed confirmations.

## Official references

- [Monitoring a cluster](https://docs.ceph.com/en/umbrella/rados/operations/monitoring/)
- [Health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [cephadm operations](https://docs.ceph.com/en/umbrella/cephadm/operations/)
