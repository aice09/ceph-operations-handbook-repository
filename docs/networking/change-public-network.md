---
title: "Change the public network or monitor addresses"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Change the public network or monitor addresses

> **CRITICAL** — monitors are the consensus core. Changing a monitor address can take quorum down, and the whole
> cluster stops answering clients if quorum is lost. Upstream states: "Existing Monitors are not supposed to change their
> IP addresses." Do this only when the network itself is changing, and only in a planned window with the gates below.

## 1. Purpose

Move the cluster's public network, and with it the monitor addresses, to a new subnet. Two methods are in upstream
documentation. Pick one after reading section 7.

- **Method A, one monitor at a time.** Add a monitor on the new address, let it join quorum, remove the old one. Preferred
  when the old and new networks can talk to each other.
- **Method B, whole cluster by monmap.** Stop the cluster, edit the monitor map to the new addresses, inject it into
  every monitor, start again, then update the public network and the orchestrator. Used when the networks cannot talk to
  each other, or when every monitor must move at once.

## 2. Scope

The public network and the monitor addresses. A cluster network change is not covered here. Moving a single monitor to a new host without changing the network is a monitor removal and
addition, see [remove monitor](../sop/removal/remove-monitor.md) and [scale out](../sop/lifecycle/scale-out.md).

## 3. Applicable versions

Verified against the Umbrella 21.2.2 documentation: `doc/rados/operations/add-or-rm-mons.rst`, section "Using cephadm to
change the public network", and the cephadm commands in the Umbrella source.

> **UNVERIFIED** — the cephadm procedure in upstream was tested on Ceph 18.2.1 (Reef) in February 2024, as the upstream
> page says. It has not been tested on Umbrella or Tentacle. Rehearse it on a non-production cluster of the same release
> before using it in production.

`cephadm cluster-shutdown` (method B1) is in the Umbrella 21.2.2 source. Confirm it exists on Squid and Tentacle before you
use it there.

The `ceph-mon` and `monmaptool` flags used below (`--extract-monmap`, `--inject-monmap`, `--addv`, `--rm`, `--print`) come
from the upstream page. The source for those binaries is not in the checked tree, so their help output on a host of the
same release is the check. Run `ceph-mon --help` and `monmaptool --help` before the window.

## 4. Deployment method

cephadm. Monitors run as containers. The monmap edit is done inside `cephadm shell`, with the monitor's store mounted.

## 5. Prerequisites

- The new subnet is routed between every host that must reach a monitor, and every client network that needs one. The routing and
  firewall changes are in place and tested with a basic reachability check from every host.
- Every monitor, manager and OSD host has a second address on the new subnet if Method B is used, or the new monitor host exists if Method A.
- Written plan with the old and new CIDRs, every monitor's old and new address, and the rollback plan.
- Client impact known. Method B stops every daemon; clients see a full outage for the window.
- A second operator on call. The person who runs `ceph-mon` must not be the only one who knows the plan.

## 6. Required privileges

`client.admin` for `ceph` commands. Root on each host for `cephadm shell` and for the monmap files. Network team
access to change routes and firewall rules.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Quorum lost during the change | Medium | Whole cluster stops answering | Method A one monitor at a time, never two at once; keep the old monitors until the new ones are in quorum |
| Monmap injected into a running monitor | Low | Corrupt or diverged monitor store | Stop every monitor first; upstream says never inject into a running monitor |
| Stale `ceph.conf` on clients | High | Clients cannot find monitors | Update `/etc/ceph/ceph.conf` on every client and on `_admin` hosts before step 12 |
| Orchestrator talks to the old addresses | High | cephadm cannot manage hosts | Run `ceph orch host set-addr` for each host (step 11) |
| OSDs keep the old public address in their config | High | Clients and peers cannot reach OSDs | Reconfigure OSD services (step 11) |
| Network change done without the backup | Medium | No way back to a known monmap | Take the monmap and config backup in section 8 first |

## 8. Pre-operation health checks

```bash
ceph -s
ceph mon stat
ceph health detail
ceph orch host ls
ceph config dump > "$BACKUP_DIR/config-dump-before.txt"
ceph mon getmap -o "$BACKUP_DIR/monmap-before"
```

