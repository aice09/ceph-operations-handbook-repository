---
title: "Network design: public and cluster networks"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Network design: public and cluster networks

> **SAFE** — design reference. Nothing here changes a running cluster. The change procedure is in
> [change the public network](change-public-network.md).

## 1. Purpose

Explain which traffic goes on which network, what a cluster needs at minimum, and what to decide before
[bootstrap](../sop/installation/cephadm-bootstrap.md). Ports for each daemon are in [ports and firewall](ports-and-firewall.md).

## 2. Scope

Layer 2 and 3 design for a Ceph cluster: networks, bonding, speed, IPv4 and IPv6, and the effect of MTU choices. Switch
configuration is the network team's job; this page says what Ceph needs from it.

## 3. Applicable versions

Verified against Umbrella 21.2.2 documentation (`doc/rados/configuration/network-config-ref.rst`, `doc/start/hardware-recommendations.rst`)
and the cephadm bootstrap source. The IPv6 behaviour below is from the bootstrap code path in that source.

## 4. Deployment method

Any. The cephadm bootstrap options that set networks are `--mon-ip`, `--cluster-network` and `--skip-mon-network`.

## 5. Prerequisites

- The site's address plan: public CIDR, cluster CIDR (optional), and a management network for SSH if it is separate.
- The switch ports and the bonding mode agreed with the network team.
- The MTU decision (see section 9).

## 6. Required privileges

Design only. Changing the networks of a running cluster needs the privileges in [change the public network](change-public-network.md).

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Single network for client and replication traffic | High on small clusters | Recovery traffic slows client I/O | Dedicated cluster network when the hardware allows it |
| Two networks on one switch with no redundancy | Medium | One switch failure takes down the cluster | Redundant switches; bonded links across them |
| Subnets that cannot route to each other | Medium | Heartbeats fail; OSDs marked down | Route the cluster subnet between hosts; test both networks |
| LACP hash policy wrong | Medium | One bond member saturated, others idle | Choose the hash policy with the network team (see section 8) |
| Mixed MTU on the path | Medium | Large packets dropped, peering stalls | Same MTU end to end (see section 9) |

## 8. Design guidance

### Public and cluster networks

Ceph has a *public* network, used by clients, monitors and the orchestrator-managed daemons to reach the cluster, and an
optional *cluster* network, used by OSDs for replication, recovery and heartbeats between OSDs. Upstream describes the two as
client-facing and back-side traffic.

- Monitors always run on the public network. Ceph's firewall guidance says so in [ports and firewall](ports-and-firewall.md).
- OSDs use the public network for clients and monitors, and the cluster network for other OSDs when it is set. Each OSD can use
  up to four ports.
- Upstream says a second network "complicates network configuration, costs, and management, and often may not have a
  significant impact on overall performance". It recommends a dedicated replication network when the links are slow:
  1 GbE, or 10 GbE on dense or SSD nodes, where bonding more than two links or a replication network helps.

Set the cluster network at bootstrap with `--cluster-network CIDR` (for example `10.10.20.0/24`). Without it, OSDs use the public
network for everything. Bootstrap sets `public_network` from the subnet of `--mon-ip`; pass `--skip-mon-network` to leave it unset.

### Speed

From the hardware recommendations: at least 10 Gb/s between Ceph hosts and between clients and the cluster. Clusters with
substantial workload should plan 25 Gb/s, and dense nodes often warrant 100 Gb/s links.

### Bonding

- Upstream recommends bonded links that are **active/active**, connected to **redundant switches**.
- For LACP, upstream says the transmit hash policy matters and should be chosen with the network team. It usually
  is `2+3` or `3+4`; the wrong choice leaves links unbalanced.
- Use tools that show per-link use, such as `bmon`, `iftop` and `netstat`, to check the bond members carry traffic.
- Upstream also allows layer 3 multipath with FRR or similar. That is an alternative, not an addition.

### IPv4 and IPv6

- IPv4 is the default. Ceph binds IPv4 and not IPv6 by default: `ms_bind_ipv4` is true, `ms_bind_ipv6` is false.
- To use IPv6, bootstrap with an IPv6 `--mon-ip` or an IPv6 `--cluster-network`. The bootstrap code then sets `ms_bind_ipv6` to
  true and `ms_bind_ipv4` to false. The source comment says Ceph does not fully support dual stack, so do not plan on
  binding both families.

> **UNVERIFIED** — kernel client IPv6 support per release. The bootstrap source cites a tracker issue (49581) for kernel
> clients; check its current status before planning IPv6 clients.

### Monitor addresses

Monitors have a fixed address that appears in the monitor map. Choose it once. Changing it later is a CRITICAL procedure
([change the public network](change-public-network.md)). Use the address that clients and other hosts can reach, not a name
that changes with DHCP.

## 9. MTU

The Ceph documentation checked for this handbook does not give a jumbo-frame (MTU 9000) recommendation.

> **UNVERIFIED** — whether MTU 9000 is recommended for Ceph on this release. Choose one MTU for the whole path, test it
> end to end before bootstrap, and record it in the plan. Check the upstream networking page before setting a non-default MTU.

## 10. Validation

Before bootstrap, from every host:

- Each host reaches every other host on the public network, and on the cluster network if you use one.
- The bond, if any, shows all members up, and each member carries traffic under load.
- The MTU test passes end to end at the planned size.

## 11. Rollback

Design has no rollback. Changing networks on a live cluster is the procedure in [change the public network](change-public-network.md).

## 12. Escalation

Escalate to the network team when the switch configuration does not match the plan, or when a subnet cannot route between hosts.
Escalate to the cluster owner before choosing IPv6 or a non-default MTU.

## 13. Notes

Cross-links: [msgr2 and encryption](msgr2-and-encryption.md), [network troubleshooting](network-troubleshooting.md),
[planning hardware](../sop/installation/planning-and-hardware.md).

## 14. Official references

- <https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/>
- <https://docs.ceph.com/en/umbrella/start/hardware-recommendations/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/msgr2/>
