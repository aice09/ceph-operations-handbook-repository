---
title: "Shut down or reboot one host"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Shut down or reboot one host

> **CAUTION** — stops all daemons of one host. PGs are degraded, and redundancy is reduced, until it returns.

## 1. Purpose

Take one host down for a reboot, firmware or hardware work, without rebalancing and without an outage.

## 2. Scope

One host. All hosts in turn: [rolling-maintenance](rolling-maintenance.md). For good: [remove-host](../removal/remove-host.md).

## 3. Applicable versions

| Behaviour | 19.2 | 20.2, 21.2 |
|---|---|---|
| `ceph orch host maintenance exit --force --offline`, for a host that never came back | Not available | Available |
| NVMe-oF gateways are disabled and enabled with the host | No (not in the 19.2.8 source) | Yes, in 20.2.6 and 21.2.2 |

## 4. Deployment method

Path A for cephadm, Path B for package-based clusters and for single-host clusters.

## 5. Prerequisites

- The window is shorter than the time you accept with reduced redundancy. If the host stays away for days, drain it instead.
- With failure domain `host`, `size 3` and `min_size 2`, one host may be down. A second failure then blocks I/O on some PGs.
- If the active MGR is here: fail it over first. If the only RGW is here: add another.

## 6. Required privileges

`client.admin`; root on the host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A second host fails meanwhile | Low | PGs below `min_size`: I/O stops | One failure domain at a time; keep it short |
| Host does not come back | Low | Longer degraded phase | BMC access; decide after an agreed time whether to let Ceph rebuild |
| Maintenance flag is forgotten | Medium | Daemons stay down after boot; OSDs are never marked `out` | Validation step |
| MON quorum becomes thin | Medium | With 3 MONs, one more loss stops the cluster | Check `ceph mon ok-to-stop` |

## 8. Pre-operation health checks

Pass every line of the [maintenance gate](README.md#maintenance-gate). `HEALTH_OK` alone is not enough.

```bash
HOST=ceph-osd-01
ceph orch ps "$HOST"
ceph orch host ok-to-stop "$HOST"
ceph osd ok-to-stop $(ceph osd ls-tree "$HOST")
ceph mgr stat
ceph pg stat
```

`ceph osd ok-to-stop` must get **all** OSDs of the host in one call. Each one alone can be fine while all together are not.

## 9. Procedure

### Step 1 — Move the active MGR away

```bash
ceph mgr stat
ceph mgr fail
```

Only if the active MGR runs on this host. Maintenance mode refuses to stop the active MGR, and `--force` does not change that.

### Path A — cephadm maintenance mode

```bash
HOST=ceph-osd-01
ceph orch host maintenance enter "$HOST"
ceph orch host ls
```

This checks `ok-to-stop` for every daemon, disables and stops `ceph-FSID.target` on the host, and sets `noout` for the
host's CRUSH bucket only. The cluster shows `HOST_IN_MAINTENANCE`.

- `--force` bypasses *warnings*, such as RGW without a load balancer. It does not bypass *alerts*.
- `--force --yes-i-really-mean-it` bypasses **all** checks and can break quorum or make data unavailable. Do not use it
  as a routine. It is also the only way on a single-host cluster, where the feature is otherwise "not supported"; there,
  Path B or a [full shutdown](cluster-shutdown.md) is clearer.
- It is refused while an upgrade is active or paused.

Then do the work:

```bash
systemctl reboot
```

Ceph does **not** start at boot, because the target is disabled. When the host answers again:

```bash
HOST=ceph-osd-01
ceph cephadm check-host "$HOST"
ceph orch host maintenance exit "$HOST"
```

### Path B — package-based, or without the orchestrator

```bash
HOST=ceph-osd-01
ceph osd set-group noout "$HOST"
```

On the host:

```bash
systemctl stop 'ceph*.service' 'ceph*.target'
systemctl reboot
```

The units are still enabled and start at boot. Afterwards:

```bash
HOST=ceph-osd-01
ceph osd tree down
ceph osd unset-group noout "$HOST"
```

`set-group` takes the CRUSH host name, normally the short host name.

## 10. Expected output

Illustrative output:

```text
Daemons for Ceph cluster 11111111-2222-3333-4444-555555555555 stopped on host ceph-osd-01. Host ceph-osd-01 moved to maintenance mode
```

While OSDs are down, degraded PGs are normal and nothing is rebuilt.

Lab output (19.2.3), one of three OSDs stopped with `noout` on it:

```text
[WRN] OSD_DOWN: 1 osds down
    osd.2 (root=default,host=vm) is down
[WRN] OSD_FLAGS: 1 OSDs or CRUSH {nodes, device-classes} have {NOUP,NODOWN,NOIN,NOOUT} flags set
    osd.2 has flags noout
[WRN] PG_DEGRADED: Degraded data redundancy: 2228/6684 objects degraded (33.333%), 128 pgs degraded
$ ceph osd ok-to-stop 1
Error EBUSY: unsafe to stop osd(s) at this time (244 PGs are or would become offline)
```

The last line is why only one failure domain may be down.

## 11. Validation

```bash
HOST=ceph-osd-01
ceph orch host ls
ceph orch ps "$HOST"
ceph osd tree down
ceph osd dump | grep -i noout || echo "no noout anywhere"
ceph mon stat
ceph pg stat
```

The host has an empty status, all daemons run, no flag is left, and all PGs are `active+clean` again.

## 12. Rollback

Leave maintenance mode without doing the work. If the host does not return:

1. While repair takes an hour or so, leave it in maintenance.
2. If it takes longer, clear the flag so that Ceph rebuilds: `ceph osd unset-group noout HOST`. The OSDs are then marked
   `out` after 10 minutes. Check free capacity first.
3. If it is lost, use the offline part of [remove-host](../removal/remove-host.md).

## 13. Escalation

If `maintenance exit` fails, read `ceph log last 100 info cephadm`. As a workaround run
`systemctl enable --now ceph-FSID.target` on the host, then try `exit` again. If PGs are inactive, go to
[inactive PGs](../../runbooks/inactive-pgs.md); if the host is dead, to [host failure](../../runbooks/host-failure.md).

## 14. Post-operation checks

Check link speed, bond state, MTU and time on the host, `ceph crash ls-new`, and slow operations over the next hour.

## 15. Official references

- [cephadm host management: maintenance mode](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [Troubleshooting OSDs: stopping without rebalancing](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Operating a cluster with systemd](https://docs.ceph.com/en/umbrella/rados/operations/operating/)
