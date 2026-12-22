---
title: "Upgrade compatibility"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Upgrade compatibility

What can break when you change versions, and how to check for it first.

## The rules

1. Move forward **one or two major series at a time** (N to N+1 or N+2). cephadm rejects bigger jumps, and an OSD more
   than two releases ahead of `require_osd_release` refuses to boot.
2. Major downgrades are **not possible**. See [downgrade limitations](../sop/upgrades/downgrade-limitations.md).
3. `min_mon_release` and `require_osd_release` must both be within two of the target. An earlier upgrade that was never
   finished blocks the next one.
4. Upgrade mon and mgr before OSD, then MDS, then RGW. (cephadm orders mgr first, then mon.)

### Always target the latest patch

Upstream tests upgrades only into the latest patch of the target series: a release cannot have been tested against
versions that did not exist yet. This has bitten people. Squid 19.2.6 introduced new CephX key types; Tentacle releases
older than 20.2.4 do not understand them, so 19.2.6 → 20.2.3 upgrades the managers and then the other daemons fail to
start. The only way out is to redeploy the managers with the old image.

## Checks before planning

```bash
ceph versions
ceph osd dump | grep -E 'require_osd_release|require_min_compat_client'
ceph mon dump | grep min_mon_release
ceph features                                                      # releases of connected clients
ceph osd metadata -f json | jq -r '.[].osd_objectstore' | sort | uniq -c   # must be bluestore for Reef+
```

`ceph features` reports feature-bit compatibility, not exact versions: a kernel client commonly shows as `luminous`
or `jewel` although the kernel is recent.

## Breaking changes by target

| Going to | Check | Why |
|---|---|---|
| Umbrella 21.2 | Every host CPU is x86-64-v3 | Images are Rocky 10. Older CPUs die with SIGILL; cephadm raises `UPGRADE_INCOMPATIBLE_HOST_CPU` |
| Umbrella 21.2 | Python 3.9+ on cephadm hosts | cephadm itself needs it |
| Umbrella 21.2 | PG count per OSD and OSD memory | `mon_target_pg_per_osd` doubles to 200; pools with autoscaling on may split. Pin the old values first if `osd_memory_target` is below 4 GiB or SSDs host more than two OSDs each |
| Umbrella 21.2 | EC pools using deprecated plugins, or optimised EC with non-4K chunks | New health warnings; unaligned chunk sizes rejected for optimised EC |
| Umbrella 21.2.1+ | Users of S3 Select | Disabled and deprecated |
| Tentacle 20.2 | `restful` and `zabbix` mgr modules | Removed. Move to the Dashboard API and Prometheus |
| 19.2.6+, 20.2.4+, any 21.2 | CephX keys | New `aes256k` key type and six new health checks. Follow [key migration](../sop/upgrades/cephx-key-migration.md) |
| 19.2.6+, 20.2.4+, any 21.2 | S3 clients sending unsigned `x-amz-*` headers | Rejected with 403 |
| **19.2.6 and 20.2.4 only** | S3 clients with unsigned `Content-Type` or `x-amz-content-sha256` | Regression breaking boto3 presigned PUT, aws-sdk-php, minio-go, Thanos, Loki, Mimir. Fixed in 19.2.7 and 20.2.5: skip these two patches |
| Reef 18.2+ | FileStore OSDs | Not supported. Convert first |
| Quincy 17.2+ | LevelDB in mon or OSD stores | Removed. `cat /var/lib/ceph/mon/*/kv_backend` must say `rocksdb` |

### RGW multisite and CVE-2026-54330

Older gateways signed inter-zone requests in a way fixed gateways reject. Before upgrading the **first** zone, allow the
old behaviour everywhere, and withdraw it when **all** clusters are done:

```bash
ceph config set client.rgw rgw_sigv4_insecure true     # before the first zone; reopens the CVE while set
ceph config set client.rgw rgw_sigv4_insecure false    # after the last zone
```

## Clients

| Client | Compatibility |
|---|---|
| librados, librbd, libcephfs, FUSE, rbd-nbd | Upgrade after the cluster. Older clients keep working with `aes` keys while the monitors allow them |
| Kernel RBD and CephFS | Follow the kernel, not Ceph releases. `aes256k` needs [these kernels](release-support-matrix.md#kernel-clients) |
| OpenStack, Proxmox, other hypervisors | A running VM keeps the old librbd until it is restarted or live-migrated |
| Kubernetes | Check the [ceph-csi matrix](../kubernetes/ceph-csi/compatibility.md) for the target Ceph release first |
| `ceph` CLI, `cephadm` binary | Update on admin hosts after the cluster. `ceph --version` shows the CLI, not the cluster |

`ceph osd set-require-min-compat-client` can lock out older clients. Never raise it as part of an upgrade.

## Configuration

Removed options are ignored with a warning. Save the configuration before and compare afterwards:

```bash
ceph config dump > config-before.txt
ceph config assimilate-conf -i /etc/ceph/ceph.conf -o ceph.conf.leftover   # package installs: CAUTION, imports settings
```

## Official references

- <https://docs.ceph.com/en/latest/releases/>
- <https://docs.ceph.com/en/umbrella/rados/operations/require-osd-release/>
- <https://docs.ceph.com/en/latest/security/CVE-2025-30156/>
- <https://docs.ceph.com/en/latest/security/CVE-2026-54330/>
