# Coverage report

Each requirement of the original specification, where it is covered, and what is still open. State on 2026-12-23.

**Totals:** 187 pages under `docs/` (53 SOPs, 27 runbooks, 35 reference, 51 guides, 21 indexes), 41 pages
classified CRITICAL, 66 Mermaid diagrams, 149 blocks of output captured on a 19.2.3 test cluster, 10 Bash tools plus
the release generator, 5 templates, 48 example files.

| # | Requirement | Where | Status |
|---|---|---|---|
| 1 | Release history Argonaut → latest, support matrix, numbering, compatibility, paths | [docs/releases/](../docs/releases/README.md) | Done. Tables generated from upstream `releases.yml`; CI checks weekly that they are current |
| 2 | Installation SOPs | [docs/sop/installation/](../docs/sop/installation/README.md) | Done. Manual package deployment is outlined and marked UNVERIFIED in detail |
| 3 | Removal SOPs with confirmation gates | [docs/sop/removal/](../docs/sop/removal/README.md) | Done. Every destructive page has a `STOP — CONFIRM` checklist |
| 4 | Upgrade SOPs: paths, checks, cephadm, packages, per daemon, staggered, multi-release, failure, interruption, rollback, downgrade limits, decision matrix | [docs/sop/upgrades/](../docs/sop/upgrades/README.md), [upgrade paths](../docs/releases/upgrade-paths.md) | Done |
| 5 | CLI cheatsheets | [docs/cheatsheets/](../docs/cheatsheets/README.md) | Done, with each command's class and a dangerous-commands page |
| 6 | Lifecycle SOPs | [docs/sop/lifecycle/](../docs/sop/lifecycle/README.md) | Done |
| 7 | Disk and OSD management | [docs/sop/osd/](../docs/sop/osd/README.md) | Done |
| 8 | Recovery and DR runbooks | [docs/runbooks/](../docs/runbooks/README.md) | Done: 26 runbooks plus a symptom index, including power failure, network partition, host failure, multiple OSD failures and accidental deletion |
| 9 | Storage administration | [docs/storage/](../docs/storage/README.md) | Done: pools, CRUSH, EC, RBD, CephFS, RGW |
| 10 | Accounts and security | [docs/security/](../docs/security/README.md) | Done |
| 11 | APIs | [docs/api/](../docs/api/README.md), [examples/api/](../examples/api/README.md) | Done. Prometheus metric names rest on the shipped alerts and dashboards, not on module source |
| 12 | Kubernetes ceph-csi (detailed) and COSI/S3 | [docs/kubernetes/](../docs/kubernetes/README.md), [examples/kubernetes/](../examples/kubernetes/README.md) | Done: 20 ceph-csi pages, 3 COSI pages, an S3/COSI overview, 39 manifests |
| 13 | Monitoring and performance | [docs/monitoring/](../docs/monitoring/README.md) | Done |
| 14 | Networking | [docs/networking/](../docs/networking/README.md) | Done |
| 15 | Safe Bash scripts (10 kinds) | [scripts/](../README.md#scripts) | Done: read-only, dependency checks, logging, exit codes 0/1/2/3, `--help`, no credentials |
| 16 | SOP template: 15 sections, classes, stop-and-confirm | [templates/sop-template.md](../templates/sop-template.md) | Done; enforced by `tests/check_docs.py` |
| 17 | README, TOC, indexes, Mermaid, templates, cross-references, metadata | [README](../README.md), [docs/index.md](../docs/index.md), [SOP index](../docs/sop/README.md), [troubleshooting index](../docs/runbooks/README.md), [templates/](../templates/) | Done. All internal links and anchors resolve |
| 18 | Engineering standards | [CONTRIBUTING.md](../CONTRIBUTING.md), `tests/` | Done |
| 19 | Validation: shell, links, commands, YAML, Mermaid | [validation report](validation-report.md) | Done, with the limits listed there |
| 20 | Compatibility and coverage reports | [compatibility](compatibility-report.md), this page | Done |

## Open work

1. **Run the procedures on a disposable cluster.** 149 individual outputs were captured on a 19.2.3 test cluster,
   but most procedures were not executed end to end, and nothing was run on 19.2.8, 20.2.x or 21.2.x.
2. **Resolve the 167 UNVERIFIED points** listed in [technical issues](technical-issues.md). Most need a Squid or
   Tentacle cluster, or the mgr module sources that were not cloned.
3. **Argument-level command checking** with `python3-ceph-argparse` installed.
4. **Render the Mermaid diagrams** in a browser to check their layout; they currently only parse.
5. **Validate the Kubernetes manifests** with kubeconform or a server-side dry run.
