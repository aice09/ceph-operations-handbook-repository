---
title: "Package-based install (non-cephadm hosts)"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "package-based"
verified: "2026-12-23"
---

# Package-based install (non-cephadm hosts)

> **CAUTION** — installs packages on a host and can start Ceph services. Packages are not the default for new clusters.
> Use [cephadm bootstrap](cephadm-bootstrap.md) unless you have a reason not to.

## 1. Purpose

Install Ceph from distribution or Ceph packages on hosts that run Ceph daemons directly under systemd, and install the
client tools (`ceph-common`) on hosts that only need to talk to a cluster. Upgrades for package-based clusters are in
[package-based upgrade](../upgrades/package-based-upgrade.md).

## 2. Scope

Installing packages, the client tools, and the manual deployment path described in the upstream manual deployment page.
It does not cover cephadm. A cluster deployed with packages cannot be managed by cephadm until it is adopted, see
[adopt a legacy cluster](adopt-legacy-cluster.md).

## 3. Applicable versions

The package repositories follow the series in the [release support matrix](../../releases/release-support-matrix.md).
Distribution-supplied packages may be older: the matrix notes that Ubuntu 24.04 ships Ceph 19.2.3. Those packages are
supported by the distribution, not by upstream.

Package-based RPM builds dropped RHEL 8 in 19.2.8 and 20.2.6.

## 4. Deployment method

Packages with systemd units (`ceph-mon@`, `ceph-mgr@`, `ceph-osd@`, `ceph-mds@`, `ceph-radosgw@`). Upstream describes
this path in [manual deployment](https://docs.ceph.com/en/umbrella/install/manual-deployment/).

## 5. Prerequisites

- The host meets the same hardware and OS requirements as cephadm. See [planning](planning-and-hardware.md).
- The matching Ceph repository is configured. The upstream Get Packages page covers each distribution.
- Time sync is running and the host can reach every other Ceph host.
- A written plan for every daemon's host, data path and network, because package deployment does not place daemons for you.

## 6. Required privileges

Root or sudo on each host. Creating monitor and OSD keys needs a host with the `client.admin` keyring.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Package versions differ across hosts | Medium | Daemons refuse to talk, or features differ | Install the same release everywhere; check `ceph versions` |
| Distribution package older than the series | Medium | Missing fixes, including the CephX and RGW CVE fixes | Use the Ceph repository or check the security floor in the support matrix |
| Daemon started on the wrong data path | Medium | Empty or wrong store | Follow the manual deployment page exactly, one daemon at a time |
| Mixing cephadm and package daemons on one cluster | Medium | cephadm cannot manage the package daemons | Adopt or keep the whole cluster on packages |

## 8. Pre-operation health checks

For a new host joining an existing package-based cluster:

```bash
ceph -s
ceph versions
ceph orch host ls 2>/dev/null || echo "cephadm not in use: no orchestrator"
```

`HEALTH_OK` alone does not authorise a new host. Check `ceph versions` shows one release for every daemon type.

## 9. Procedure

### Step 1 — Add the repository and install the packages

On RPM-based hosts the upstream examples use `yum` or `dnf`:

```bash
sudo yum -y install ceph
```

On a host that only needs the client tools, install `ceph-common`. If cephadm is already on the host, use it to add the
repository and install the package:

```bash
cephadm add-repo --release umbrella
cephadm install ceph-common
```

Check the version after the install:

```bash
ceph --version
```

`ceph --version` runs on the client only. It does not contact the cluster.

### Step 2 — Create the daemons

Follow the manual deployment page for each daemon type, in this order: monitors, managers, OSDs, then MDS and RGW.
The upstream steps are written as literal blocks, not as a runnable script. Do not copy them into a script without
reading them against the release you run.

> **UNVERIFIED** — the full manual deployment sequence (monitor `mkfs`, keyring creation, OSD `ceph-volume` steps) was not
> executed or checked against a binary in this handbook. The source for `ceph-mon` and `monmaptool` is not in the checked
> tree. Confirm every flag with `ceph-mon --help` and `monmaptool --help` on the release you install, before use.

### Step 3 — Start the services

On systemd hosts the units are enabled and started with `systemctl`. Upstream example for an OSD:

```bash
systemctl enable ceph-osd@12
systemctl start ceph-osd@12
```

Monitors and managers use the same pattern with their unit names. Start one monitor at a time and wait for it to join
quorum before starting the next.

## 10. Expected output

Lab output (19.2.3), after the third monitor, shortened:

```text
e3: 3 mons at {ceph-mon-01=[v2:…,v1:…],ceph-mon-02=[…],ceph-mon-03=[…]} … leader 0 ceph-mon-01, quorum 0,1,2 ceph-mon-01,ceph-mon-02,ceph-mon-03
```

Illustrative output of `ceph versions` after all daemons run the same release. Values are made up.

```json
{
  "mon": {"ceph version 21.2.2 (0000000000000000000000000000000000000000) umbrella (stable)": 3},
  "mgr": {"ceph version 21.2.2 (0000000000000000000000000000000000000000) umbrella (stable)": 2},
  "osd": {"ceph version 21.2.2 (0000000000000000000000000000000000000000) umbrella (stable)": 12}
}
```

## 11. Validation

```bash
ceph -s
ceph versions
ceph mon stat
ceph osd tree
```

- Every daemon type reports one version.
- `ceph mon stat` lists the monitors in quorum.
- `ceph osd tree` shows every OSD `up` and `in` for the hosts you added.

## 12. Rollback

Stop the service you started (`systemctl stop ceph-osd@12`) and remove only the daemon you added. Do not delete a data
directory until its daemon has been removed from the cluster. Removal procedures are in [remove OSD](../removal/remove-osd.md)
and [remove monitor](../removal/remove-monitor.md).

## 13. Escalation

- A monitor will not join quorum: follow [monitor quorum loss](../../runbooks/mon-quorum-loss.md).
- Versions differ across daemons after install: stop the rollout and fix the repository before any more daemons start.
- Anything in the manual deployment steps you cannot explain: escalate. Do not guess a flag.

## 14. Post-operation checks

- Record the package version and repository source for each host.
- Confirm the hosts receive the security fixes listed in the [release support matrix](../../releases/release-support-matrix.md).
- Plan the adoption to cephadm if the cluster will be long-lived ([adopt a legacy cluster](adopt-legacy-cluster.md)).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/install/manual-deployment/>
- <https://docs.ceph.com/en/umbrella/install/get-packages/>
- <https://docs.ceph.com/en/umbrella/install/install-storage-cluster/>
- <https://docs.ceph.com/en/umbrella/start/os-recommendations/>
