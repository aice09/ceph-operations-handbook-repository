---
title: "Upgrade a package-based cluster"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "package-based"
verified: "2026-12-22"
---

# Upgrade a package-based cluster

> **CAUTION** — restarts every daemon by hand, in order. A completed major upgrade **cannot be undone**.

## 1. Purpose

Upgrade a cluster installed from RPM or DEB packages and run by systemd, daemon type by daemon type.

## 2. Scope

mon, mgr, OSD, MDS and RGW on hosts you manage. Consider [adopting into cephadm](../installation/adopt-legacy-cluster.md)
first: it automates everything below.

## 3. Applicable versions

Squid, Tentacle and Umbrella as targets. Older hops work alike, but follow that series' own release notes.

## 4. Deployment method

Packages and systemd, no orchestrator.

## 5. Prerequisites

- [Pre-upgrade checks](pre-upgrade-checks.md) passed.
- The new repository is configured on all hosts, but packages are **not** installed yet.
- You know your unit names: Reef and later may include the cluster FSID.

```bash
systemctl list-units 'ceph*' --type=service --no-legend
```

## 6. Required privileges

Root on every host; `client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Installing packages restarts daemons by itself | Medium, depends on distribution | Several OSD hosts down together | One host at a time; check status after installing |
| Wrong order | Medium | Daemons refuse to join | Follow the steps |
| `noout` left set | High | No self-healing afterwards | Step 7 clears it |
| Config management upgrades all hosts at once | Medium | Outage | Disable it for the window |

## 8. Pre-operation health checks

```bash
ceph -s
ceph versions
ceph osd ok-to-stop 0 1 2        # all OSDs of the first host you will restart
```

## 9. Procedure

### Step 1 — Flags

```bash
ceph osd set noout
ceph osd pool set noautoscale
```

### Step 2 — Monitors, one host at a time

Install, restart, and wait for the quorum to be complete before the next host.

```bash
sudo dnf upgrade 'ceph*'         # Debian/Ubuntu: sudo apt update && sudo apt install --only-upgrade ceph-mon ceph-common
sudo systemctl restart ceph-mon.target
ceph quorum_status -f json | jq -c '.quorum_names'
```

When all are done, this must name the **new** release. If it does not, a monitor was missed:

```bash
ceph mon dump | grep min_mon_release
```

### Step 3 — Managers

```bash
sudo systemctl restart ceph-mgr.target
ceph -s | grep mgr
```

### Step 4 — OSDs, one host (or failure domain) at a time

```bash
ceph osd ok-to-stop $(ceph osd ls-tree ceph-osd-01)
sudo systemctl restart ceph-osd.target
ceph osd versions
ceph pg stat                      # wait for all PGs active+clean before the next host
```

### Step 5 — MDS, per filesystem

```bash
FS=cephfs
ceph fs get $FS | grep max_mds                       # write the number down
ceph fs set $FS allow_standby_replay false
ceph fs set $FS max_mds 1
ceph fs status $FS                                   # wait until only rank 0 is active
```

Stop all standby MDS daemons, restart the remaining active one on the new version, then start the standbys:

```bash
sudo systemctl stop ceph-mds.target                  # on each standby host
sudo systemctl restart ceph-mds.target               # on the host with rank 0
sudo systemctl start ceph-mds.target                 # on the standby hosts
ceph fs set $FS max_mds 2                            # the number you wrote down
```

### Step 6 — RGW and other gateways

Take each gateway out of the load balancer first. For multisite read
[the SigV4 note](../../releases/upgrade-compatibility.md#rgw-multisite-and-cve-2026-54330).

```bash
sudo systemctl restart ceph-radosgw.target
```

### Step 7 — Finish

Only when `ceph versions` shows a single version. This step is **one-way**:

```bash
TARGET=squid
ceph osd require-osd-release $TARGET                 # squid, tentacle or umbrella
ceph osd unset noout
ceph osd pool unset noautoscale
```

Then migrate keys: [CephX key migration](cephx-key-migration.md). Nothing is automatic on package installs.

## 10. Expected output

Lab output (19.2.3): the release floor only moves up, and only to releases the monitors know.

```text
Error EPERM: require_osd_release cannot be lowered once it has been set
Invalid command: tentacle not in octopus|pacific|quincy|reef|squid
```

## 11. Validation

```bash
ceph versions
ceph osd dump | grep -E 'require_osd_release|flags'
ceph health detail
```

## 12. Rollback

A single daemon that will not start can be investigated while the rest run. Once monitors have formed a quorum on the new
major release there is no way back; see [downgrade limitations](downgrade-limitations.md).

## 13. Escalation

A monitor that does not rejoin within 10 minutes, or an OSD that crash-loops: stop, do not touch the next host, and use
[failure recovery](upgrade-failure-recovery.md).

## 14. Post-operation checks

Re-enable configuration management with the new version pinned. Follow
[post-upgrade validation](post-upgrade-validation.md).

## 15. Official references

- <https://docs.ceph.com/en/latest/releases/tentacle/>
- <https://docs.ceph.com/en/umbrella/rados/operations/require-osd-release/>
- <https://docs.ceph.com/en/umbrella/rados/operations/operating/>
