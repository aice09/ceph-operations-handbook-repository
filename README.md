# Ceph Operations Handbook

A production operations reference for Ceph, covering the whole lifecycle: plan, install, run, monitor, troubleshoot,
upgrade, remove and recover. It is written for storage engineers and SREs who run Ceph on cephadm, on packages, or under
Kubernetes with ceph-csi.

**Versions covered:** Squid 19.2, Tentacle 20.2 and Umbrella 21.2, the three maintained series as of 2026-12-23. The
[release history](docs/releases/release-history.md) goes back to Argonaut (2012), and the
[upgrade paths](docs/releases/upgrade-paths.md) cover getting off end-of-life releases.

> **Read before using any page.** Every command was checked against tagged upstream source and documentation, not
> written from memory. Most procedures have **not** been run end to end on a test cluster. Wherever something could
> not be confirmed, the page says `UNVERIFIED` and explains how to check it. Rehearse on a staging cluster first.
> See [reports/validation-report.md](reports/validation-report.md).

## Start here

| I want to… | Go to |
|---|---|
| Find any page | [Documentation index](docs/index.md) |
| Run a planned change | [SOP index](docs/sop/README.md) |
| Fix something broken now | [Troubleshooting index](docs/runbooks/README.md) |
| Know which release to run | [Ceph releases](docs/releases/README.md) · [support matrix](docs/releases/release-support-matrix.md) |
| Plan an upgrade | [Upgrade decision matrix](docs/sop/upgrades/decision-matrix.md) → [upgrades](docs/sop/upgrades/README.md) |
| Connect Kubernetes | [ceph-csi](docs/kubernetes/ceph-csi/README.md) · [COSI](docs/kubernetes/cosi/README.md) |
| Look up a command | [Cheatsheets](docs/cheatsheets/README.md) · [dangerous commands](docs/cheatsheets/danger-commands.md) |
| Check a cluster | [`scripts/`](#scripts) |

```mermaid
flowchart LR
  P[Plan] --> I[Install]
  I --> O[Operate]
  O --> M[Monitor]
  M --> T{Problem?}
  T -- yes --> R[Runbooks]
  R --> O
  T -- no --> U[Upgrade]
  U --> O
  O --> X[Remove or decommission]
  R --> D[Disaster recovery]
```

## Contents

| Section | What is in it |
|---|---|
| [Releases](docs/releases/README.md) | Every series with dates, EOL and headline changes; support matrix; version numbering; upgrade compatibility and paths |
| [Installation](docs/sop/installation/README.md) | Planning and hardware, cephadm bootstrap, hosts and services, package installs, cephadm-ansible, adoption, air-gapped installs |
| [Lifecycle](docs/sop/lifecycle/README.md) | Host maintenance mode, rolling reboots, daemon restarts, configuration changes, scale-out, certificates, routine checks |
| [Disks and OSDs](docs/sop/osd/README.md) | Add, replace and recreate OSDs; BlueStore DB/WAL; flags and weights; memory; FileStore migration; device health |
| [Upgrades](docs/sop/upgrades/README.md) | Decision matrix, pre-checks, cephadm and package upgrades, CephX `aes256k` key migration, failure recovery, downgrade limits |
| [Removal](docs/sop/removal/README.md) | OSDs, hosts, monitors, services, pools, filesystems, RGW, RBD images, whole clusters, each behind confirmation gates |
| [Runbooks](docs/runbooks/README.md) | OSD down, inactive and inconsistent PGs, unfound objects, slow ops, full clusters, monitor quorum and store recovery, auth, MDS, RGW, disaster recovery |
| [Storage](docs/storage/README.md) | Pools, CRUSH, erasure coding, autoscaler and balancer; [RBD](docs/storage/rbd/README.md), [CephFS](docs/storage/cephfs/README.md), [RGW](docs/storage/rgw/README.md) |
| [Kubernetes](docs/kubernetes/README.md) | ceph-csi RBD and CephFS: architecture, compatibility, install, StorageClasses, snapshots, encryption, security, upgrades, troubleshooting; COSI buckets |
| [APIs](docs/api/README.md) | Dashboard REST API, RGW Admin Ops, S3, Prometheus metrics, librados bindings |
| [Security](docs/security/README.md) | CephX users and caps, key rotation, encryption at rest and in transit, hardening, RGW identity, CVE tracking |
| [Monitoring](docs/monitoring/README.md) | Metrics, shipped alerts, dashboards, logging, tuning, benchmarking, capacity planning |
| [Networking](docs/networking/README.md) | Network design, ports and firewalls, msgr2 and encryption, troubleshooting, changing the public network |
| [Cheatsheets](docs/cheatsheets/README.md) | Commands by area, each with what it does and its class |

## Safety model

Every page states its class, which is the most dangerous command on it:

| Class | Meaning |
|---|---|
| **SAFE** | Read-only. |
| **CAUTION** | Changes state; can be undone. |
| **CRITICAL** | Destructive, or can cause data loss or an outage. Has a `STOP — CONFIRM` checklist before the first destructive step. |

Rules the whole handbook follows:

- `HEALTH_OK` alone never authorises maintenance: also check `ok-to-stop`, redundancy, capacity and clients.
- Destructive recovery (marking objects lost, removing PG copies, rebuilding a monitor store) is only recommended
  after named evidence has been collected, and the page states what data can be lost.
- Every rollback limit is stated. Major Ceph upgrades cannot be undone ([why](docs/sop/upgrades/downgrade-limitations.md)).
- No credentials appear anywhere. Manifests use `REPLACE_WITH_…`, and scripts read keys from the normal Ceph keyring
  or from environment variables.
- Kubernetes never uses `client.admin`: ceph-csi gets least-privilege users.

## Scripts

Read-only health and inventory tools. Each one checks its dependencies, logs to stderr (and to `LOG_FILE` if set), and
uses the same exit codes: `0` OK, `1` warning, `2` critical, `3` could not check. They use your normal `ceph` config and
keyring; nothing is hard-coded. Run any of them with `--help`.

| Script | What it reports |
|---|---|
| [cluster-health.sh](scripts/cluster-health.sh) | Health checks, quorum, OSDs, PGs, flags, crashes, mixed versions |
| [osd-inventory.sh](scripts/osd-inventory.sh) | Every OSD with host, class, state, weights, use, PGs and version (`--csv`) |
| [disk-inventory.sh](scripts/disk-inventory.sh) | Devices, the daemons on them, and predicted wear |
| [pool-inventory.sh](scripts/pool-inventory.sh) | Pools, with warnings for risky size and min_size settings |
| [pg-health.sh](scripts/pg-health.sh) | PG states, stuck PGs, recovery progress |
| [capacity-report.sh](scripts/capacity-report.sh) | Raw and pool capacity, fullest OSDs, whether a host failure fits |
| [pre-maintenance-check.sh](scripts/pre-maintenance-check.sh) | Go / no-go before stopping OSDs or a host (`--host`, `--osd`) |
| [post-maintenance-check.sh](scripts/post-maintenance-check.sh) | Confirms recovery and leftover flags after maintenance (`--wait`) |
| [osd-diagnostics.sh](scripts/osd-diagnostics.sh) | Evidence for one OSD: state, peers, latency, crashes, kernel log, SMART |
| [collect-incident.sh](scripts/collect-incident.sh) | One archive of cluster and host evidence for an incident, with secrets redacted |
| [update-releases.py](scripts/update-releases.py) | Regenerates the release tables from upstream (`--check` exits 1 if stale) |

```bash
scripts/pre-maintenance-check.sh --host ceph-osd-01
LOG_FILE=/var/log/ceph-checks.log scripts/cluster-health.sh || echo "status $?"
```

## Templates

[SOP](templates/sop-template.md) · [change request](templates/change-request.md) ·
[maintenance plan](templates/maintenance-plan.md) · [incident report](templates/incident-report.md) ·
[postmortem](templates/postmortem.md)

## Repository layout

```text
.
├── README.md                 this page
├── CONTRIBUTING.md           documentation standard
├── docs/
│   ├── index.md              every page, by section
│   ├── releases/             release history, support matrix, compatibility, upgrade paths
│   ├── sop/                  installation, lifecycle, osd, upgrades, removal (SOP index: sop/README.md)
│   ├── runbooks/             troubleshooting and recovery (index: runbooks/README.md)
│   ├── storage/              pools, CRUSH, EC; rbd/, cephfs/, rgw/
│   ├── kubernetes/           ceph-csi/, cosi/
│   ├── api/  security/  monitoring/  networking/  cheatsheets/
├── examples/
│   ├── api/                  runnable API examples (credentials from environment variables)
│   └── kubernetes/           ceph-csi and COSI manifests and Helm values
├── scripts/                  read-only Bash tools and the release-table generator
├── templates/                SOP, change, maintenance, incident, postmortem
├── reports/                  compatibility, coverage, validation and open technical issues
├── tests/                    documentation and command checks
└── .github/workflows/        CI running the checks
```

## Checks

```bash
python3 tests/check_docs.py            # front matter, SOP and runbook structure, links, anchors, YAML/JSON, secrets
python3 tests/check_ceph_commands.py   # every ceph/rbd/rados/radosgw-admin command against real CLI tables
shellcheck -x scripts/*.sh
python3 scripts/update-releases.py --check
```

CI runs these on every push. The release check also runs weekly, so the tables don't drift from upstream.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md). In short: cite a released upstream tag for every command, label output as
captured or illustrative, mark anything unconfirmed as `UNVERIFIED`, and keep the checks green.
