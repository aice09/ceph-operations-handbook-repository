---
title: "Adopt a legacy cluster into cephadm"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Adopt a legacy cluster into cephadm

> **CRITICAL** — restarts every monitor, manager, OSD, MDS and gateway, one daemon at a time, and removes the legacy
> data directories at the end. A mistake here can take a monitor out of quorum or delete the only copy of a daemon's
> state. Adoption cannot be undone from this page. Do it on a cluster with a current backup and a tested rollback plan.

## 1. Purpose

Move a cluster that was deployed with `ceph-deploy`, `ceph-ansible`, DeepSea or by hand, under cephadm management. Each
daemon is converted in place: cephadm stops the legacy unit, starts the same daemon as a container, and rejoins it.

## 2. Scope

Converting an existing cluster. It does not change the Ceph release. Upgrading during adoption is allowed, but follow
the upgrade gates in [pre-upgrade checks](../upgrades/pre-upgrade-checks.md) and [cephadm upgrade](../upgrades/cephadm-upgrade.md)
as well. For new clusters use [cephadm bootstrap](cephadm-bootstrap.md).

## 3. Applicable versions

Upstream: "This procedure will work with any release of Ceph that is Octopus (15.2.z) or later." The release you adopt
into is chosen with `cephadm --image`. Verified against Umbrella 21.2.2 documentation (`doc/cephadm/adoption.rst`)
and the cephadm source.

Limitations stated by upstream:

- cephadm works only with BlueStore OSDs. FileStore OSDs must be migrated first, see [FileStore to BlueStore](../osd/filestore-to-bluestore.md).

## 4. Deployment method

Legacy (package or manual) to cephadm, using `cephadm adopt --style legacy`.

## 5. Prerequisites

- Every host has the `cephadm` command. Install it as described on the [upstream install page](https://docs.ceph.com/en/umbrella/cephadm/install/).
- Every host passes `cephadm prepare-host`.
- The cluster is `HEALTH_OK` **and** every gate in [pre-upgrade checks](../upgrades/pre-upgrade-checks.md) has passed today.
  `HEALTH_OK` alone is not enough.
- A current backup of monitor stores and of the cluster configuration. Copy `/etc/ceph` and `/var/lib/ceph` on each host
  before starting, and record `ceph config dump` output.
- The OSD fleet is BlueStore.
- The cephadm SSH key can be installed on every host, or a non-root SSH user with passwordless sudo is planned.

## 6. Required privileges

Root on each host. `client.admin` on the cluster, for `ceph` commands run from the legacy host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Monitor fails to rejoin after restart | Medium | Quorum at risk; with three monitors one failure leaves no margin | Adopt one monitor at a time and wait for quorum after each |
| Wrong image version for adoption | Medium | Daemons restart on an unintended release | Pin the image with `--image` and check it first |
| Legacy data directory removed too early | Low | Loss of a daemon's local state | Remove legacy directories only after the adopted daemon is healthy and after a backup |
| Config not assimilated | Medium | Daemons start with different settings | Run `ceph config assimilate-conf` and compare `ceph config dump` |
| Legacy MDS or RGW left running beside cephadm copies | Medium | Two daemons with one identity | Stop and remove the legacy target after the new daemon is up |
| OSD adoption restarts several OSDs at once | Medium | PG peering, client latency | Adopt one host at a time with `noout` set |

## 8. Pre-operation health checks

```bash
ceph -s
ceph health detail
ceph orch ps 2>/dev/null || echo "orchestrator not yet active"
ceph config dump > /root/config-dump-before-adoption.txt
ceph osd dump | grep require_osd_release
```

Save the output. Do not continue if `ceph health detail` shows a PG that is not `active+clean`, a monitor out of quorum,
or a host you cannot reach.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] A backup of `/etc/ceph`, `/var/lib/ceph` and the monitor stores exists on each host, and a restore has been tested or the test is scheduled.
> - [ ] `ceph -s` shows quorum with all monitors, and every PG is `active+clean`.
> - [ ] Every gate in [pre-upgrade checks](../upgrades/pre-upgrade-checks.md) has passed today.
> - [ ] Every OSD is BlueStore.
> - [ ] The change window is quiet, and a second operator is on call for the whole adoption.
> - [ ] The legacy data directories will be removed only in step 11, after validation.

### Step 1 — Prepare each host

```bash
IMAGE=quay.io/ceph/ceph:v21.2.2
cephadm prepare-host
```

Run on every host. Confirm `cephadm ls` on each host reports the daemons as `legacy`:

```bash
cephadm ls
```

### Step 2 — Assimilate the configuration

If `/etc/ceph/ceph.conf` is the same on every host, run this once. Otherwise run it on each host; for conflicting settings
the last host wins.

```bash
ceph config assimilate-conf -i /etc/ceph/ceph.conf
ceph config dump
```

### Step 3 — Adopt the monitors, one at a time

```bash
MON_HOST=ceph-mon-01
cephadm --image "$IMAGE" adopt --style legacy --name mon.$MON_HOST
```

Each legacy monitor stops, restarts as a cephadm container, and rejoins quorum. Wait for `ceph mon stat` to show the
monitor back in quorum before you adopt the next one.

