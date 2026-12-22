---
title: "Documentation index"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Documentation index

Every page in the handbook, by section. *Class* is the most dangerous command on the page:
SAFE is read-only, CAUTION changes state but can be undone, CRITICAL can lose data or cause an outage.

Shortcuts: [SOP index](sop/README.md) · [troubleshooting index](runbooks/README.md) ·
[release history](releases/release-history.md) · [support matrix](releases/release-support-matrix.md) ·
[upgrade decision matrix](sop/upgrades/decision-matrix.md) · [scripts](../scripts/) · [templates](../templates/)

## Releases and compatibility

| Page | Type | Class |
|---|---|---|
| [Ceph releases](releases/README.md) | index | SAFE |
| [Ceph release history](releases/release-history.md) | reference | SAFE |
| [Release support matrix](releases/release-support-matrix.md) | reference | SAFE |
| [Upgrade compatibility](releases/upgrade-compatibility.md) | reference | SAFE |
| [Upgrade paths](releases/upgrade-paths.md) | reference | SAFE |
| [Ceph version numbering](releases/version-numbering.md) | reference | SAFE |

## Installation

| Page | Type | Class |
|---|---|---|
| [Installation](sop/installation/README.md) | index | SAFE |
| [Add hosts, labels and services](sop/installation/add-hosts-and-services.md) | sop | CAUTION |
| [Adopt a legacy cluster into cephadm](sop/installation/adopt-legacy-cluster.md) | sop | CRITICAL |
| [cephadm-ansible playbooks](sop/installation/ansible-automation.md) | sop | CAUTION |
| [Bootstrap a new cephadm cluster](sop/installation/cephadm-bootstrap.md) | sop | CAUTION |
| [Hyperconverged, external and Kubernetes-hosted clusters](sop/installation/external-and-hyperconverged.md) | guide | CAUTION |
| [Hardware sizing](sop/installation/hardware-sizing.md) | guide | SAFE |
| [Install cephadm in an isolated (airgapped) environment](sop/installation/offline-registry-install.md) | sop | CAUTION |
| [Package-based install (non-cephadm hosts)](sop/installation/package-based-install.md) | sop | CAUTION |
| [Plan hardware, network and operating system](sop/installation/planning-and-hardware.md) | sop | SAFE |
| [Post-installation validation](sop/installation/post-install-validation.md) | sop | CAUTION |
| [Deployment scenarios and service specifications](sop/installation/scenarios.md) | guide | CAUTION |

## Lifecycle and maintenance

| Page | Type | Class |
|---|---|---|
| [Lifecycle operations](sop/lifecycle/README.md) | index | SAFE |
| [Certificate renewal (cephadm certmgr, dashboard, RGW)](sop/lifecycle/certificate-renewal.md) | sop | CAUTION |
| [Shut down the whole cluster](sop/lifecycle/cluster-shutdown.md) | sop | CRITICAL |
| [Start the whole cluster](sop/lifecycle/cluster-startup.md) | sop | CAUTION |
| [Central configuration changes](sop/lifecycle/configuration-changes.md) | sop | CAUTION |
| [Daily and weekly operational checks](sop/lifecycle/daily-weekly-checks.md) | sop | SAFE |
| [Host maintenance mode](sop/lifecycle/host-maintenance-mode.md) | sop | CAUTION |
| [MDS maintenance](sop/lifecycle/mds-maintenance.md) | sop | CAUTION |
| [Recover after a network failure](sop/lifecycle/network-failure-recovery.md) | sop | CAUTION |
| [Recover after a power failure](sop/lifecycle/power-failure-recovery.md) | sop | CAUTION |
| [Restart Ceph daemons](sop/lifecycle/restart-daemons.md) | sop | CAUTION |
| [RGW maintenance](sop/lifecycle/rgw-maintenance.md) | sop | CAUTION |
| [Rolling reboot of cluster hosts](sop/lifecycle/rolling-reboot.md) | sop | CAUTION |
| [Scale out: add hosts and OSDs](sop/lifecycle/scale-out.md) | sop | CAUTION |

## Disks and OSDs

