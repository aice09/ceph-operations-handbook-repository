---
title: "Ceph releases"
doc_type: index
classification: SAFE
applies_to: "all Ceph releases"
deployment: "any"
verified: "2026-12-22"
---

# Ceph releases

<!-- GENERATED:verified -->
Tables generated 2026-12-23 from upstream `releases.yml`.
<!-- END -->

| Page | Use it to |
|---|---|
| [Release history](release-history.md) | Look up any series from Argonaut (2012) on: dates, last patch, EOL, headline changes. |
| [Support matrix](release-support-matrix.md) | See what is maintained now, on which distributions and hosts. |
| [Version numbering](version-numbering.md) | Tell a stable build from a release candidate or development build. |
| [Upgrade compatibility](upgrade-compatibility.md) | Check breaking changes, client and daemon compatibility before planning. |
| [Upgrade paths](upgrade-paths.md) | Find the hops from an old release to a maintained one. |

## Which release to run

- **New cluster:** the newest patch of the newest or second-newest maintained series. Check CPUs first: Umbrella
  container images need x86-64-v3 ([details](release-support-matrix.md#host-requirements)).
- **Existing cluster:** always the latest patch of a maintained series. Upstream only tests upgrades *into* the
  latest patch ([why this matters](upgrade-compatibility.md#always-target-the-latest-patch)).
- **Anything below 19.2.6 or 20.2.4** has known authentication-bypass flaws. Plan the upgrade now
  ([security floor](release-support-matrix.md#security-floor)).

## Keeping this section current

```bash
python3 scripts/update-releases.py --check   # exit 1 when upstream has published something newer
python3 scripts/update-releases.py           # rewrite the generated tables
```

The script only rewrites tables. Read the upstream release notes and update the prose yourself.
