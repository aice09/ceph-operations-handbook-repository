---
title: "RDMA, RoCE, InfiniBand and DPDK"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RDMA, RoCE, InfiniBand and DPDK

**Do not plan a production cluster around Ceph's RDMA messenger.** The code is in the source tree, but there is no user documentation for it. Use TCP over the same NICs.

## Status

| Technology | Status in the 21.2.2 sources | Recommendation |
|---|---|---|
| TCP over Ethernet (`ms_type = async+posix`) | Default, documented, tested | Use this |
| TCP over RoCE-capable NICs | Ordinary TCP | Use this; the NIC's RDMA function stays idle |
| IP over InfiniBand (IPoIB) | Looks like an IP network to Ceph | Works as TCP; benchmark it first |
| RDMA messenger (`async+rdma`: InfiniBand, RoCE, iWARP) | Built by default (`WITH_RDMA`), options marked advanced, **no user documentation** | Laboratory only |
| Old Accelio/XIO messenger (Hammer) | Called experimental when added; gone | None |
| DPDK messenger stack | Developer document only; not in default builds | None |
| SMC (`async+smc`) | A value named in the `ms_type` description; not documented elsewhere | None |
| NFS over RDMA (NFS-Ganesha) | Documented in Umbrella, off by default | Possible for NFS clients; test first |

How this was checked: a search of `doc/` in v21.2.2 for `rdma`, the messenger source, the options in `src/common/options/global.yaml.in`, and the libraries linked by the 19.2.3 packages (`libibverbs` and `librdmacm` are present).

The description of `ms_type` in the source is the only upstream statement found: `async+posix` is the default, and "Other transports may be experimental and support may be limited."

> **UNVERIFIED** — how well `async+rdma` works in current releases. Nothing was tested here with RDMA hardware. Ask your vendor or the `ceph-users` list before you rely on it.

## Options you may meet

They explain old configurations. They are not a recommendation.

| Option | Default | Meaning |
|---|---|---|
| `ms_type` | `async+posix` | Transport for all traffic |
| `ms_public_type`, `ms_cluster_type` | empty | Override per network |
| `ms_async_rdma_device_name` | empty | RDMA device |
| `ms_async_rdma_roce_ver` | `1` | 1 means RoCEv2 |
| `ms_async_rdma_sl` | `3` | Service level |
| `ms_async_rdma_dscp` | `96` | Traffic class marking |
| `ms_async_rdma_cm` | `false` | Use the RDMA connection manager |
| `ms_async_rdma_type` | `ib` | `ib` or `iwarp` |

Check whether an inherited cluster uses it:

```bash
ceph config dump | grep -E 'ms_(type|public_type|cluster_type|async_rdma)'
grep -E 'ms_(type|public_type|cluster_type|async_rdma)' /etc/ceph/ceph.conf
```

If it does, plan a return to `async+posix` before an upgrade. Peers on the same network must use the same transport, so expect an outage of the traffic concerned, and rehearse it in a lab.

Kernel RBD and CephFS clients speak TCP only, so an RDMA public network also excludes them.

## IPoIB

1. Bring up the interface with an IP address like any other NIC and use its subnet as `public_network` or `cluster_network`.
2. Match the IPoIB mode and MTU on all hosts and run the [MTU test](bonding-vlan-mtu.md#validate-the-mtu).
3. IPoIB interfaces bond only in `active-backup` mode.
4. Measure with `iperf3`; IPoIB does not reach the nominal InfiniBand rate.

## RoCE fabrics

RoCE needs a (nearly) lossless fabric: priority flow control and ECN on every switch port. Plain TCP does not. If other systems share the fabric, keep Ceph's TCP traffic in a normal lossy class so that it cannot trigger pause frames for the storage class.

## NFS over RDMA (Umbrella)

The NFS service specification accepts `enable_rdma: true` and an optional `rdma_port` (default 20049). `cephadm list-rdma` shows the RDMA devices of a host.

```yaml
service_type: nfs
service_id: nfs-rdma
placement:
  hosts: [ceph-nfs-01]
spec:
  port: 2049
  enable_rdma: true
  rdma_port: 20049
```

This covers only the path from NFS client to NFS-Ganesha. Ganesha still reaches Ceph over TCP. The option was not found in the 20.2.6 sources.

## Official references

- [NFS service](https://docs.ceph.com/en/umbrella/cephadm/services/nfs/)
- [Ceph messenger DPDK stack (developer document)](https://docs.ceph.com/en/umbrella/dev/dpdk/)
- [Messenger options, v21.2.2](https://github.com/ceph/ceph/blob/v21.2.2/src/common/options/global.yaml.in)
- [RDMA messenger source, v21.2.2](https://github.com/ceph/ceph/tree/v21.2.2/src/msg/async/rdma)