### Step 4 — Adopt the managers

```bash
MGR_HOST=ceph-mon-01
cephadm --image "$IMAGE" adopt --style legacy --name mgr.$MGR_HOST
```

### Step 5 — Enable the orchestrator and set up SSH

```bash
ceph mgr module enable cephadm
ceph orch set backend cephadm
ceph cephadm generate-key
ceph cephadm get-pub-key > ~/ceph.pub
```

Copy the public key to each host, with `ssh-copy-id -f -i ~/ceph.pub root@HOST` for each host name. If you use a
non-root user, set it with `ceph cephadm set-user USER` and place the key in that user's home directory. See
[add hosts and services](add-hosts-and-services.md) for the key step.

### Step 6 — Add the hosts to the orchestrator

```bash
ceph orch host add ceph-osd-01 10.10.10.21
```

Each add runs a host check. Pass the address explicitly.

### Step 7 — Confirm the adopted daemons

```bash
ceph orch ps
```

### Step 8 — Adopt the OSDs, one host at a time

Set `noout` so that restarts do not trigger rebalancing, then adopt the OSDs of one host. Repeat for each host, and wait
for `active+clean` between hosts.

```bash
ceph osd set noout
cephadm --image "$IMAGE" adopt --style legacy --name osd.1
cephadm --image "$IMAGE" adopt --style legacy --name osd.2
ceph -s
```

After the last host, clear the flag:

```bash
ceph osd unset noout
```

### Step 9 — Redeploy MDS, if CephFS is used

List the filesystems, then tell cephadm how many MDS to run for each:

```bash
ceph fs ls
ceph orch apply mds foo 2
ceph orch ps --daemon-type mds
```

Only after the new MDS daemons are running, stop and remove the legacy ones. Run on each old MDS host:

```bash
systemctl stop ceph-mds.target
```

### Step 10 — Redeploy RGW, if used

cephadm manages RGW per zone. Deploy the new daemons, check them, then stop the legacy target:

```bash
RGW_SVC=myrgw            # the service id you choose for this zone
ceph orch apply rgw "$RGW_SVC" --port=8080
ceph orch ps --daemon-type rgw
```

Realm and zone arguments are needed only for multisite. See [deploy RGW](../../storage/rgw/deploy-rgw.md).

```bash
systemctl stop ceph-radosgw.target
```

### Step 11 — Remove the legacy data directories

Only after steps 3 to 10 have passed validation on every host, and after the backup from step 0 has been confirmed
readable. These directories hold the legacy copies of the daemon state. Remove them one host at a time:

```bash
rm -rf /var/lib/ceph/mds/ceph-*
rm -rf /var/lib/ceph/radosgw/ceph-*
```

Upstream lists only MDS and RGW here. Monitor and OSD legacy directories are not in the upstream procedure; do not remove
them without a separate check.

## 10. Expected output

Illustrative output of `cephadm ls` on a host after adoption. Values are made up.

```json
[
  {"style": "cephadm:v1", "name": "mon.ceph-mon-01", "fsid": "0a1b2c3d-0000-0000-0000-000000000000", "systemd_unit": "ceph-0a1b2c3d-0000-0000-0000-000000000000@mon.ceph-mon-01", "state": "running"}
]
```

Before adoption the same command reports `"style": "legacy"` for each daemon.

## 11. Validation

```bash
ceph -s
ceph orch ps
ceph health detail
ceph config dump
cephadm ls
```

- `cephadm ls` reports `cephadm:v1` for every adopted daemon and no `legacy` entries.
- `ceph orch ps` shows every daemon running.
- `ceph -s` shows all PGs `active+clean` and quorum with every monitor.
- `ceph health detail` lists no "stray daemon" or "not managed by cephadm" warning. Upstream says to check this output.

## 12. Rollback

- **Before any monitor has been adopted:** stop. The only changes so far are the configuration assimilated in step 2 and the
  orchestrator module enabled in step 5. Review those before you continue.
- **During adoption:** an adopted daemon can be stopped and the legacy unit started again on the same host, but the
  upstream procedure does not give a supported reverse path. Contact the upstream or the owner of the cluster before
  reversing any adopted monitor.
- **After step 11:** the legacy directories are gone. Restore from the backup taken in section 5 only with a tested plan.

## 13. Escalation

Stop, and escalate, when:

- A monitor does not rejoin quorum within the time your change window allows. Follow [monitor quorum loss](../../runbooks/mon-quorum-loss.md).
- More than one OSD on a host fails to start after adoption.
- A PG is not `active+clean` after a host's OSDs were adopted.
- Client errors continue after the daemons have restarted.

## 14. Post-operation checks

- Remove `noout` if it was left set. Confirm with `ceph osd dump | grep flags`.
- Compare `ceph config dump` with the copy saved in section 8.
- Confirm backups now use the cephadm layout: [daily and weekly checks](../lifecycle/daily-weekly-checks.md).
- Watch latency, scrub errors and `ceph crash ls-new` for 48 hours.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/adoption/>
- <https://docs.ceph.com/en/umbrella/cephadm/install/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/mds/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/rgw/>
