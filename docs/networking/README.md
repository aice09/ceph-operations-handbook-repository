---
title: "Networking"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Networking

| Page | Use it to |
|---|---|
| [design.md](design.md) | Decide on one or two networks, subnets, VLANs, routing and wire encryption; see what each network failure does |
| [bonding-vlan-mtu.md](bonding-vlan-mtu.md) | Configure LACP bonds, VLANs, bridges and jumbo frames with Netplan or `nmcli`, and prove the MTU |
| [firewall-dns.md](firewall-dns.md) | Open the right ports in firewalld or nftables; publish monitors through DNS SRV records |
| [rdma-roce.md](rdma-roce.md) | See what is and is not supported for RDMA, RoCE, InfiniBand and DPDK |
| [troubleshooting.md](troubleshooting.md) | Go from a symptom to the faulty link, switch port, MTU or firewall rule |

Example addressing used here:

| Purpose | VLAN | Subnet | MTU |
|---|---|---|---|
| Ceph public network (clients, all daemons) | 10 | 10.10.10.0/24 | 1500 |
| Ceph cluster network (OSD to OSD, optional) | 20 | 10.10.20.0/24 | 9000 |
| Other client subnets, routed | 30 | 10.10.30.0/24 | 1500 |
| Administration, BMC | 40 | 10.10.40.0/24 | 1500 |

## Defaults for a new cluster

1. One bonded, redundant public network. Add a cluster network only for a measured bandwidth or isolation need ([why](design.md#one-network-or-two)).
2. 25 Gb/s or faster links in an LACP bond across two switches.
3. MTU 1500, unless you control and can test every hop at 9000.
4. msgr2 only (port 3300) if every client supports it; `secure` mode where the network is not trusted.
5. Plain TCP. Do not build a production cluster on Ceph's RDMA messenger.

Related: [network partition runbook](../runbooks/network-partition.md), [network failure recovery](../sop/lifecycle/network-failure-recovery.md), [installation prerequisites](../sop/installation/prerequisites.md).
