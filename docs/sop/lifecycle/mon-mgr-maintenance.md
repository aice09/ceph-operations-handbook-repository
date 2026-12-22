---
title: "MON and MGR maintenance"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# MON and MGR maintenance

> **CAUTION** — restarts control-plane daemons. One MON at a time is invisible to clients; losing quorum stops the cluster.

## 1. Purpose

Restart, compact or relocate monitors and managers without losing quorum or management.

## 2. Scope

Healthy quorum. Removal: [remove-mon](../removal/remove-mon.md), [remove-mgr](../removal/remove-mgr.md). Lost quorum:
[MON quorum loss](../../runbooks/mon-quorum-loss.md).

## 3. Applicable versions

All.

## 4. Deployment method

Orchestrator commands for cephadm; the package-based units are `ceph-mon@HOST` and `ceph-mgr@HOST`.

## 5. Prerequisites

Three or five MONs in quorum, two or more MGRs, synchronised clocks, and MON disks with free space of at least the size
of the MON database.

## 6. Required privileges

`client.admin`; root on the host for Path B.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Second MON fails during the restart | Low | With 3 MONs, quorum and all I/O are lost | One at a time; wait for quorum in between |
| MON cannot start again (disk full, corruption) | Low | Reduced tolerance | Check space first; redeploy a MON from the quorum |
| No active MGR | Low | No metrics or orchestrator; I/O goes on | Keep a standby |

## 8. Pre-operation health checks

Pass every line of the [maintenance gate](README.md#maintenance-gate). `HEALTH_OK` alone is not enough.

```bash
MON=ceph-mon-02
ceph mon stat
ceph mon ok-to-stop "$MON"
ceph time-sync-status
ceph mgr stat
ceph health detail | grep -E 'MON|MGR|CLOCK' || echo "no MON or MGR warnings"
```

Compare the quorum with the monmap in `ceph mon stat`. In the lab, `ceph health` still said `HEALTH_OK` eight seconds
after a MON was stopped.

## 9. Procedure

### MON restart, one at a time

Start with the peons and take the leader last, so that only one election is caused by a leader change.

```bash
MON=ceph-mon-02
ceph quorum_status --format json-pretty | grep quorum_leader_name
ceph mon ok-to-stop "$MON"
ceph orch daemon restart "mon.$MON"
ceph mon stat
```

Package-based, on the host:

```bash
systemctl restart "ceph-mon@$(hostname -s)"
```

Continue with the next MON only when all are in quorum again, for some minutes.

### MON database compaction

Only when `MON_DISK_BIG` or `MON_DISK_LOW` is reported. First find the cause: while PGs are not clean, the MONs keep old
maps, and the database shrinks by itself after recovery.

```bash
MON=ceph-mon-02
ceph tell "mon.$MON" compact
```

The MON may drop out of quorum while it compacts. One at a time.

### Replace a broken MON

If one MON has a damaged disk but quorum exists, do not repair its database. Remove it and deploy a new one, which
synchronises from the others: [remove-mon](../removal/remove-mon.md).

### MGR failover and restart

```bash
ceph mgr fail
sleep 15
ceph mgr stat
ceph mgr services
```

After that restart the old MGR, now a standby:

```bash
MGR=ceph-mon-01.abcdef
ceph orch daemon restart "mgr.$MGR"
```

`ceph mgr fail` is also the first remedy when `ceph orch` commands hang or the dashboard shows stale values.

## 10. Expected output

Lab output (19.2.3), three MONs:

```text
$ ceph mon ok-to-stop b
quorum should be preserved (c,lab1) after stopping [b]
$ ceph mon ok-to-stop b c
Error EBUSY: not enough monitors would be available (lab1) after stopping mons [b,c]
```

With one MON already down, the same check refuses the second:

```text
$ ceph mon ok-to-stop b
Error EBUSY: not enough monitors would be available () after stopping mons [b]
```

## 11. Validation

```bash
ceph mon stat
ceph mgr stat
ceph orch status
ceph health detail
```

All MONs are in quorum, the election epoch is stable, one MGR is active and one stands by.

## 12. Rollback

A restart has nothing to roll back. If a MON does not rejoin after a configuration change, revert the change with
`ceph config rm mon OPTION` or in the local `ceph.conf`, and restart it.

## 13. Escalation

A growing election epoch means flapping: check clocks and the network ([network failure](network-failure-recovery.md)).
If `ceph` commands hang, quorum is lost.

## 14. Post-operation checks

Check the MON database size (`du -sh` of its `store.db`), dashboard login, and Prometheus targets.

## 15. Official references

- [Troubleshooting monitors](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/)
- [Health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [ceph-mgr administrator's guide](https://docs.ceph.com/en/umbrella/mgr/administrator/)
- [cephadm operations](https://docs.ceph.com/en/umbrella/cephadm/operations/)
