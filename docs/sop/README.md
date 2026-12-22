---
title: "Standard operating procedures"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Standard operating procedures

Every SOP follows the [15-section template](../../templates/sop-template.md) and carries a class:

| Class | Meaning | Before you start |
|---|---|---|
| SAFE | Read-only | Nothing |
| CAUTION | Changes state; recoverable | A [change request](../../templates/change-request.md) if your process requires one |
| CRITICAL | Destructive, or can cause data loss or an outage | Change request, second operator, and every `STOP — CONFIRM` gate on the page |

`HEALTH_OK` alone never authorises maintenance. Run
[`scripts/pre-maintenance-check.sh`](../../scripts/pre-maintenance-check.sh) and read the page's own pre-checks.

For problems that are already happening, use the [runbooks](../runbooks/README.md) instead.

## Installation

| Page | Type | Class |
|---|---|---|
| [Add hosts, labels and services](installation/add-hosts-and-services.md) | sop | CAUTION |
| [Adopt a legacy cluster into cephadm](installation/adopt-legacy-cluster.md) | sop | CRITICAL |
| [cephadm-ansible playbooks](installation/ansible-automation.md) | sop | CAUTION |
| [Bootstrap a new cephadm cluster](installation/cephadm-bootstrap.md) | sop | CAUTION |
| [Install cephadm in an isolated (airgapped) environment](installation/offline-registry-install.md) | sop | CAUTION |
| [Package-based install (non-cephadm hosts)](installation/package-based-install.md) | sop | CAUTION |
| [Plan hardware, network and operating system](installation/planning-and-hardware.md) | sop | SAFE |
| [Post-installation validation](installation/post-install-validation.md) | sop | CAUTION |

## Lifecycle and maintenance

| Page | Type | Class |
|---|---|---|
| [Certificate renewal (cephadm certmgr, dashboard, RGW)](lifecycle/certificate-renewal.md) | sop | CAUTION |
| [Shut down the whole cluster](lifecycle/cluster-shutdown.md) | sop | CRITICAL |
| [Start the whole cluster](lifecycle/cluster-startup.md) | sop | CAUTION |
| [Central configuration changes](lifecycle/configuration-changes.md) | sop | CAUTION |
| [Daily and weekly operational checks](lifecycle/daily-weekly-checks.md) | sop | SAFE |
| [Host maintenance mode](lifecycle/host-maintenance-mode.md) | sop | CAUTION |
| [MDS maintenance](lifecycle/mds-maintenance.md) | sop | CAUTION |
| [Recover after a network failure](lifecycle/network-failure-recovery.md) | sop | CAUTION |
| [Recover after a power failure](lifecycle/power-failure-recovery.md) | sop | CAUTION |
| [Restart Ceph daemons](lifecycle/restart-daemons.md) | sop | CAUTION |
| [RGW maintenance](lifecycle/rgw-maintenance.md) | sop | CAUTION |
| [Rolling reboot of cluster hosts](lifecycle/rolling-reboot.md) | sop | CAUTION |
| [Scale out: add hosts and OSDs](lifecycle/scale-out.md) | sop | CAUTION |

## Disks and OSDs

| Page | Type | Class |
|---|---|---|
| [Add OSDs](osd/add-osd.md) | sop | CAUTION |
| [BlueStore DB and WAL: sizing, spillover and migration](osd/bluestore-db-wal.md) | sop | CRITICAL |
| [CRUSH map verification](osd/crush-verification.md) | sop | CAUTION |
| [Device health and SMART](osd/device-health.md) | sop | CAUTION |
| [Convert FileStore OSDs to BlueStore](osd/filestore-to-bluestore.md) | sop | CRITICAL |
| [OSD flags, weights and upmap](osd/osd-flags-and-weights.md) | sop | CAUTION |
| [OSD memory: osd_memory_target and autotune](osd/osd-memory.md) | sop | CAUTION |
| [Recreate an OSD](osd/recreate-osd.md) | sop | CRITICAL |
| [Replace a failed disk](osd/replace-failed-disk.md) | sop | CRITICAL |

## Upgrades

| Page | Type | Class |
|---|---|---|
| [Upgrade a cephadm cluster](upgrades/cephadm-upgrade.md) | sop | CAUTION |
| [CephX key migration to aes256k](upgrades/cephx-key-migration.md) | sop | CRITICAL |
| [Upgrade a package-based cluster](upgrades/package-based-upgrade.md) | sop | CAUTION |
| [Post-upgrade validation](upgrades/post-upgrade-validation.md) | sop | CAUTION |
| [Pre-upgrade checks](upgrades/pre-upgrade-checks.md) | sop | SAFE |
| [Upgrade failure recovery](upgrades/upgrade-failure-recovery.md) | sop | CRITICAL |

## Removal

| Page | Type | Class |
|---|---|---|
| [Purge a cluster](removal/purge-cluster.md) | sop | CRITICAL |
| [Remove a CephFS file system](removal/remove-cephfs.md) | sop | CRITICAL |
| [Remove a host](removal/remove-host.md) | sop | CRITICAL |
| [Remove package-based (legacy) Ceph](removal/remove-legacy-ceph.md) | sop | CRITICAL |
| [Remove a manager or service](removal/remove-manager-or-service.md) | sop | CAUTION |
| [Remove an MDS](removal/remove-mds.md) | sop | CAUTION |
| [Remove a monitor](removal/remove-monitor.md) | sop | CRITICAL |
| [Remove an OSD](removal/remove-osd.md) | sop | CRITICAL |
| [Remove a pool](removal/remove-pool.md) | sop | CRITICAL |
| [Remove an RBD image](removal/remove-rbd-image.md) | sop | CRITICAL |
| [Remove RGW daemons, users, buckets or zones](removal/remove-rgw.md) | sop | CRITICAL |
| [Uninstall Ceph from a cephadm host](removal/uninstall-host.md) | sop | CRITICAL |