| Page | Type | Class |
|---|---|---|
| [OSD and disk operations](sop/osd/README.md) | index | SAFE |
| [Add OSDs](sop/osd/add-osd.md) | sop | CAUTION |
| [BlueStore DB and WAL: sizing, spillover and migration](sop/osd/bluestore-db-wal.md) | sop | CRITICAL |
| [CRUSH map verification](sop/osd/crush-verification.md) | sop | CAUTION |
| [Device health and SMART](sop/osd/device-health.md) | sop | CAUTION |
| [Convert FileStore OSDs to BlueStore](sop/osd/filestore-to-bluestore.md) | sop | CRITICAL |
| [OSD flags, weights and upmap](sop/osd/osd-flags-and-weights.md) | sop | CAUTION |
| [OSD memory: osd_memory_target and autotune](sop/osd/osd-memory.md) | sop | CAUTION |
| [Recreate an OSD](sop/osd/recreate-osd.md) | sop | CRITICAL |
| [Replace a failed disk](sop/osd/replace-failed-disk.md) | sop | CRITICAL |

## Upgrades

| Page | Type | Class |
|---|---|---|
| [Upgrades](sop/upgrades/README.md) | index | SAFE |
| [Upgrade a cephadm cluster](sop/upgrades/cephadm-upgrade.md) | sop | CAUTION |
| [CephX key migration to aes256k](sop/upgrades/cephx-key-migration.md) | sop | CRITICAL |
| [Upgrade decision matrix](sop/upgrades/decision-matrix.md) | reference | SAFE |
| [Downgrade limitations](sop/upgrades/downgrade-limitations.md) | guide | SAFE |
| [Upgrade a package-based cluster](sop/upgrades/package-based-upgrade.md) | sop | CAUTION |
| [Post-upgrade validation](sop/upgrades/post-upgrade-validation.md) | sop | CAUTION |
| [Pre-upgrade checks](sop/upgrades/pre-upgrade-checks.md) | sop | SAFE |
| [Upgrade failure recovery](sop/upgrades/upgrade-failure-recovery.md) | sop | CRITICAL |

## Removal

| Page | Type | Class |
|---|---|---|
| [Removal and decommissioning](sop/removal/README.md) | index | SAFE |
| [Purge a cluster](sop/removal/purge-cluster.md) | sop | CRITICAL |
| [Remove a CephFS file system](sop/removal/remove-cephfs.md) | sop | CRITICAL |
| [Remove a host](sop/removal/remove-host.md) | sop | CRITICAL |
| [Remove package-based (legacy) Ceph](sop/removal/remove-legacy-ceph.md) | sop | CRITICAL |
| [Remove a manager or service](sop/removal/remove-manager-or-service.md) | sop | CAUTION |
| [Remove an MDS](sop/removal/remove-mds.md) | sop | CAUTION |
| [Remove a monitor](sop/removal/remove-monitor.md) | sop | CRITICAL |
| [Remove an OSD](sop/removal/remove-osd.md) | sop | CRITICAL |
| [Remove a pool](sop/removal/remove-pool.md) | sop | CRITICAL |
| [Remove an RBD image](sop/removal/remove-rbd-image.md) | sop | CRITICAL |
| [Remove RGW daemons, users, buckets or zones](sop/removal/remove-rgw.md) | sop | CRITICAL |
| [Uninstall Ceph from a cephadm host](sop/removal/uninstall-host.md) | sop | CRITICAL |

## Troubleshooting and recovery runbooks

