---
title: "Plan hardware, network and operating system"
doc_type: sop
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Plan hardware, network and operating system

> **SAFE** — planning only. Nothing on this page changes a host or a cluster.

## 1. Purpose

Decide the hardware, network layout and operating system for a new cephadm cluster, and check them against the
supported releases before anything is installed. Most installation problems that are expensive to fix later (wrong
CPU level, wrong distribution, one NIC for everything, mismatched MTU) are visible at this stage.

## 2. Scope

Hosts, drives, networks and the operating system for a new cluster or for new hosts. Adding hosts to a running
cluster is covered in [add hosts and services](add-hosts-and-services.md). Network design details are in
[network design](../../networking/network-design.md).

## 3. Applicable versions

The support matrix is maintained in [release support matrix](../../releases/release-support-matrix.md). Use it as the
source for "which distribution and which release". Short version:

| Series | Host CPU level for official containers | Container base |
|---|---|---|
| Squid 19.2 | x86-64-v2 | CentOS Stream 9 |
| Tentacle 20.2 | x86-64-v2 | CentOS Stream 9 |
| Umbrella 21.2 | **x86-64-v3** (AVX2 class) | Rocky Linux 10 |

**Umbrella (21.2.x) needs x86-64-v3 hosts.** A host that only has v2 can run Squid or Tentacle, but cannot run the
Umbrella containers. Decide the series first, then buy or allocate hardware that matches it.

The matrix also lists the loader requirement for Umbrella containers (glibc 2.33 or newer, checked below) and Python
3.9 or newer on cephadm hosts. For Squid and Tentacle the matrix refers you to each series' own documentation for Python.

Release notes for Umbrella and Tentacle are in [release history](../../releases/release-history.md).

## 4. Deployment method

cephadm for new clusters. The cephadm host requirements (Python 3, systemd, Podman or Docker, time synchronisation,
LVM2) are installed by bootstrap, but the time daemon and the container runtime should be chosen by the operator
first. Package-based deployment is covered in [package-based install](package-based-install.md) and is not the default.

## 5. Prerequisites

Confirm each item for every host you plan to use.

- **CPU level.** For Umbrella, `x86-64-v3`. Check it on the host:

  ```bash
  /lib64/ld-linux-x86-64.so.2 --help | grep supported    # lists the levels the loader supports
  ```

  The loader output confirms the loader itself. The level the CPU supports is shown by cephadm, which records it as the
  `cpu_isa_level` host fact. This needs a cephadm that reports that field:

  ```bash
  sudo cephadm gather-facts | grep cpu_isa_level
  ```

  Expected shape, illustrative only:

  ```text
  Illustrative output
    "cpu_isa_level": "x86-64-v3",
  ```

- **Operating system.** Use a distribution from the support matrix. Ubuntu 22.04 and CentOS Stream 9 are tested by
  upstream for all three series. Rocky Linux 10 and Ubuntu 24.04 are tested from specific point releases (see the
  matrix). RHEL 8 packages were dropped in 19.2.8 and 20.2.6.
- **Time.** Chrony or ntpd, synchronised on every host. Clock skew is a monitor health problem (see the clock skew
  runbook when it exists in the [runbook index](../../runbooks/README.md)).
- **Drives.** One OS drive (preferably mirrored) and one drive per OSD. Do not put an OSD on the OS drive, and do not put
  a Monitor or Manager data directory on an OSD drive. These are upstream recommendations in
  [hardware recommendations](https://docs.ceph.com/en/umbrella/start/hardware-recommendations/).
- **Memory.** Upstream sizes RAM per OSD from `osd_memory_target`, which defaults to 4 GiB per BlueStore OSD, plus a
  margin for the OS and recovery. Upstream says Monitor and Manager nodes "might do fine" with 64 GB for a modest cluster.
- **Networks.** Two networks are optional. See the next section.
- **SSH.** `ssh` must be installed and running on every host. cephadm connects over SSH.

## 6. Required privileges

Planning needs no privileges on the cluster. Checking hosts needs root or sudo on each host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Umbrella chosen on v2-only CPUs | Medium | Containers will not start | Check `cpu_isa_level` on every host first |
| Distribution outside the support matrix | Low | No upstream testing for the combination | Pick from the matrix or accept the risk in writing |
| One network for public and replication | High | Recovery traffic slows client I/O | See [network design](../../networking/network-design.md) |
| Mixed MTU between hosts | Medium | Large packets dropped, peering stalls | Set the same MTU on every port of every host and switch |
| OS and OSD on one drive | Medium | Slow OSDs, OS failure takes OSDs with it | Separate drives |

## 8. Pre-operation health checks

Not applicable: there is no cluster yet. For an existing cluster that is gaining new hosts, run the checks in
[add hosts and services](add-hosts-and-services.md) first.

## 9. Procedure

### Step 1 — Write down the series and distribution

Use the support matrix to pick a series, then a distribution from that series' row. Record the choice in the change
request or plan.

### Step 2 — Check each host's CPU level

Run the two checks from section 5 on every host. A host that reports anything below `x86-64-v3` cannot run Umbrella.

### Step 3 — Plan the networks

Use one public network (clients, monitors, managers, gateways) and, if the hardware allows, one cluster network
(replication, recovery, heartbeats). The reasons and the trade-offs are in [network design](../../networking/network-design.md).
Write down, for each network, its CIDR. The examples in this handbook use `10.10.10.0/24` for public and
`10.10.20.0/24` for cluster.

### Step 4 — Set the MTU

The upstream text does not give a jumbo-frame recommendation for this release, so do not assume one.

> **UNVERIFIED** — jumbo frames (MTU 9000) are not covered by the Ceph documentation in the checked source. Choose the
> MTU with the network team, make it identical on every host port and switch port that carries Ceph traffic, and test
> with `ping -M do -s <size> <peer>` before bootstrap. Check the current upstream networking page before relying on this.

### Step 5 — Plan bonding

Upstream recommends bonded, active/active links to redundant switches, and says that LACP needs the right transmit hash
policy, usually `2+3` or `3+4`, chosen with the network team. Put the rule in the plan and check it on the switch.

### Step 6 — Record the plan

Record: series, distribution, CPU level per host, drives per host, public and cluster CIDRs, MTU, and the time source.
The next SOP is [cephadm bootstrap](cephadm-bootstrap.md).

## 10. Expected output

There is no command output on this page except the CPU check in step 2.

## 11. Validation

- Every host reports the CPU level the chosen series needs.
- Every planned network has an address on every host, and each host can reach the others on both networks.
- The MTU test passes end to end with the chosen size.

## 12. Rollback

Planning has nothing to roll back. If a host is rejected, pick a different host or a different series.

## 13. Escalation

A host cannot be upgraded to the needed CPU level, or the network team will not commit to an MTU: escalate to the
platform owner before installing anything. Installing cephadm on the wrong hardware is cheap to undo only before the
first bootstrap.

## 14. Post-operation checks

Keep the plan with the cluster documentation. Re-check the CPU level and the support matrix at every upgrade decision.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/start/hardware-recommendations/>
- <https://docs.ceph.com/en/umbrella/start/os-recommendations/>
- <https://docs.ceph.com/en/umbrella/cephadm/install/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/>
