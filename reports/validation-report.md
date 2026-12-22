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
| COSI | `v0.2.2` | Bucket CRDs and the sidecar's accepted values |
| cephadm-ansible | `devel` | Automation page (no v5.0.3 tag checked) |
| Disposable 19.2.3 test cluster | earlier sessions only | Every block labelled `Lab output (19.2.3)`, and the earlier script runs |

### Where the captured output comes from

The sections were written twice in parallel: once in a session that had the 19.2.3 test cluster (commit `59d1d36`, kept
in history), and once from tagged source only. The source-checked version is the base. **149 blocks** of output
captured on the test cluster were then copied into it (76 pages) and are labelled `Lab output (19.2.3)`. The other 91
output blocks are `Illustrative output`.

Every one of the 149 blocks was traced back mechanically to a captured block, either in that session's pages or in the
pages from the first lab session (`1e58424`). The only edit allowed was replacing key material with `REPLACE_WITH_KEY`.
None is a relabelled illustrative block. Captured blocks that could not be matched to the command shown on the page
were left out rather than guessed.

The draft's prose was re-verified rather than trusted. Errors found in it and not carried over include
`ceph orch daemon rotate-key` (rejected by 21.2.2), `rbd trash purge schedule ls|rm` (the commands are `list|remove`), a
non-existent `rbd clone --rbd-default-clone-format` flag, `rados import FILE` (21.2.2 reads stdin), the COSI value
`KEY` (the sidecar accepts only `Key`), `osd_op_num_shards_hdd` given as 5 (it is 1 since 19.2.2), and benchmark
output that did not match the command shown.

No command was run against any real cluster while writing this handbook.

## Automated checks

| Check | Command | Result |
|---|---|---|
| Doc standard: front matter, SOP and runbook headings, STOP gates, links and anchors, YAML/JSON fences, placeholders, secrets | `python3 tests/check_docs.py` | 261 files, 0 problems |
| Ceph commands in docs, examples and scripts | `python3 tests/check_ceph_commands.py` | 1691 commands, 0 problems; **prefix and option names only** (see limits) |
| Shell syntax | `bash -n` on every `*.sh` | pass |
| Shell lint | `shellcheck -x` on every `*.sh` | pass, no warnings |
| Python examples | `python3 -m py_compile examples/api/*.py` | pass |
| Kubernetes and Helm YAML | `yaml.safe_load_all`, plus `apiVersion`/`kind` on every object | 59 documents, 0 problems |
| Mermaid | every one of the 66 diagrams parsed with Mermaid 11 (`mermaid.parse` in Node with jsdom) | 66 parsed, 0 failed; a deliberately broken diagram was rejected, so the check works |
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
- **Captured output is from 19.2.3**, an older Squid patch. Output on 19.2.8, 20.2.x or 21.2.x may differ in detail.
- **Scripts** ran against the 19.2.3 test cluster in the earlier session, with healthy, unreachable and
  maintenance-blocking cases. They have not been run since, and the final `column` → built-in `table` change was
  never run against a cluster.
- 167 points are marked `UNVERIFIED` in the pages; see [technical-issues.md](technical-issues.md).