Set `BACKUP_DIR` to a directory on a different host from the monitors, for example a path on the operator workstation.
`HEALTH_OK` alone does not authorise the change; the quorum and orchestrator checks above must also be clean.

Also back up, on each monitor host, `/var/lib/ceph/$FSID/mon.<host>/` (the monitor store) and `/etc/ceph`. Keep the copies
until the change is validated.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The new subnet is routed and tested from every monitor host and every client network that needs a monitor.
> - [ ] `ceph -s` shows quorum with every monitor, every PG `active+clean` or in a state the owner has accepted.
> - [ ] The monmap backup (`ceph mon getmap`) and the config dump exist on a host other than the monitors, and a second operator has read them.
> - [ ] The monitor store backup exists on each monitor host.
> - [ ] The client list that uses the old addresses is written down, and each client owner knows the change time.
> - [ ] The method is chosen (A or B). The rollback in section 12 has been read by the operator who will run it.
> - [ ] The change window and the owner's approval are recorded. A running cluster with no approval is not a window.

### Method A — one monitor at a time

For each monitor on the old network, in turn:

1. Add a new monitor on a host with a new-network address, following [scale out](../sop/lifecycle/scale-out.md). Give
   it the new address explicitly:

   ```bash
   NEW_MON_HOST=ceph-mon-04
   NEW_MON_ADDR=192.168.160.14
   ceph orch daemon add mon "$NEW_MON_HOST:$NEW_MON_ADDR"
   ```

2. Wait until `ceph mon stat` lists the new monitor in quorum. Do not go on until it is.
3. Remove the old monitor with [remove monitor](../sop/removal/remove-monitor.md). Keep at least as many monitors in quorum
   as before the removal.
4. Repeat for the next monitor.

When every monitor is on the new network, update `public_network` (step 10 below), the clients' `ceph.conf`, and the
orchestrator host addresses (step 11).

### Method B — whole cluster by monmap

Upstream's cephadm example uses these names: `reef1`, `reef2`, `reef3` as monitor names; `10.10.10.0/24` as the old network;
`192.168.160.0/24` as the new one. Replace them with your values.

#### B1 — Stop the cluster

Upstream says: stop the cluster and disable the target so daemons do not start. In cephadm, `cluster-shutdown` does the
stop in order and records a state file. Run a dry run first:

```bash
FSID=REPLACE_WITH_CLUSTER_FSID
cephadm cluster-shutdown --fsid "$FSID" --dry-run
```

Read the plan. Only when the plan matches the change window:

```bash
cephadm cluster-shutdown --fsid "$FSID" --yes-i-really-mean-it
```

Then move the servers or change the network, as the upstream plan describes. Check the state file with `cephadm cluster-status`
on each host before going on.

#### B2 — Extract, edit and inject the monmap

From the first monitor host, with the monitor's store reachable, enter the monitor's shell and extract the map:

```bash
MON_NAME=reef1
cephadm shell --name "mon.$MON_NAME"
ceph-mon -i "$MON_NAME" --extract-monmap monmap
monmaptool --print monmap
```

Remove the old entries and add the new ones. Upstream does both in one command per monitor. Use the monitor names from the
`--print` output, with the new addresses in the `[v2:...,v1:...]` form:

```bash
monmaptool --rm reef1 --rm reef2 --rm reef3 monmap
monmaptool --addv reef1 '[v2:192.168.160.11:3300/0,v1:192.168.160.11:6789/0]' \
           --addv reef2 '[v2:192.168.160.12:3300/0,v1:192.168.160.12:6789/0]' \
           --addv reef3 '[v2:192.168.160.13:3300/0,v1:192.168.160.13:6789/0]' monmap
monmaptool --print monmap
```

Check the printed map against the plan before going on. Quote the bracketed addresses so the shell does not expand them.

Inject the edited map into each monitor. Upstream says to stop every monitor before injection and never inject into a
running monitor. With cephadm, each monitor's data lives under `/var/lib/ceph/$FSID/mon.<host>/`:

```bash
ceph-mon -i reef1 --inject-monmap monmap
```

Repeat the extract, edit and inject steps for every other monitor on the same edited map, or copy the edited `monmap`
file to each monitor host and inject it from there, as upstream describes.

#### B3 — Update each monitor's config and start the monitors

