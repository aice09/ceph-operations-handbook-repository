---
title: "Installation and deployment"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Installation and deployment

## Pick a method

| Situation | Method | Page |
|---|---|---|
| New cluster on bare metal or VMs | **cephadm** (containers, orchestrator) | [cephadm-bootstrap.md](cephadm-bootstrap.md) |
| Same, driven by Ansible | `cephadm-ansible` | [ansible-automation.md](ansible-automation.md) |
| Storage inside Kubernetes | Rook | [external-and-hyperconverged.md](external-and-hyperconverged.md) |
| Kubernetes uses an existing cluster | ceph-csi, or Rook external mode | [external-and-hyperconverged.md](external-and-hyperconverged.md) |
| No containers allowed, or learning the internals | Packages, by hand | [package-based-deployment.md](package-based-deployment.md) |
| Existing package or `ceph-ansible` cluster | `cephadm adopt` | [adopt-legacy-cluster.md](adopt-legacy-cluster.md) |

Upstream recommends cephadm for new clusters and Rook for clusters in Kubernetes. `ceph-deploy` is no longer maintained: do not use it. Never let two tools manage the same cluster.

## Order of work

1. [prerequisites.md](prerequisites.md): OS, container engine, time, names, disks, image.
2. [hardware-sizing.md](hardware-sizing.md): CPU, RAM, drives, network.
3. [scenarios.md](scenarios.md): topology and complete service specifications.
4. [Networking](../../networking/README.md): addresses, bonds, MTU, firewall.
5. [cephadm-bootstrap.md](cephadm-bootstrap.md): first node, further hosts.
6. [deploy-services.md](deploy-services.md): MON, MGR, OSD, MDS, RGW, monitoring.
7. [post-install-validation.md](post-install-validation.md): acceptance tests before production data.

## Which release

| | Umbrella 21.2.2 | Tentacle 20.2.6 | Squid 19.2.8 |
|---|---|---|---|
| New clusters | Longest support | Good, more field time | No: its target end of life (2026-12-02) has passed |

Check the [support matrix](../../releases/release-support-matrix.md) on the day you install. Two facts often change the choice:

- **CPU.** Umbrella images are based on Rocky Linux 10 and need an x86-64-v3 CPU (about Intel Haswell or later).
- **Kernel clients.** New clusters on 19.2.6, 20.2.4, 21.2.0 or later accept only `aes256k` CephX keys. Kernel RBD and CephFS clients need Linux 7.0 or a backport. See [CephX on new clusters](cephadm-bootstrap.md#cephx-key-type-on-new-clusters).

## Laboratory and production

| | Laboratory | Production |
|---|---|---|
| Hosts | 1 or 3 | 3 at the very least; 5 or more recommended |
| Pools | `size=2` tolerable | `size=3`, `min_size=2`, failure domain `host` or larger |
| OSD specification | `--all-available-devices` | Explicit drive filters, reviewed with `--dry-run` |
| Image | Release tag | Exact version or digest from your own registry |
| Network | Any | Bonded, 10 Gb/s or more |
| Data | Disposable | Only after the [validation](post-install-validation.md) |

## Official references

- [Installing Ceph](https://docs.ceph.com/en/umbrella/install/)
- [Deploying a new cluster with cephadm](https://docs.ceph.com/en/umbrella/cephadm/install/)
