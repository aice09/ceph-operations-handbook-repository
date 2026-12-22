# Validation report

Checked 2026-12-23 on the commit that added this report. Every result below was observed, not assumed.

## How the content was verified

| Source | Version | Used for |
|---|---|---|
| Ceph source and docs | tag `v21.2.2` (Umbrella) | Commands (`src/mon/MonCommands.h`, `src/mgr/MgrCommands.h`), options (`src/common/options/`), cephadm and orchestrator (`src/pybind/mgr/`, `src/cephadm/`), rbd and radosgw-admin CLIs, dashboard `openapi.yaml`, alerts and dashboards (`monitoring/`) |
| Ceph docs | branch `main` | Release notes, CVE pages, OS recommendations, `releases.yml` |
| ceph-csi | `v3.18.2` | Kubernetes section and examples |
| Rook | `v1.21.5` | Rook comparison, COSI driver |
| external-snapshotter | `v8.7.1` | Snapshot CRDs |
| COSI | `v0.2.2` | Bucket CRDs |
| cephadm-ansible | `devel` | Automation page (no v5.0.3 tag checked) |
| Disposable 19.2.3 test cluster | earlier session only | Output labelled `Lab output (19.2.3)` in `docs/releases/` and `docs/sop/upgrades/`, and the earlier script runs |

**No cluster was used for the sections added on 2026-12-23** (installation, lifecycle, OSD, removal, runbooks, storage,
Kubernetes, API, security, monitoring, networking, cheatsheets). Their output blocks are all labelled
`Illustrative output`. No command was run against any real cluster.

## Automated checks

| Check | Command | Result |
|---|---|---|
| Doc standard: front matter, SOP and runbook headings, STOP gates, links and anchors, YAML/JSON fences, placeholders, secrets | `python3 tests/check_docs.py` | 204 files, 0 problems |
| Ceph commands in docs, examples and scripts | `python3 tests/check_ceph_commands.py` | 1176 commands, 0 problems; **prefix and option names only** (see limits) |
| Shell syntax | `bash -n` on every `*.sh` | pass |
| Shell lint | `shellcheck -x` on every `*.sh` | pass, no warnings |
| Python examples | `python3 -m py_compile examples/api/*.py` | pass |
| Kubernetes and Helm YAML | `yaml.safe_load_all`, plus `apiVersion`/`kind` on every object | 24 documents, 0 problems |
| Mermaid | every one of the 54 diagrams parsed with Mermaid 11 (`mermaid.parse` in Node with jsdom) | 54 parsed, 0 failed; a deliberately broken diagram was rejected, so the check works |
| Release tables vs upstream | `python3 scripts/update-releases.py --check` | current |
| Secret scan | CephX key, private key, AWS key patterns over the whole tree | no matches |
| Empty files | `find -type f -empty` | none |

Checker self-tests: an invalid `ceph pg 2.4 bogus` is still reported after the `pg PGID query` rule was added, and the
command checker flagged four deliberately wrong commands in its original self-test.

## Limits of this validation

- **Arguments were not validated** for `ceph` commands. Full validation needs `ceph_argparse`, which is not installed
  on this machine; downloading it was not permitted. Command prefixes and rbd/radosgw-admin option names were checked.
- **Squid and Tentacle** were checked through the 19.2.3 CLI tables and release notes only. Flags new in 20.2 or 21.2 are
  marked on the pages where it matters.
- **Mermaid** diagrams were parsed, not rendered: the headless browser download failed on this machine. A diagram
  that parses can still lay out badly.
- **Kubernetes manifests** were not checked with kubeconform or a dry run against an API server.
- **Scripts** ran against the 19.2.3 test cluster in the earlier session, with healthy, unreachable and
  maintenance-blocking cases. They have not been run since, and the final `column` → built-in `table` change was
  never run against a cluster.
- 102 points are marked `UNVERIFIED` in the pages; see [technical-issues.md](technical-issues.md).
