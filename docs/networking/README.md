---
title: "Networking"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Networking

Public and cluster networks, the ports each daemon uses, messenger protocol and encryption, troubleshooting, and changing
the public network or monitor addresses.

| Page | What it covers | Class |
|---|---|---|
| [Network design](network-design.md) | Public and cluster networks, bonding, speed, IPv6, MTU decision | SAFE |
| [Ports and firewall](ports-and-firewall.md) | Default ports for every daemon, firewalld and iptables rules | CAUTION |
| [Messenger v2 and connection modes](msgr2-and-encryption.md) | msgr1 and msgr2, `crc` and `secure` modes, their options | CAUTION |
| [Network troubleshooting](network-troubleshooting.md) | Read-only checks for addresses, reachability, messenger | SAFE |
| [Change the public network or monitor addresses](change-public-network.md) | Monitor address change by one-at-a-time or by monmap | CRITICAL |
| [Bonding, VLANs, bridges and MTU](bonding-vlan-mtu.md) | Bond modes, Netplan and NetworkManager examples, jumbo frames and MTU tests | CAUTION |
| [RDMA, RoCE, InfiniBand and DPDK](rdma-roce.md) | Status of the non-TCP messengers, their options, IPoIB, NFS over RDMA | SAFE |