| Page | Type | Class |
|---|---|---|
| [Troubleshooting index](runbooks/README.md) | index | SAFE |
| [Accidental deletion of files, images or objects](runbooks/accidental-data-deletion.md) | runbook | CRITICAL |
| [Accidental OSD removal](runbooks/accidental-osd-removal.md) | runbook | CRITICAL |
| [Accidental pool deletion](runbooks/accidental-pool-deletion.md) | runbook | CRITICAL |
| [Authentication failure (CephX, AUTH_BAD_CAPS, permission denied)](runbooks/auth-failure.md) | runbook | CAUTION |
| [CephFS and MDS issues (MDS_SLOW_REQUEST, MDS_ALL_DOWN, FS_DEGRADED, MDS_DAMAGE)](runbooks/cephfs-mds-issues.md) | runbook | CRITICAL |
| [Clock skew (MON_CLOCK_SKEW)](runbooks/clock-skew.md) | runbook | CAUTION |
| [Total cluster outage](runbooks/cluster-outage.md) | runbook | CAUTION |
| [Degraded PGs and slow recovery (PG_DEGRADED, PG_RECOVERY_FULL, PG_BACKFILL_FULL)](runbooks/degraded-recovery.md) | runbook | CAUTION |
| [Disaster recovery planning: backups, mirroring, RPO and RTO](runbooks/disaster-recovery-planning.md) | runbook | CAUTION |
| [HEALTH_ERR](runbooks/health-err.md) | runbook | CAUTION |
| [HEALTH_WARN](runbooks/health-warn.md) | runbook | CAUTION |
| [Host failure](runbooks/host-failure.md) | runbook | CAUTION |
| [Inactive PGs (PG_AVAILABILITY, peering, stale)](runbooks/inactive-pgs.md) | runbook | CRITICAL |
| [Inconsistent PGs (PG_DAMAGED, OSD_SCRUB_ERRORS)](runbooks/inconsistent-pgs.md) | runbook | CAUTION |
| [Manager failure (MGR_DOWN, MGR_MODULE_ERROR, MGR_MODULE_DEPENDENCY)](runbooks/mgr-failure.md) | runbook | CAUTION |
| [Monitor quorum loss (MON_DOWN, no quorum)](runbooks/mon-quorum-loss.md) | runbook | CAUTION |
| [Monitor store recovery (corruption, backups, rebuild from OSDs, monmap)](runbooks/mon-store-recovery.md) | runbook | CRITICAL |
| [Multiple OSD failures](runbooks/multiple-osd-failures.md) | runbook | CRITICAL |
| [Nearfull, backfillfull and full (OSD_NEARFULL, OSD_FULL, POOL_FULL)](runbooks/nearfull-full.md) | runbook | CAUTION |
| [Network partition and flapping OSDs](runbooks/network-partition.md) | runbook | CAUTION |
| [OSD down (OSD_DOWN, OSD_HOST_DOWN, OSD_ROOT_DOWN)](runbooks/osd-down.md) | runbook | CAUTION |
| [Power failure](runbooks/power-failure.md) | runbook | CAUTION |
| [RADOS Gateway issues (500 errors, blocked requests, sync lag)](runbooks/rgw-issues.md) | runbook | CAUTION |
| [Slow requests and slow ops (SLOW_OPS, BLUESTORE_SLOW_OP_ALERT)](runbooks/slow-ops.md) | runbook | CAUTION |
| [Total site loss: recovery order](runbooks/total-site-loss.md) | runbook | CRITICAL |
| [Unfound objects (OBJECT_UNFOUND)](runbooks/unfound-objects.md) | runbook | CRITICAL |

## Storage administration

| Page | Type | Class |
|---|---|---|
| [Storage: pools, erasure coding, RBD, CephFS and RGW](storage/README.md) | index | SAFE |
| [CephFS file storage](storage/cephfs/README.md) | index | SAFE |
| [CephFS checks, scrub and data recovery](storage/cephfs/checks-and-recovery.md) | guide | CAUTION |
| [Create a CephFS file system](storage/cephfs/create-filesystem.md) | guide | CAUTION |
| [Mount CephFS: kernel and FUSE clients](storage/cephfs/mount-clients.md) | guide | CAUTION |
| [CephFS quotas and file layouts](storage/cephfs/quotas-and-layouts.md) | guide | CAUTION |
| [CephFS snapshots, snap-schedule and cephfs-mirror](storage/cephfs/snapshots.md) | guide | CAUTION |
| [CephFS volumes, subvolume groups and subvolumes](storage/cephfs/subvolumes.md) | guide | CRITICAL |
| [Erasure-coded pools, profiles and FastEC optimizations](storage/erasure-coding.md) | guide | CAUTION |
| [PG autoscaler and balancer](storage/pg-autoscaler-and-balancer.md) | guide | CAUTION |
| [Pools, CRUSH rules and device classes](storage/pools-and-crush.md) | guide | CAUTION |
| [RBD block storage](storage/rbd/README.md) | index | SAFE |
| [RBD image encryption (LUKS, librbd)](storage/rbd/encryption.md) | guide | CRITICAL |
| [RBD images: create, features, resize and map](storage/rbd/images.md) | guide | CRITICAL |
| [RBD mirroring: journal-based and snapshot-based](storage/rbd/mirroring.md) | guide | CRITICAL |
| [RBD snapshots, protection and clones](storage/rbd/snapshots-and-clones.md) | guide | CRITICAL |
| [RBD trash, export, import and export-diff](storage/rbd/trash-export-import.md) | guide | CRITICAL |
| [RGW object storage](storage/rgw/README.md) | index | SAFE |
| [RGW bucket policies and public access block](storage/rgw/bucket-policy-and-public-access.md) | guide | CAUTION |
| [Deploy RGW with cephadm](storage/rgw/deploy-rgw.md) | guide | CAUTION |
| [RGW lifecycle, bucket versioning and object lock](storage/rgw/lifecycle-and-versioning.md) | guide | CAUTION |
| [RGW multisite: realms, zonegroups, zones and sync](storage/rgw/multisite.md) | guide | CAUTION |
| [Configure S3 clients for RGW: AWS CLI, s3cmd and boto3](storage/rgw/s3-clients.md) | guide | CAUTION |
| [RGW users, keys, buckets and quotas](storage/rgw/users-buckets-quotas.md) | guide | CAUTION |

