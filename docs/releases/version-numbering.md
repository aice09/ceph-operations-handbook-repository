---
title: "Ceph version numbering"
doc_type: reference
classification: SAFE
applies_to: "all Ceph releases"
deployment: "any"
verified: "2026-12-22"
---

# Ceph version numbering

Since Infernalis (9), Ceph versions are `X.Y.Z`. `X` is the release series and matches the codename's letter: *S*quid
is 19, *T*entacle 20, *U*mbrella 21, *V*ampire 22.

| Form | Meaning | Production? |
|---|---|---|
| `X.0.Z` | Development checkpoint | No |
| `X.1.Z` | Release candidate, for throwaway test clusters | No |
| `X.2.Z` | Stable release and its bug fixes | **Yes** |
| `X.3.0` | Tag on `main` right after series X branches | No |

So 21.1.2 is a candidate, 21.2.0 the first stable Umbrella, and 22.0.0 a development tag, not a new release.

Before Infernalis, stable series were `0.NN` with patches as `0.NN.Z`: Hammer is 0.94.x. Development builds shared the
same scheme (0.93 was a development build), so the number alone does not tell you which it is.

## What a cluster reports

```bash
ceph versions                # running version of every daemon
ceph --version               # version of the local CLI only
ceph osd dump | grep require_osd_release
ceph mon dump | grep min_mon_release
```

Lab output (19.2.3):

```text
ceph version 19.2.3 (c92aebb279828e9c3c1f5d24613efca272649e62) squid (stable)
require_osd_release squid
min_mon_release 19 (squid)
```

- `(stable)` is the build type; release candidates and development builds say `(rc)` and `(dev)`.
- More than one entry under `overall` in `ceph versions` means the cluster is mid-upgrade, or a daemon was missed.
- 21.2.0 packages wrongly identified themselves as `dev` and cephadm defaulted to a CI image. Fixed in 21.2.1.

## Container tags

`quay.io/ceph/ceph` publishes `vX`, `vX.Y` and `vX.Y.Z` tags. Only `vX.Y.Z` names one release; the short tags move.
Production should pin `vX.Y.Z` or, better, a digest. cephadm resolves tags to a digest by default
(`mgr/cephadm/use_repo_digest`), so all hosts run the same image.

## Official references

- <https://docs.ceph.com/en/latest/releases/>
- <https://docs.ceph.com/en/umbrella/install/containers/>
