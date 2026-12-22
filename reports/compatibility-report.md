# Compatibility report

A one-page summary as of 2026-12-23. Each row links to the page that holds the evidence; that page wins if the two
ever disagree.

## Maintained Ceph releases

| Series | Latest patch | Status | Target EOL (estimate) | Detail |
|---|---|---|---|---|
| Umbrella 21.2 | 21.2.2 (2026-12-21) | Maintained | 2028-06-01 | [support matrix](../docs/releases/release-support-matrix.md) |
| Tentacle 20.2 | 20.2.6 (2026-12-21) | Maintained | 2027-06-01 | same |
| Squid 19.2 | 19.2.8 (2026-12-21) | Maintained; target EOL passed | 2026-12-02 | same |

Reef 18.2 and everything older are end of life. Full history: [release history](../docs/releases/release-history.md).

**Security floor:** 19.2.8, 20.2.6 or 21.2.2. Upgrading alone does not finish the CephX fix (CVE-2025-30156): keys
must also be migrated ([SOP](../docs/sop/upgrades/cephx-key-migration.md)).

## Upgrade paths

| From | To | Verdict |
|---|---|---|
| Reef 18 | Squid 19 or Tentacle 20 | Supported |
| Squid 19 | Tentacle 20 | Conditional: from 19.2.6 or later, the target must be 20.2.4 or later |
| Squid 19 or Tentacle 20 | Umbrella 21 | Conditional: every host x86-64-v3, Python 3.9+ on cephadm hosts; upstream has no "Upgrading from" section yet |
| Any | An earlier major release | Impossible in place |
| Any | Three or more majors ahead | Refused; use intermediate hops |

Full matrix: [decision matrix](../docs/sop/upgrades/decision-matrix.md) · [paths from old releases](../docs/releases/upgrade-paths.md).

## Hosts

| Requirement | Squid | Tentacle | Umbrella |
|---|---|---|---|
| Container base image | CentOS Stream 9 | CentOS Stream 9 | Rocky Linux 10 |
| x86 CPU level, official containers | x86-64-v2 | x86-64-v2 | **x86-64-v3** |
| Tested distributions (packages) | CentOS Stream 9, Ubuntu 22.04 | + Rocky 10 (20.2.2+), Ubuntu 24.04 (20.2.5+) | CentOS Stream 9 (ends first), Rocky 10, Ubuntu 22.04 and 24.04 |

Detail and the Debian rows: [support matrix → distributions](../docs/releases/release-support-matrix.md#distributions).

## Clients

| Client | Requirement | Detail |
|---|---|---|
| Kernel RBD and CephFS with `aes256k` keys | Linux 7.0 or a backport (RHEL/Rocky/Alma 9.8, 10.2; CentOS Stream 9 and 10 builds listed) | [kernel clients](../docs/releases/release-support-matrix.md#kernel-clients) |
| `mount.ceph`, `rbd device map` | `ceph-common` 19.2.6+ or 20.2.4+ | same |
| Older kernels | Keep `aes` keys until the kernel is updated; do not disallow `aes` | [CephX key migration](../docs/sop/upgrades/cephx-key-migration.md) |
| S3 clients | 19.2.6 and 20.2.4 broke presigned PUTs from several SDKs; skip those two patches | [upgrade compatibility](../docs/releases/upgrade-compatibility.md#breaking-changes-by-target) |
| RGW multisite | Set `rgw_sigv4_insecure` during mixed-version upgrades only | [upgrade compatibility](../docs/releases/upgrade-compatibility.md#rgw-multisite-and-cve-2026-54330) |

## Kubernetes

| Component | Version checked | Compatibility | Detail |
|---|---|---|---|
| ceph-csi | v3.18.2 | Kubernetes 1.34, 1.35, 1.36 (tested upstream) | [ceph-csi compatibility](../docs/kubernetes/ceph-csi/compatibility.md) |
| external-snapshotter | v8.7.1 | `snapshot.storage.k8s.io/v1` CRDs | [snapshots and clones](../docs/kubernetes/ceph-csi/snapshots-and-clones.md) |
| Rook | v1.21.5 | Ships ceph-csi v3.18.2 through ceph-csi-operator | [Rook vs upstream](../docs/kubernetes/ceph-csi/rook-vs-upstream.md) |
| COSI | v0.2.2 | `objectstorage.k8s.io/v1alpha1` | [COSI](../docs/kubernetes/cosi/README.md) |

## Features removed or deprecated

| Feature | Status | Since |
|---|---|---|
| FileStore | Unsupported | Reef 18.2 (deprecated in Quincy) |
| LevelDB mon/OSD stores | Removed | Quincy 17.2 |
| `restful` and `zabbix` mgr modules | Removed | Tentacle 20.2 |
| Cache tiering | Deprecated | Reef 18.2 |
| S3 Select | Disabled and deprecated | Umbrella 21.2.1 |
| STS Lite | Deprecated | Tentacle 20.2 |
| `ceph orch daemon rotate-key` | Documented, but rejected by the 21.2.2 code | — ([why](../docs/security/key-rotation.md)) |
