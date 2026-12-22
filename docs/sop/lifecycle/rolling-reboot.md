---
title: "Rolling reboot of cluster hosts"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Rolling reboot of cluster hosts

> **CAUTION** — each reboot stops every daemon on the host and marks its PGs degraded. Done one host at a time, with
> `noout` scoped to that host, the data stays in place. Done two hosts at a time, or with a cluster-wide `noout`, it can
> leave data unavailable or leave the flag set for weeks.

## 1. Purpose

Reboot every host of a cluster for a kernel, firmware or BIOS change, one at a time, without moving data and without
leaving a cluster-wide flag behind.

## 2. Scope

This page covers the reboot loop: choosing the next host, scoping `noout`, rebooting, and clearing the flag. It covers:

- cephadm clusters, where the per-host maintenance command does the scoping (see
  [host maintenance mode](host-maintenance-mode.md));
- package-based clusters, where the same flags are set by hand.

It does not cover upgrades of Ceph itself; see the [upgrade](../upgrades/README.md) section.

## 3. Applicable versions

Verified against Umbrella 21.2.2: `doc/rados/troubleshooting/troubleshooting-osd.rst` (scoped `noout` with `add-noout`,
`rm-noout`, `set-group`, `unset-group`), `doc/rados/operations/health-checks.rst` (`osd set-group` accepts only
`noup`, `nodown`, `noin`, `noout`), and `src/mon/MonCommands.h` (`osd set-group`, `osd unset-group`, `osd add-noout`,
`osd rm-noout`, `osd ok-to-stop`).

> **UNVERIFIED** — whether the group flags behave the same way in Squid 19.2.x and Tentacle 20.2.x. Check `ceph osd set-group --help`
> on the target cluster.

## 4. Deployment method

Any. The steps for cephadm hosts use `ceph orch host maintenance`, which is equivalent to the scoped flag steps below.

## 5. Prerequisites

- The order of hosts is planned in advance. Never reboot two failure domains that hold copies of the same PG at the same time.
- Monitors are reboot-safe one at a time: at least three monitors, with quorum before each reboot.
- Every OSD host has its CRUSH host bucket name written down. The `noout` group is set on the bucket.
- The reboot window and the owner of each affected pool are in the change record.
- [pre-maintenance-check.sh](../../../scripts/pre-maintenance-check.sh) returns go for each host before its reboot.

## 6. Required privileges

`client.admin` for the cluster commands. Root on the host for the reboot and any `systemctl` step.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Two hosts in the same failure domain down together | Medium | Inactive PGs | One host at a time; check `ok-to-stop` each time |
| Cluster-wide `noout` left set after the window | Medium | Real failures are not marked out | Scope the flag to the host; check flags at the end |
| Host does not come back | Medium | Degraded PGs until repaired | Stop the loop; follow [degraded recovery](../../runbooks/degraded-recovery.md) |
| Monitor reboot breaks quorum | Low | Cluster outage | One monitor at a time; quorum check before each |
| Daemons not restarted after the reboot | Low | Reduced capacity | Check `ceph orch ps` or `systemctl` before going on |

## 8. Pre-operation health checks

```bash
HOST_BUCKET=ceph-osd-04
ceph -s
ceph osd tree
ceph osd ok-to-stop $(ceph osd ls-tree "$HOST_BUCKET")
ceph pg stat
ceph health detail | grep -A4 OSD_FLAGS
```

