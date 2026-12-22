---
title: "RDMA, RoCE, InfiniBand and DPDK"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# RDMA, RoCE, InfiniBand and DPDK

> **SAFE** — this page describes options and their status. It changes nothing. The commands only read configuration.

**Do not plan a production cluster around Ceph's RDMA messenger.** The code is in the source tree, but the upstream docs
do not describe how to use it. Run Ceph over TCP on the same NICs. The NIC's RDMA function then stays idle, and that is
the supported state.

## Status

| Technology | Status in the 21.2.2 sources | Recommendation |
|---|---|---|
| TCP over Ethernet (`ms_type = async+posix`) | Default, documented, tested | Use this |
| TCP over RoCE-capable NICs | Ordinary TCP | Use this |
| IP over InfiniBand (IPoIB) | An IP network to Ceph | Works as TCP. Benchmark it first |
| RDMA messenger (`ms_type = async+rdma`) | Built into the source. Its options are marked advanced. No user documentation | Laboratory only |
| DPDK transport (`async+dpdk`) | Named in the `ms_type` description. Developer document only | Not recommended |
| SMC transport (`async+smc`) | Named in the `ms_type` description. Not documented elsewhere | Not recommended |
| NFS over RDMA (NFS-Ganesha) | Documented in the NFS service page, off by default | Possible for NFS clients. Test first |

How this was checked: a search of `doc/` in the 21.2.2 tree for `rdma`, the messenger options in
`src/common/options/global.yaml.in`, and the `ms_type` description. The description is the only upstream statement found
about transports: `async+posix` is the default, and "Other transports may be experimental and support may be limited."

> **UNVERIFIED** — how well `async+rdma` works in current releases. No RDMA hardware was tested for this handbook. Ask
> your hardware vendor, or the `ceph-users` list, before you rely on it.

## Options you may meet

They explain old configurations. They are not a recommendation. Defaults are from `global.yaml.in` in the 21.2.2 source.

| Option | Default | Meaning |
|---|---|---|
| `ms_type` | `async+posix` | Transport for all traffic |
| `ms_public_type`, `ms_cluster_type` | empty | Override the transport per network |
| `ms_async_rdma_device_name` | empty | RDMA device to use |
| `ms_async_rdma_roce_ver` | `1` | RoCE version option |
| `ms_async_rdma_sl` | `3` | Service level |
| `ms_async_rdma_dscp` | `96` | Traffic class marking |
| `ms_async_rdma_cm` | `false` | Use the RDMA connection manager |
| `ms_async_rdma_type` | `ib` | Transport type of the RDMA device |

Check whether an inherited cluster uses any of them:

```bash
ceph config dump | grep -E 'ms_(type|public_type|cluster_type|async_rdma)'
grep -E 'ms_(type|public_type|cluster_type|async_rdma)' /etc/ceph/ceph.conf
```

If one of them is set, plan a return to `async+posix` before an upgrade. Peers on the same network must use the same
transport, so a change interrupts the traffic concerned. Rehearse it in a lab first.

Kernel RBD and CephFS clients speak TCP only, so an RDMA public network also excludes them.

## IPoIB

1. Bring up the interface with an IP address like any other NIC, and use its subnet as `public_network` or `cluster_network`.
2. Match the IPoIB mode and the MTU on all hosts, and run the [MTU test](bonding-vlan-mtu.md#validate-the-mtu).
3. IPoIB interfaces bond only in `active-backup` mode.
4. Measure with `iperf3`. IPoIB does not reach the nominal InfiniBand rate.

## RoCE fabrics

RoCE needs a (nearly) lossless fabric: priority flow control and ECN on every switch port. Plain TCP does not. If other
systems share the fabric, keep Ceph's TCP traffic in a normal class, so that it cannot trigger pause frames for the
storage class.

## NFS over RDMA

The NFS service specification accepts `enable_rdma: true` and an optional `rdma_port`, whose example value is 20049.
Check the RDMA devices of a host with the cephadm command `cephadm list-rdma` (run it on the host).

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

This covers only the path from the NFS client to NFS-Ganesha. Ganesha still reaches Ceph over TCP. The option was not
found in the 20.2.6 sources.

## Related

- [Bonding, VLANs, bridges and MTU](bonding-vlan-mtu.md) for the network layer under all of these options.
- [Network design](network-design.md) for the public and cluster network split.

## Official references

- [NFS service](https://docs.ceph.com/en/umbrella/cephadm/services/nfs/)
- [Messenger options, v21.2.2](https://github.com/ceph/ceph/blob/v21.2.2/src/common/options/global.yaml.in)
