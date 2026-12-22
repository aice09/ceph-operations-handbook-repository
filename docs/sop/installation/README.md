---
title: "Installation"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Installation

Install a new cephadm cluster, add hosts and services, use packages where cephadm is not an option, and bring an existing
cluster under cephadm. Plan first: the support matrix and the CPU level decide the series.

```mermaid
flowchart TD
  A[Plan hardware and networks] --> B{Existing cluster?}
  B -- no --> C[Bootstrap with cephadm]
  B -- yes --> D[Adopt into cephadm]
  C --> E{Air gap?}
  E -- yes --> F[Set up local registry first]
  E -- no --> G[Add hosts and services]
  F --> G
  D --> G
  G --> H{Packages only?}
  H -- yes --> I[Package-based install]
  H -- no --> J[Use cephadm-ansible for host prep]
```

| Order | Page | Class |
|---|---|---|
| 1 | [Plan hardware, network and OS](planning-and-hardware.md): series, CPU level, drives, networks | SAFE |
| 2 | [Bootstrap a new cephadm cluster](cephadm-bootstrap.md): flags, dashboard, first monitor | CAUTION |
| 3 | [Add hosts, labels and services](add-hosts-and-services.md): SSH key, labels, specs | CAUTION |
| 4 | [cephadm-ansible playbooks](ansible-automation.md): preflight, clients, SSH key, registries | CAUTION |
| 5 | [Offline registry install](offline-registry-install.md): airgapped images and bootstrap | CAUTION |
| 6 | [Package-based install](package-based-install.md): non-cephadm hosts | CAUTION |
| 7 | [Adopt a legacy cluster](adopt-legacy-cluster.md): convert to cephadm in place | CRITICAL |
| 8 | [Hardware sizing](hardware-sizing.md): memory per OSD, capacity, drives, example hosts | SAFE |
| 9 | [Deployment scenarios](scenarios.md): one, three, five, rack and dedicated-role service specifications | CAUTION |
| 10 | [Hyperconverged, external and Kubernetes-hosted](external-and-hyperconverged.md): layouts and Rook external mode | CAUTION |
| 11 | [Post-installation validation](post-install-validation.md): state, data path, performance, failure tests | CAUTION |

Networks for any of these are in [networking](../../networking/README.md). Upgrades after installation are in
[upgrades](../upgrades/README.md). Removing hosts and the cluster is in [removal](../removal/README.md).