## Kubernetes: ceph-csi and COSI

| Page | Type | Class |
|---|---|---|
| [Kubernetes storage and object buckets](kubernetes/README.md) | index | SAFE |
| [ceph-csi index](kubernetes/ceph-csi/README.md) | index | SAFE |
| [Advanced Ceph CSI features](kubernetes/ceph-csi/advanced.md) | guide | CAUTION |
| [ceph-csi architecture](kubernetes/ceph-csi/architecture.md) | reference | SAFE |
| [Ceph-side preparation for ceph-csi](kubernetes/ceph-csi/ceph-preparation.md) | guide | CAUTION |
| [ceph-csi compatibility](kubernetes/ceph-csi/compatibility.md) | reference | SAFE |
| [ceph-csi volume encryption and KMS](kubernetes/ceph-csi/encryption.md) | guide | CAUTION |
| [Connect Kubernetes to an external Ceph cluster](kubernetes/ceph-csi/external-cluster.md) | guide | CAUTION |
| [Install the ceph-csi CephFS driver with Helm](kubernetes/ceph-csi/install-cephfs.md) | sop | CAUTION |
| [Install ceph-csi from raw manifests](kubernetes/ceph-csi/install-manifests.md) | guide | CAUTION |
| [Install the ceph-csi RBD driver with Helm](kubernetes/ceph-csi/install-rbd.md) | sop | CAUTION |
| [Operate Ceph CSI](kubernetes/ceph-csi/operations.md) | guide | CAUTION |
| [Remove the ceph-csi driver and its volumes](kubernetes/ceph-csi/removal.md) | sop | CRITICAL |
| [Rook-managed or upstream ceph-csi](kubernetes/ceph-csi/rook-vs-upstream.md) | guide | CAUTION |
| [ceph-csi security: secrets, RBAC, pod security and key migration](kubernetes/ceph-csi/security.md) | guide | CRITICAL |
| [ceph-csi snapshots, restores and clones](kubernetes/ceph-csi/snapshots-and-clones.md) | guide | CAUTION |
| [ceph-csi StorageClass parameters](kubernetes/ceph-csi/storageclasses.md) | reference | CAUTION |
| [ceph-csi troubleshooting](kubernetes/ceph-csi/troubleshooting.md) | runbook | CAUTION |
| [Upgrade ceph-csi (v3.17.x to v3.18.2)](kubernetes/ceph-csi/upgrades.md) | sop | CAUTION |
| [ceph-csi volume expansion](kubernetes/ceph-csi/volume-expansion.md) | guide | CAUTION |
| [ceph-csi workload patterns](kubernetes/ceph-csi/workloads.md) | guide | SAFE |
| [COSI index](kubernetes/cosi/README.md) | index | SAFE |
| [Create COSI bucket claims and access secrets](kubernetes/cosi/bucket-claims.md) | guide | CAUTION |
| [Enable the Ceph COSI driver through Rook](kubernetes/cosi/ceph-cosi-driver.md) | guide | CAUTION |
| [Object storage for Kubernetes: S3 users, bucket claims, COSI](kubernetes/object-storage-s3-cosi.md) | guide | CRITICAL |

## APIs

| Page | Type | Class |
|---|---|---|
| [Ceph APIs: dashboard, RGW admin, S3, metrics and librados](api/README.md) | index | SAFE |
| [API automation examples](api/automation-examples.md) | guide | CAUTION |
| [Dashboard REST API](api/dashboard-rest-api.md) | reference | CAUTION |
| [librados bindings: C, C++ and Python](api/librados-bindings.md) | reference | CAUTION |
| [Prometheus metrics endpoints: mgr prometheus module and ceph-exporter](api/prometheus-metrics-api.md) | reference | CAUTION |
| [RGW Admin Ops API](api/rgw-admin-ops-api.md) | reference | CAUTION |
| [S3 API compatibility in RGW](api/s3-api.md) | reference | CAUTION |

## Security and accounts

