# Open technical issues

State on 2026-12-23. Three kinds: errors found in upstream documentation, points the handbook could not verify, and
known gaps.

## Errors and conflicts found in upstream documentation

Each was confirmed against tagged source. The handbook follows the source and says so on the page.

| Upstream doc | Problem | Handbook page |
|---|---|---|
| `doc/cephadm/operations.rst` (21.2.2) | Documents `ceph orch daemon rotate-key`; the 21.2.2 orchestrator rejects it ("key rotation by orchestrator not supported in this release", `src/pybind/mgr/cephadm/module.py`) | [key rotation](../docs/security/key-rotation.md) |
| `latest` docs, CVE-2025-30156 procedure | Uses `ceph auth rotate-pending`, which exists only on `main`, not in 19.2.8, 20.2.6 or 21.2.2 | [CephX key migration](../docs/sop/upgrades/cephx-key-migration.md) |
| `doc/rados/configuration/auth-config-ref.rst` (21.2.2) | `ceph-bluestore-tool set-label-key -v $COPIED_KEYRING` stores a file path, not the key (corrected on `main` with `ceph-authtool --print-key`) | [CephX key migration](../docs/sop/upgrades/cephx-key-migration.md) |
| `doc/releases/umbrella.rst` | No "Upgrading from" section | [upgrade paths](../docs/releases/upgrade-paths.md) |
| `releases.yml` | Squid still listed active after its target EOL (2026-12-02) | [support matrix](../docs/releases/release-support-matrix.md) |
| `doc/rados/operations/placement-groups.rst` (21.2.2) | Says `mon_target_pg_per_osd` defaults to 100; the option source and Umbrella notes say 200 | [autoscaler and balancer](../docs/storage/pg-autoscaler-and-balancer.md) |
| `doc/man/8/cephadm.rst` (21.2.2) | Omits `--zap-osds` and `--keep-logs` for `rm-cluster`, which exist in `src/cephadm/cephadm.py` | [purge cluster](../docs/sop/removal/purge-cluster.md) |
| `doc/rados/operations/add-or-rm-mons.rst` | Uses deprecated `ceph mon remove` | [remove a monitor](../docs/sop/removal/remove-monitor.md) |
| `doc/radosgw/msgr2.rst` | `generate-minimal-config`; the command is `generate-minimal-conf` | [msgr2 and encryption](../docs/networking/msgr2-and-encryption.md) |
| `doc/radosgw/` vs 19.2.3 help | `zone delete` (21.2.2 command table) vs `zone rm` (19.2.3 help) | [remove RGW](../docs/sop/removal/remove-rgw.md) |
| `doc/cephadm/install.rst` | Uses `--conf`; the option is `--config` (works only through prefix matching) | [bootstrap](../docs/sop/installation/cephadm-bootstrap.md) |
| ceph-csi `docs/capabilities.md` (v3.18.2) | RBD user creation example is missing a `\` after the osd line, so the mon cap is never applied | [ceph preparation](../docs/kubernetes/ceph-csi/ceph-preparation.md) |
| ceph-csi chart README (v3.18.2) | Says the nodeplugin image tag defaults to `canary`; `values.yaml` says `v3.18.2` | [install RBD](../docs/kubernetes/ceph-csi/install-rbd.md) |
| ceph-csi examples and snapshot docs | `v1alpha1` snapshot references, old feature gates, snapshotter v5.0.1 install script; Kubernetes minimum given as 1.17 vs 1.20 in the snapshotter README | [snapshots and clones](../docs/kubernetes/ceph-csi/snapshots-and-clones.md) |
| ceph-csi `resource-cleanup.md` | Literal `csi.volume.omapval` placeholder in step 4a | [removal](../docs/kubernetes/ceph-csi/removal.md) |
| ceph-csi upgrade doc | Stale "v3.12 to v3.13" introduction | [upgrades](../docs/kubernetes/ceph-csi/upgrades.md) |
| external-snapshotter v8.7.1 | Manifests reference v8.6.0 images | [snapshots and clones](../docs/kubernetes/ceph-csi/snapshots-and-clones.md) |
| Rook COSI examples (v1.21.5) | Lowercase `s3` / `KEY` where the CRD enums are `S3` / `Key` | [bucket claims](../docs/kubernetes/cosi/bucket-claims.md) |
| Rook CSI troubleshooting | Inline `--key=` in an `rbd ls` example (not copied into the handbook) | — |
| `doc/releases/squid.rst` vs `reef.rst` | Reef says FileStore is unsupported; the Squid notes only warn (`OSD_FILESTORE`) | [FileStore to BlueStore](../docs/sop/osd/filestore-to-bluestore.md) |

## Points not verified

Each page explains what is unknown and how to check it. Most fall into four groups:

1. **Squid and Tentacle flag details.** Pages were checked against the 21.2.2 source; older releases were checked
   through 19.2.3 CLI tables and release notes only.
2. **Runtime behaviour** that only a cluster shows: output formats, timings, defaults on a running daemon.
3. **Components whose source was not cloned:** the mgr `prometheus`, `balancer`, `dashboard` (except `openapi.yaml`)
   and `crash` modules, and `src/common/subsys.h` (debug options).
4. **Kubernetes driver details** not stated in the ceph-csi or Rook sources.

| Page | Markers | First point |
|---|---|---|
| [api/librados-bindings.md](../docs/api/librados-bindings.md) | 1 | that `rados.Rados` in 21.2.2 accepts a `rados_id` argument. The upstream example does not use it, and the si… |
| [api/prometheus-metrics-api.md](../docs/api/prometheus-metrics-api.md) | 1 | the exact set of metric names and labels in 21.2.2. The page [Prometheus module](https://docs.ceph.com/en/um… |
| [api/rgw-admin-ops-api.md](../docs/api/rgw-admin-ops-api.md) | 1 | the full error-code table for Admin Ops on 21.2.2. The upstream page describes each call's response fields; … |
| [cheatsheets/cephadm-orch.md](../docs/cheatsheets/cephadm-orch.md) | 1 | whether `orch daemon rotate-key` works on Squid or Tentacle. The upstream cephadm operations page documents … |
| [cheatsheets/danger-commands.md](../docs/cheatsheets/danger-commands.md) | 1 | the exact recovery timing is not stated in the sources. \| Use the [CephX key migration SOP](../sop/upgrades/c… |
| [cheatsheets/pools-crush.md](../docs/cheatsheets/pools-crush.md) | 1 | the docs do not state that `nodelete` makes `osd pool rm` refuse; confirm in the   monitor source (not in this… |
| [kubernetes/ceph-csi/ceph-preparation.md](../docs/kubernetes/ceph-csi/ceph-preparation.md) | 2 | whether ceph-csi accepts msgr2 addresses in the `monitors` list (`[v2:…]` form) for v3.18.2. The sources show … |
| [kubernetes/ceph-csi/compatibility.md](../docs/kubernetes/ceph-csi/compatibility.md) | 2 | the exact Ceph client patch level inside the v3.18.2 image. The sources pin the repository, not the   package … |
| [kubernetes/ceph-csi/encryption.md](../docs/kubernetes/ceph-csi/encryption.md) | 4 | beyond the example: the sources do not describe its behaviour. \| `examples/kms/vault/kms-config.yaml` \| \| `… |
| [kubernetes/ceph-csi/install-cephfs.md](../docs/kubernetes/ceph-csi/install-cephfs.md) | 1 | in these sources).  … |
| [kubernetes/ceph-csi/install-rbd.md](../docs/kubernetes/ceph-csi/install-rbd.md) | 1 | the Pod Security Admission label for the   namespace is not defined in these sources; check the policy in your… |
| [kubernetes/ceph-csi/rook-vs-upstream.md](../docs/kubernetes/ceph-csi/rook-vs-upstream.md) | 2 | here: the caps are not in the Rook documentation or example manifests   in the tag; check them in the Rook ope… |
| [kubernetes/ceph-csi/security.md](../docs/kubernetes/ceph-csi/security.md) | 2 | in these sources. - `deploy/scc.yaml` is an OpenShift SecurityContextConstraints example. It allows host netwo… |
| [kubernetes/ceph-csi/snapshots-and-clones.md](../docs/kubernetes/ceph-csi/snapshots-and-clones.md) | 1 | whether the v8.7.1 CRDs and controller work with the v8.6.0 sidecar; the sources do not test that pairing. … |
| [kubernetes/ceph-csi/storageclasses.md](../docs/kubernetes/ceph-csi/storageclasses.md) | 1 | whether v3.18.2 reads them from the StorageClass as well. Use the VolumeAttributesClass path shown in the exam… |
| [kubernetes/ceph-csi/volume-expansion.md](../docs/kubernetes/ceph-csi/volume-expansion.md) | 1 | in these sources which release made the feature   GA, so check the Kubernetes release notes for your version. … |
| [kubernetes/ceph-csi/workloads.md](../docs/kubernetes/ceph-csi/workloads.md) | 1 | for your volume sizes).  … |
| [kubernetes/cosi/bucket-claims.md](../docs/kubernetes/cosi/bucket-claims.md) | 1 | whether the Rook driver v1.21.5 accepts `S3` and `Key`, or only the lowercase and uppercase forms in Rook's … |
| [kubernetes/cosi/ceph-cosi-driver.md](../docs/kubernetes/cosi/ceph-cosi-driver.md) | 1 | the minimum RGW user and bucket capabilities that the Ceph COSI driver v0.1.4 needs. Check the driver source… |
| [monitoring/alerts.md](../docs/monitoring/alerts.md) | 2 | page path; the 21.2.2 tree has `doc/nvmeof/` without an index file). \| \| `NVMeoFTooManySubsystems` \| 1m \| … |
| [monitoring/benchmarking.md](../docs/monitoring/benchmarking.md) | 2 | the exact default object size and the defaults for `-b` and `-t` on Umbrella 21.2.x. The man page states the p… |
| [monitoring/dashboards.md](../docs/monitoring/dashboards.md) | 3 | the exact service names `prometheus`, `alertmanager` and `node-exporter` in `ceph orch apply`. Confirm with `c… |
| [monitoring/logging.md](../docs/monitoring/logging.md) | 2 | path for cephadm; check the daemon's `ceph orch ps` output). \| \| Standard error \| `log_to_stderr` \| true \… |
| [monitoring/metrics-guide.md](../docs/monitoring/metrics-guide.md) | 2 | until you see it on `/metrics`.  … |
| [networking/change-public-network.md](../docs/networking/change-public-network.md) | 1 | the cephadm procedure in upstream was tested on Ceph 18.2.1 (Reef) in February 2024, as the upstream page sa… |
| [networking/network-design.md](../docs/networking/network-design.md) | 2 | kernel client IPv6 support per release. The bootstrap source cites a tracker issue (49581) for kernel client… |
| [networking/network-troubleshooting.md](../docs/networking/network-troubleshooting.md) | 2 | the exact JSON field names printed by `ceph osd find` on this release. Run it on a test cluster and confirm … |
| [networking/ports-and-firewall.md](../docs/networking/ports-and-firewall.md) | 1 | the port list inside the firewalld services `ceph` and `ceph-mon`. These definitions ship with the firewalld… |
| [releases/upgrade-paths.md](../docs/releases/upgrade-paths.md) | 1 | the Umbrella release notes have no "Upgrading from" section as of 2026-12-22. Squid → Umbrella and Tentacle … |
| [runbooks/auth-failure.md](../docs/runbooks/auth-failure.md) | 1 | the exact caps profiles in the 21.2.2 source tree for each client role. Confirm with the service's documenta… |
| [runbooks/degraded-recovery.md](../docs/runbooks/degraded-recovery.md) | 1 | the defaults of `osd_max_backfills` and `osd_recovery_max_active` on Squid, Tentacle and Umbrella. Read them… |
| [runbooks/mon-store-recovery.md](../docs/runbooks/mon-store-recovery.md) | 2 | the `ceph tell mon.* backup` command that the release notes mention, and the exact behaviour of the `ceph-mo… |
| [security/audit-and-cve-tracking.md](../docs/security/audit-and-cve-tracking.md) | 5 | the file name is derived from the   option default, not from a captured log. Check it on a monitor host. … |
| [security/cephx-users-and-caps.md](../docs/security/cephx-users-and-caps.md) | 3 | daemon types \| Remote peer user in the [mirroring guide](https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/… |
| [security/encryption-at-rest.md](../docs/security/encryption-at-rest.md) | 2 | whether an existing unencrypted OSD can be converted in place. The sources here do   not describe a conversion… |
| [security/encryption-in-transit.md](../docs/security/encryption-in-transit.md) | 1 | how open connections are   treated when the option changes. Check the monitor and … |
| [security/key-rotation.md](../docs/security/key-rotation.md) | 2 | the exact behaviour of the old key during the window between `get-or-create-pending` and `commit-pending` (whe… |
| [sop/installation/ansible-automation.md](../docs/sop/installation/ansible-automation.md) | 1 | the variable defaults in `devel` may not match the v5.0.3 release. In particular the role default `ceph_defa… |
| [sop/installation/cephadm-bootstrap.md](../docs/sop/installation/cephadm-bootstrap.md) | 2 | the release names `tentacle` and `squid` for `--release`. Confirm with `cephadm add-repo --release <name>` o… |
| [sop/installation/package-based-install.md](../docs/sop/installation/package-based-install.md) | 1 | the full manual deployment sequence (monitor `mkfs`, keyring creation, OSD `ceph-volume` steps) was not exec… |
| [sop/installation/planning-and-hardware.md](../docs/sop/installation/planning-and-hardware.md) | 1 | jumbo frames (MTU 9000) are not covered by the Ceph documentation in the checked source. Choose the MTU with… |
| [sop/lifecycle/certificate-renewal.md](../docs/sop/lifecycle/certificate-renewal.md) | 2 | `certmgr` is checked against Umbrella 21.2.2 only. The Tentacle 20.2.x and Squid 19.2.x command set and defa… |
| [sop/lifecycle/configuration-changes.md](../docs/sop/lifecycle/configuration-changes.md) | 1 | the `config set ... --force` behaviour is not described in the checked documentation. Do not use it until it… |
| [sop/lifecycle/daily-weekly-checks.md](../docs/sop/lifecycle/daily-weekly-checks.md) | 1 | the JSON fields the scripts read on Squid and Tentacle clusters, and the exact output of each check. Run eac… |
| [sop/lifecycle/host-maintenance-mode.md](../docs/sop/lifecycle/host-maintenance-mode.md) | 1 | the behaviour of the `host-maintenance` cephadm subcommand in Squid 19.2.x and Tentacle 20.2.x. Check the re… |
| [sop/lifecycle/restart-daemons.md](../docs/sop/lifecycle/restart-daemons.md) | 1 | the unit names for `ceph-mgr@` and `ceph-mds@` on package-based clusters are not written in the checked docu… |
| [sop/lifecycle/rolling-reboot.md](../docs/sop/lifecycle/rolling-reboot.md) | 1 | whether the group flags behave the same way in Squid 19.2.x and Tentacle 20.2.x. Check `ceph osd set-group --h… |
| [sop/lifecycle/scale-out.md](../docs/sop/lifecycle/scale-out.md) | 1 | the mClock profile defaults and the `osd_max_backfills` interaction in Squid 19.2.x and Tentacle 20.2.x. Che… |
| [sop/osd/add-osd.md](../docs/sop/osd/add-osd.md) | 1 | whether every OSD specification field in section 9 exists in Squid 19.2.x and Tentacle 20.2.x. Check with `c… |
| [sop/osd/bluestore-db-wal.md](../docs/sop/osd/bluestore-db-wal.md) | 1 | so use it with the OSD stopped).  … |
| [sop/osd/device-health.md](../docs/sop/osd/device-health.md) | 1 | the `ceph device` subcommands for scraping, monitoring, prediction and `check-health`, and the `mgr/devicehe… |
| [sop/osd/filestore-to-bluestore.md](../docs/sop/osd/filestore-to-bluestore.md) | 1 | whether any Tentacle 20.2.x or Umbrella 21.2.x release still starts an existing FileStore OSD. The 21.2.2 do… |
| [sop/osd/osd-flags-and-weights.md](../docs/sop/osd/osd-flags-and-weights.md) | 1 | the exact command that re-enables a stopped balancer (`ceph balancer on` is used in common practice but does… |
| [sop/osd/osd-memory.md](../docs/sop/osd/osd-memory.md) | 1 | whether the cephadm defaults above are the same on Squid 19.2.x and Tentacle 20.2.x. Check the `cephadm` man… |
| [sop/removal/purge-cluster.md](../docs/sop/removal/purge-cluster.md) | 1 | the flags of `cephadm rm-cluster` in Squid 19.2.x and Tentacle 20.2.x. Run `cephadm rm-cluster --help` on ea… |
| [sop/removal/remove-cephfs.md](../docs/sop/removal/remove-cephfs.md) | 2 | the `ceph fs volume rm` behaviour in Squid 19.2.x and Tentacle 20.2.x, and whether it needs the pool delete … |
| [sop/removal/remove-host.md](../docs/sop/removal/remove-host.md) | 1 | Squid and Tentacle signatures for these flags. Check `ceph orch host rm --help` on the target cluster.  … |
| [sop/removal/remove-manager-or-service.md](../docs/sop/removal/remove-manager-or-service.md) | 1 | the `unmanaged` spec field and the service names of Squid and Tentacle. Check `ceph orch ls` output on the t… |
| [sop/removal/remove-monitor.md](../docs/sop/removal/remove-monitor.md) | 1 | whether `ceph mon rm` is accepted by Squid 19.2.x and Tentacle 20.2.x in the same form. Check `ceph mon rm -… |
| [sop/removal/remove-osd.md](../docs/sop/removal/remove-osd.md) | 2 | Squid 19.2.x and Tentacle 20.2.x are not checked here. Run `ceph orch osd rm --help` on the cluster before y… |
| [sop/removal/remove-pool.md](../docs/sop/removal/remove-pool.md) | 1 | whether Squid 19.2.x and Tentacle 20.2.x use the same default for `mon_allow_pool_delete`. Check with `ceph … |
| [sop/removal/remove-rbd-image.md](../docs/sop/removal/remove-rbd-image.md) | 1 | the `rbd` CLI is checked against the documentation, not against the `src/tools/rbd` source, which is not in … |
| [sop/removal/remove-rgw.md](../docs/sop/removal/remove-rgw.md) | 1 | the `radosgw-admin` commands are checked against the documentation only in this handbook; the RGW source is … |
| [storage/cephfs/subvolumes.md](../docs/storage/cephfs/subvolumes.md) | 1 | the exact clone-cancel cleanup sequence on 21.2.2. The doc example shows `cancel` followed by `status`; conf… |
| [storage/erasure-coding.md](../docs/storage/erasure-coding.md) | 1 | whether `stripe_width` on an optimized pool shows the 16 KB value. Create a test pool with the flag, then co… |
| [storage/pg-autoscaler-and-balancer.md](../docs/storage/pg-autoscaler-and-balancer.md) | 1 | the exact effect of `ceph config rm` on `mon_target_pg_per_osd` in a cluster that has both a global and a mo… |
| [storage/rbd/mirroring.md](../docs/storage/rbd/mirroring.md) | 1 | whether `rbd mirror pool peer bootstrap create` writes the token to stdout or needs an explicit output path … |
| [storage/rbd/trash-export-import.md](../docs/storage/rbd/trash-export-import.md) | 1 | whether `import-diff` in 21.2.2 creates the `snap2` snapshot on the target by itself, or only applies the da… |
| [storage/rgw/deploy-rgw.md](../docs/storage/rgw/deploy-rgw.md) | 1 | the HTTP status and body of an anonymous request to the root on 21.2.2. Confirm on a lab gateway before using … |
| [storage/rgw/lifecycle-and-versioning.md](../docs/storage/rgw/lifecycle-and-versioning.md) | 3 | which individual rule elements (for example `NoncurrentVersionExpiration`, `Transition` and `ExpiredObjectDe… |
| [storage/rgw/s3-clients.md](../docs/storage/rgw/s3-clients.md) | 1 | which AWS CLI checksum behaviour a given 21.2.2 gateway expects. Test a multipart upload with the client ver… |
| [examples/api/README.md](../examples/api/README.md) | 1 | refers to the `rados_id` point on the librados page… |

## Known gaps

- **No test cluster** for the sections added on 2026-12-23. Run each procedure on a disposable cluster before
  production use, and change `Illustrative output` to `Lab output` when it was really captured.
- **Argument-level checking** of `ceph` commands needs `python3-ceph-argparse` (see [validation](validation-report.md)).
- Some runbooks restart OSD, MDS or RGW daemons with `ceph orch`, which needs a working manager. The manager and
  monitor runbooks use host-level `cephadm` commands instead.
- cephadm-ansible was read at `devel`, not at the v5.0.3 tag.
- The scripts were last run against a cluster in the earlier session; the final `column` → `table` change was not.
