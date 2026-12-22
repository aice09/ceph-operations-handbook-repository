---
title: "Release support matrix"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Release support matrix

<!-- GENERATED:verified -->
Tables generated 2026-12-23 from upstream `releases.yml`.
<!-- END -->

## Maintained series

<!-- GENERATED:support -->
| Series | Latest patch | Patch date | First stable | Target EOL | Status |
|---|---|---|---|---|---|
| Umbrella | 21.2.2 | 2026-12-21 | 2026-10-28 | 2028-06-01 (estimate) | Maintained |
| Tentacle | 20.2.6 | 2026-12-21 | 2025-11-18 | 2027-06-01 (estimate) | Maintained |
| Squid | 19.2.8 | 2026-12-21 | 2024-09-26 | 2026-12-02 (estimate) | Maintained; target EOL passed |
<!-- END -->

Reef (18.2) and everything older is end of life and gets no fixes, security fixes included.

> **Squid is on borrowed time.** Its target EOL (2026-12-02) has passed. Upstream still lists it as active and
> published 19.2.8 on 2026-12-21, but has announced no new date. Treat it as end of life for planning.

Upstream supports a stable series for about 24 months, with point releases roughly every 8 weeks. The real end depends
on when newer releases ship: Quincy's target was 2024-06, its actual EOL 2025-01.

## Security floor

| Vulnerability | What it allows | Fixed in |
|---|---|---|
| CVE-2025-30156 | CephX authentication bypass: a low-privilege key holder can forge admin credentials | 19.2.6, 20.2.4, 21.2.0 |
| CVE-2026-39944 | RGW STS token tampering, privilege escalation | 19.2.6, 20.2.4, 21.2.0 |
| CVE-2026-50152 | Any key with `mon allow r` can read the monitor config-key store, including LUKS passphrases and the cephadm SSH key | 19.2.6, 20.2.4, 21.2.0 |
| CVE-2026-54330 | Holder of a presigned S3 URL can add unsigned `x-amz-*` headers | 19.2.6, 20.2.4, 21.2.0 |
| GHSA-hx7p-2crw-hxhc | RGW Swift TempURL can read other users' objects through `X-Copy-From` | 19.2.8, 20.2.6, 21.2.2 |

The practical floor today is therefore **19.2.8, 20.2.6 or 21.2.2**. Upgrading alone does not finish the CephX fix:
keys must be rotated too. See [CephX key migration](../sop/upgrades/cephx-key-migration.md).

## Distributions

A = packages, comprehensively tested. C = packages only, untested. Ae = tested, but the distribution ends first.

| Distribution (its EOL) | Squid 19.2 | Tentacle 20.2 | Umbrella 21.2 |
|---|---|---|---|
| CentOS Stream 9 (2027-05) | A | A | Ae |
| Rocky Linux 10 (2035-05) | — | A from 20.2.2 | A |
| Debian 12 (2028-06) | C | C | C |
| Debian 13 (2030-06) | — | — | C |
| Ubuntu 22.04 (2027-05) | A | A | A |
| Ubuntu 24.04 (2029-05) | — | A from 20.2.5 | A |

Container hosts tested by upstream: CentOS Stream 9 and Ubuntu 22.04 for all three; Rocky 10 from 20.2.2 and Ubuntu
24.04 from 20.2.5. CentOS Stream 10 is not built for or tested. RPM packaging dropped RHEL 8 in 19.2.8 and 20.2.6.
Distributions may ship their own Ceph builds (Ubuntu 24.04 has 19.2.3); those are supported by the distribution.

## Host requirements

| Requirement | Squid | Tentacle | Umbrella |
|---|---|---|---|
| Container base image | CentOS Stream 9 | CentOS Stream 9 | Rocky Linux 10 |
| x86 CPU level for official containers | x86-64-v2 (RHEL 9 baseline) | x86-64-v2 (RHEL 9 baseline) | **x86-64-v3** (AVX2 class) |
| Python on cephadm hosts | see the series' docs | see the series' docs | 3.9 or newer |

Check a host before choosing Umbrella:

```bash
/lib64/ld-linux-x86-64.so.2 --help | grep supported    # glibc 2.33 or newer
sudo cephadm gather-facts | grep cpu_isa_level          # needs a cephadm that reports this field
```

## Kernel clients

Any maintained series accepts older kernel clients that use `aes` keys. An **`aes256k`** key needs Linux 7.0 or a
backport:

| Distribution | First kernel with `aes256k` |
|---|---|
| RHEL, Rocky, Alma 9.8 | `5.14.0-687.4.1.el9_8` |
| RHEL, Rocky, Alma 10.2 | `6.12.0-211.5.1.el10_2` |
| CentOS Stream 9 | `5.14.0-691.el9` |
| CentOS Stream 10 | `6.12.0-216.el10` |

`mount.ceph` and `rbd device map` also need `ceph-common` 19.2.6+ or 20.2.4+. `ceph-fuse` and `rbd-nbd` do not use the
kernel client.

## Related projects

| Project | Version checked | Notes |
|---|---|---|
| ceph-csi | v3.18.2 | [Compatibility](../kubernetes/ceph-csi/compatibility.md) |
| Rook | v1.21.5 | [Rook vs upstream](../kubernetes/ceph-csi/rook-vs-upstream.md) |
| cephadm-ansible | v5.0.3 | [Automation](../sop/installation/ansible-automation.md) |

## Official references

- <https://docs.ceph.com/en/latest/releases/>
- <https://docs.ceph.com/en/latest/start/os-recommendations/>
- <https://docs.ceph.com/en/latest/security/cves/>