| Page | Type | Class |
|---|---|---|
| [Security index](security/README.md) | index | CAUTION |
| [Audit logging and CVE tracking for Ceph releases](security/audit-and-cve-tracking.md) | guide | SAFE |
| [Authentication and permission troubleshooting](security/auth-troubleshooting.md) | reference | SAFE |
| [CephX users and capability profiles](security/cephx-users-and-caps.md) | reference | CAUTION |
| [Dashboard accounts, roles and login policy](security/dashboard-accounts.md) | guide | CAUTION |
| [Encryption at rest: dm-crypt OSDs, RGW SSE, RBD client-side encryption](security/encryption-at-rest.md) | guide | CAUTION |
| [Encryption in transit: msgr2 secure mode, RGW TLS, dashboard TLS](security/encryption-in-transit.md) | guide | CAUTION |
| [Hardening a Ceph cluster: network, keys, pools, dashboard and orchestration](security/hardening.md) | guide | CAUTION |
| [CephX key rotation: pending keys, auth rotate and upgrade rotation](security/key-rotation.md) | guide | CAUTION |
| [RGW identity and access: users, accounts, IAM, STS and bucket policies](security/rgw-identity-and-policies.md) | reference | CAUTION |

## Monitoring and performance

| Page | Type | Class |
|---|---|---|
| [Monitoring section index](monitoring/README.md) | index | SAFE |
| [Shipped Prometheus alert rules: groups, meaning and first response](monitoring/alerts.md) | reference | SAFE |
| [Benchmarking RADOS, RBD and RGW on a test pool](monitoring/benchmarking.md) | guide | CRITICAL |
| [Capacity planning: full ratios, raw versus usable space, and growth](monitoring/capacity-planning.md) | guide | SAFE |
| [Shipped Grafana dashboards and the cephadm monitoring stack](monitoring/dashboards.md) | reference | SAFE |
| [Logging: daemon logs, the cluster log, audit channel and debug levels](monitoring/logging.md) | guide | CAUTION |
| [Metrics guide: the ceph_* metrics used by the shipped dashboards and alerts](monitoring/metrics-guide.md) | reference | SAFE |
| [Performance tuning: mClock profiles, memory, BlueStore cache, scrubs and RGW threads](monitoring/performance-tuning.md) | guide | CAUTION |

## Networking

| Page | Type | Class |
|---|---|---|
| [Networking](networking/README.md) | index | SAFE |
| [Bonding, VLANs, bridges and MTU](networking/bonding-vlan-mtu.md) | guide | CAUTION |
| [Change the public network or monitor addresses](networking/change-public-network.md) | sop | CRITICAL |
| [Messenger v2 and connection modes](networking/msgr2-and-encryption.md) | reference | CAUTION |
| [Network design: public and cluster networks](networking/network-design.md) | reference | SAFE |
| [Network troubleshooting](networking/network-troubleshooting.md) | guide | SAFE |
| [Ports and firewall rules](networking/ports-and-firewall.md) | reference | CAUTION |
| [RDMA, RoCE, InfiniBand and DPDK](networking/rdma-roce.md) | reference | SAFE |

## Command cheatsheets

| Page | Type | Class |
|---|---|---|
| [Cheatsheets index](cheatsheets/README.md) | index | CAUTION |
| [Cheatsheet: ceph-volume and BlueStore tools on OSD hosts](cheatsheets/ceph-volume.md) | reference | CRITICAL |
| [Cheatsheet: cephadm and the orchestrator (ceph orch)](cheatsheets/cephadm-orch.md) | reference | CAUTION |
| [Cheatsheet: CephFS filesystems, MDS, subvolumes and client caps](cheatsheets/cephfs.md) | reference | CAUTION |
| [Cheatsheet: cluster status and health](cheatsheets/cluster-status.md) | reference | CAUTION |
| [Cheatsheet: configuration, debug levels, CephX auth and config-key](cheatsheets/config-and-auth.md) | reference | CAUTION |
| [Danger commands: destructive Ceph commands, their impact and safer alternatives](cheatsheets/danger-commands.md) | reference | CRITICAL |
| [Cheatsheet: OSD flags, weights and PG operations](cheatsheets/osd-pg.md) | reference | CAUTION |
| [Cheatsheet: pools, CRUSH rules and erasure-code profiles](cheatsheets/pools-crush.md) | reference | CAUTION |
| [Cheatsheet: rados object commands, usage and benchmarks](cheatsheets/rados.md) | reference | CRITICAL |
| [Cheatsheet: RBD images, snapshots, mirroring and client caps](cheatsheets/rbd.md) | reference | CAUTION |
| [Cheatsheet: RGW users, buckets, quotas, sync and housekeeping](cheatsheets/rgw.md) | reference | CAUTION |