`ceph health detail` must show no `OSD_FLAGS` entry for a leftover `noout`. A leftover from a previous window is a stop until it is explained. `ceph health detail` lists an `OSD_FLAGS` entry while a flag is set on a CRUSH node, and the entry goes away when the flag is unset (`doc/rados/operations/health-checks.rst`).

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph -s` is clean: quorum complete, no `OSD_DOWN`, `pg stat` shows `active+clean`.
> - [ ] `ceph osd ok-to-stop` succeeds for the OSDs of this host, and its output is in the change record.
> - [ ] The host is the next one in the approved order, and no other host in its failure domain is down.
> - [ ] The pre-maintenance check returns go for the host.
> - [ ] The CRUSH bucket name of the host is confirmed with `ceph osd tree`.
> - [ ] Owners of the affected pools know the window.
> - [ ] Any cluster-wide `noout` is absent; the procedure uses scoped flags only.

### Step 1 — Scope noout to the host bucket

```bash
HOST_BUCKET=ceph-osd-04
ceph osd set-group noout "$HOST_BUCKET"
```

`set-group` marks every OSD under the CRUSH bucket with `noout`. Monitors do not use `noout`; they are handled in step 5.
Individual OSDs can be scoped the same way with `ceph osd add-noout osd.<id>`; the group form covers the whole host.

Do not use `ceph osd set noout` for a single host reboot. That flag applies to the whole cluster and stays set until someone
unsets it.

### Step 2 — Confirm the host is safe to stop

```bash
HOST_BUCKET=ceph-osd-04
ceph osd ok-to-stop $(ceph osd ls-tree "$HOST_BUCKET")
ceph pg stat
```

If `ok-to-stop` fails, do not reboot. Unset the flag (step 4) and stop the loop.

### Step 3 — Reboot the host

On a package-based host, stop the daemons first so that they shut down cleanly:

```bash
HOST=ceph-osd-04
ssh "$HOST" sudo systemctl stop 'ceph-osd@*'
ssh "$HOST" sudo reboot
```

On a cephadm host, use the per-host maintenance command instead of the two lines above. See
[host maintenance mode](host-maintenance-mode.md) for its steps, which also set `noout` for the host bucket.

After the host returns, the OSDs should start on their own. Wait until `ceph osd tree` shows them `up`.

### Step 4 — Clear the scoped flag and wait for recovery

```bash
HOST_BUCKET=ceph-osd-04
ceph osd unset-group noout "$HOST_BUCKET"
ceph pg stat
```

Wait until `ceph pg stat` shows `active+clean`. Only then go to the next host.

### Step 5 — Monitor hosts

Monitor hosts are rebooted one at a time, and not in the same window as an OSD host:

```bash
MON_HOST=ceph-mon-02
ceph mon ok-to-stop "$MON_HOST"
ceph quorum_status --format json-pretty | grep -E '"quorum_names"'
ssh "$MON_HOST" sudo reboot
```

Check quorum again before the next monitor. `quorum_names` must list every monitor that is up.

### Step 6 — Repeat for each host in the order

Repeat steps 1 to 4 for each host. Record the start and end of each reboot in the change request.

## 10. Expected output

The three captured blocks below come from a disposable Ceph 19.2.3 test cluster, not from the upstream docs. They show what `ceph osd ok-to-stop`, `ceph mon ok-to-stop` and the health output report while a daemon is down with `noout` set. A refusal means stop and wait; it is not an error to work around.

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

Lab output (19.2.3), `size 3`, `min_size 2`, three OSDs. One may stop, two may not:

```text
$ ceph osd ok-to-stop 2
{"ok_to_stop":true,"osds":[2],"num_ok_pgs":244,"num_not_ok_pgs":0,"ok_become_degraded":["1.0","2.0",...]}
$ ceph osd ok-to-stop 1 2
{"ok_to_stop":false,"osds":[1,2],"num_ok_pgs":0,"num_not_ok_pgs":244,"bad_become_inactive":["1.0","2.0",...]}
Error EBUSY: unsafe to stop osd(s) at this time (244 PGs are or would become offline)
```

Lab output (19.2.3), three MONs:

```text
$ ceph mon ok-to-stop b
quorum should be preserved (c,lab1) after stopping [b]
$ ceph mon ok-to-stop b c
Error EBUSY: not enough monitors would be available (lab1) after stopping mons [b,c]
```

```text
Illustrative output of ceph osd set-group noout ceph-osd-04
set noout group for ceph-osd-04
```

```text
Illustrative output of ceph health detail | grep -A4 OSD_FLAGS after the window
(no output: no OSD group flag is set)
```

An empty result means no `noout`, `noup` or `nodown` group flag is left after the window.

## 11. Validation

```bash
ceph health detail | grep -A4 OSD_FLAGS   # no noout left for hosts that are done
ceph osd tree
ceph -s
ceph pg stat
```

At the end of the whole loop, no `noout` group flag may remain. `ceph -s` must be clean.

## 12. Rollback

- **At any point:** `ceph osd unset-group noout "$HOST_BUCKET"` restores normal behaviour for the host. Then stop the loop.
- **If a host does not return:** leave the flag on for that host only, and treat it as a failure, not a maintenance window.
  Escalate.
- **If `noout` was set cluster-wide by mistake:** `ceph osd unset noout`, after confirming with the owner that no other
  maintenance depends on it.

## 13. Escalation

- A host does not come back within the window, or an OSD stays down after its host is up: [OSD down](../../runbooks/osd-down.md).
- PGs go `inactive` during the loop: stop, unset the flag if safe, and go to [inactive PGs](../../runbooks/inactive-pgs.md).
- Quorum is lost after a monitor reboot: [monitor quorum loss](../../runbooks/mon-quorum-loss.md).

## 14. Post-operation checks

- Confirm the flags are clear (section 11) and record the completion time.
- Run [post-maintenance-check.sh](../../../scripts/post-maintenance-check.sh).
- Check kernel and firmware versions on each host against the change record.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/#stopping-without-rebalancing>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/cephadm/host-management/#maintenance-mode>