Update `/var/lib/ceph/$FSID/mon.<host>/config` on each monitor host to the new addresses, then start the monitors. Wait for
quorum after the first monitor and after each one that follows:

```bash
ceph mon stat
```

#### B4 — Update the public network

When all monitors are in quorum on the new addresses:

```bash
NEW_PUBLIC=192.168.160.0/24
ceph config set mon public_network "$NEW_PUBLIC"
```

#### B5 — Update the managers and the orchestrator

Update each manager's config file (`/var/lib/ceph/$FSID/mgr.<mgr>/config`) and start the managers. Until step B6 the
orchestrator is available but tries the old addresses, because the host list still has them. Update each host:

```bash
ceph orch host set-addr reef1 192.168.160.11
ceph orch host set-addr reef2 192.168.160.12
ceph orch host set-addr reef3 192.168.160.13
```

Wait a few minutes for the orchestrator to connect to each host. Check with `ceph orch host ls`.

#### B6 — Reconfigure the OSD services

Upstream reconfigures the OSDs so their configuration files are rewritten. Find the service name first:

```bash
ceph orch ls osd
OSD_SERVICE=osd.default_drive_group
ceph orch reconfig "$OSD_SERVICE"
```

Replace `default_drive_group` with the service id from the `ceph orch ls osd` output. The service name is `osd.` followed by
the service id.

### Update the clients

Update `/etc/ceph/ceph.conf` on each client and on each `_admin` host to the new monitor addresses. Do this before the
client is restarted, and check each client against the list written down in section 9.

## 10. Expected output

Illustrative output of `ceph mon stat` after Method B3, values made up:

```text
Illustrative output
e6: 3 mons at {reef1=[v2:192.168.160.11:3300/0,v1:192.168.160.11:6789/0],reef2=[v2:192.168.160.12:3300/0,v1:192.168.160.12:6789/0],reef3=[v2:192.168.160.13:3300/0,v1:192.168.160.13:6789/0]} removed_ranks: {} disallowed_leaders: {}, election epoch 42, leader 0 reef1, quorum 0,1,2 reef1,reef2,reef3
```

## 11. Validation

```bash
ceph -s
ceph mon stat
ceph mon getmap -o "$BACKUP_DIR/monmap-after"
monmaptool --print "$BACKUP_DIR/monmap-after"
ceph config get mon public_network
ceph orch host ls
ceph orch ls osd
ceph health detail
```

- Every monitor is in quorum at the new addresses.
- `public_network` is the new CIDR.
- Every host shows its new address in `ceph orch host ls`.
- Clients connect. Check one client with `ceph -s` from its host.
- `ceph health detail` shows no warning about monitors, the orchestrator or stray daemons.

## 12. Rollback

- **Method A, before the old monitor is removed:** the old monitor is still in quorum. Stop the new monitor's addition
  (`ceph orch daemon rm` on the new monitor, see [remove monitor](../sop/removal/remove-monitor.md)).
- **Method A, after an old monitor is removed:** rollback is a new monitor on the old network, added the same way. Only possible
  while the old network is still routed.
- **Method B, before any monitor is started on the new map:** restore `monmap-before` with `ceph-mon --inject-monmap` on each
  stopped monitor, restore the config files from the backup, and start the cluster. Restore the monitor store from
  the backup only with the owner's approval.
- **Method B, after the new map is in quorum:** there is no simple reversal. Changing back is the same procedure in
  reverse, with the same gates.

## 13. Escalation

Stop, and escalate to the owner and the second operator, when:

- Quorum is lost at any step, or a monitor does not start after an inject.
- A monitor reports a different monmap from the others.
- A client cannot reach any monitor after its `ceph.conf` update.
- The network team cannot confirm routing on the new subnet.

Quorum loss is handled by [monitor quorum loss](../runbooks/mon-quorum-loss.md). Do not run an inject to "fix"
quorum without the second operator.

## 14. Post-operation checks

- Keep `monmap-after`, the config dump and the change record with the cluster documentation.
- Update the network documentation for the site (the CIDR in [network design](network-design.md)).
- Watch latency and client errors for 48 hours.
- Remove `public_network` values left in config sections that no longer apply: `ceph config dump`.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-mons/>
- <https://docs.ceph.com/en/umbrella/cephadm/host-management/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/>
