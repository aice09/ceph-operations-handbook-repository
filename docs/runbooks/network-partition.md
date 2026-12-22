---
title: "Network partition and flapping OSDs"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Network partition and flapping OSDs

## Impact and data-loss risk

Hosts are alive but cannot reach each other. Monitors in the minority leave quorum. OSDs are marked down, or they flap
between up and down. Ceph stops I/O rather than let two halves write, so the usual price is availability, not data.
The risk grows when people react by changing `min_size`, or by forcing monitors on one side.

## Decision tree

```mermaid
flowchart TD
  A[Many OSDs down or flapping] --> B{ceph -s answers}
  B -- no --> M[Monitor side: after the network, see monitor quorum loss]
  B -- yes --> C{All bad OSDs behind one switch, rack or VLAN}
  C -- yes --> D[Repair that link]
  C -- no --> E{Only the cluster network affected}
  E -- yes --> F[Cluster NIC, VLAN or MTU]
  E -- no --> G{Large pings fail and small ones work}
  G -- yes --> H[MTU mismatch]
  G -- no --> I[Firewall, duplicate IP or bad optic]
```

## Diagnosis

```bash
ceph health detail
ceph osd tree down
ceph osd dump | grep -E "^flags|network"
ceph config get osd cluster_network
ceph log last 200 | grep -E "wrongly|reported failed|boot"
```

From each affected host, test the path to a peer on the cluster network:

```bash
PEER=10.10.20.12
ping -c 3 $PEER
ping -M do -s 8972 -c 3 $PEER
ip -s link show bond0
nc -zv $PEER 6800
```

`ping -M do -s 8972` sends full-size packets with the don't-fragment bit set. That fits a 9000-byte MTU. For an MTU of 1500 use
`-s 1472`. If the small ping works and the large one fails, the MTU is the suspect. More tests are in
[network troubleshooting](../networking/network-troubleshooting.md).

Heartbeat failure is reported after 20 seconds (`osd_heartbeat_grace`) and needs reporters on different hosts. A
partition where all reporters share one host can leave the OSD marked up while its peers report slow pings. The
`OSD_SLOW_PING_TIME_BACK` warning shows the longest heartbeat delay.

`Lab output (19.2.3)`: a process that answered nothing for 40 seconds, as on a cut link:

```text
osd.1 reported failed by osd.2
osd.1 reported failed by osd.3
[WRN] SLOW_OPS: 3 slow ops, oldest one blocked for 38 sec, daemons [osd.0,osd.2,osd.3] have slow ops.
[WRN] OSD_SLOW_PING_TIME_BACK: Slow OSD heartbeats on back (longest 15112.649ms)
```

`MON_NETSPLIT`, which is raised with three or more monitors and the `connectivity` election strategy, names the two sides.

## Remediation

1. Repair the network. Everything else only contains the damage.
2. While people work on the switch, stop the flapping:

```bash
ceph osd set noout
ceph osd set nodown
```

> `nodown` also hides real failures, and clients wait for OSDs that are dead. Use it for minutes, never overnight.

3. If the cluster network is down but the public network works, OSDs cannot replicate. Repair the cluster network. As an
   emergency step only, `cluster_network` can be removed from the configuration and the OSDs restarted host by host. That
   needs enough bandwidth on the public network, and it changes the configuration; record it.
4. When the links are stable, remove the flags:

```bash
ceph osd unset nodown
ceph osd unset noout
```

5. An OSD that gives up after repeated flapping stays stopped. The limit is `osd_max_markdown_count` (5 by default) within
   the `osd_max_markdown_period` window. Start such OSDs again by hand once the links are stable.

Do not reduce the monmap to the minority side while the majority may still be alive. That creates two clusters.

## Validation

```bash
ceph quorum_status -f json-pretty
ceph osd tree down
ceph pg stat
ceph osd dump | grep ^flags
```

## Escalation

Escalate to the network team with source, destination, VLAN, packet size and time. Escalate to storage when PGs stay
inactive after the links are back.

## Official references

- [Configuring Monitor/OSD Interaction](https://docs.ceph.com/en/umbrella/rados/configuration/mon-osd-interaction/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Stretch Clusters](https://docs.ceph.com/en/umbrella/rados/operations/stretch-mode/)
