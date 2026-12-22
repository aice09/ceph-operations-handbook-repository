---
title: "Network partition and flapping OSDs"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Network partition and flapping OSDs

## Impact and data-loss risk

Hosts are alive but cannot reach each other. Monitors in the minority leave the quorum, OSDs are marked down, or they flap. Ceph stops
I/O rather than let two halves write, so the usual price is availability, not data. The risk grows if people react by changing
`min_size` or forcing monitors on both sides.

## Decision tree

```mermaid
flowchart TD
  A[Many OSDs down or flapping] --> B{ceph -s answers?}
  B -- no --> M[Monitor side: mon-quorum-loss, after the network]
  B -- yes --> C{All bad OSDs behind one switch, rack or VLAN?}
  C -- yes --> D[Repair that link]
  C -- no --> E{Only the cluster network?}
  E -- yes --> F[Cluster NIC, VLAN or MTU]
  E -- no --> G{Large pings fail, small ones work?}
  G -- yes --> H[MTU mismatch]
  G -- no --> I[Firewall, duplicate IP, bad optic]
```

## Diagnosis

```bash
ceph health detail
ceph osd tree down
ceph osd dump | grep -E "^flags|network"
ceph config get osd cluster_network
ceph log last 200 | grep -E "wrongly|reported failed|boot"
```

From each affected host:

```bash
PEER=10.10.20.12
ping -c 3 $PEER
ping -M do -s 8972 -c 3 $PEER
ip -s link show bond0
nc -zv $PEER 6800
```

For MTU 1500 use `-s 1472`. More tests: [network troubleshooting](../networking/troubleshooting.md).

`Lab output (19.2.3)` — a process that answers nothing for 40 seconds, as on a cut link:

```text
osd.1 reported failed by osd.2
osd.1 reported failed by osd.3
[WRN] SLOW_OPS: 3 slow ops, oldest one blocked for 38 sec, daemons [osd.0,osd.2,osd.3] have slow ops.
[WRN] OSD_SLOW_PING_TIME_BACK: Slow OSD heartbeats on back (longest 15112.649ms)
```

Heartbeat failure is reported after 20 seconds (`osd_heartbeat_grace`) and needs two reporters on different hosts. In the lab, all
reporters shared one host, so osd.1 was never marked down. Expect the same on two-node clusters, and in any partition where only one host
sees the failure.

`MON_NETSPLIT` (three or more monitors with the `connectivity` election strategy) names the two sides directly.

## Remediation

1. Repair the network. Everything else is only containment.
2. Stop flapping while people work on the switch:

```bash
ceph osd set noout
ceph osd set nodown
```

> `nodown` also hides real failures: clients wait for dead OSDs. Use it for minutes, never overnight.

3. If the cluster network is dead but the public network works, OSDs cannot replicate. Repair it, or as an emergency step remove
   `cluster_network` from the configuration and restart the OSDs host by host. That needs enough public bandwidth.
4. When the links are stable:

```bash
ceph osd unset nodown
ceph osd unset noout
```

5. OSDs that gave up after flapping (`osd_max_markdown_count`, 5 times in 600 s) stay stopped and must be started again.

Do not reduce the monmap to the minority side while the majority may still be alive: that creates two clusters.

## Validation

```bash
ceph quorum_status -f json-pretty | grep -A6 quorum_names
ceph osd tree down
ceph pg stat
ceph osd dump | grep ^flags
```

## Escalation

Escalate to the network team with source, destination, VLAN, packet size and time. Escalate to storage when PGs stay inactive after the
links are back.

## Official references

- [Configuring Monitor/OSD Interaction](https://docs.ceph.com/en/umbrella/rados/configuration/mon-osd-interaction/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Stretch Clusters](https://docs.ceph.com/en/umbrella/rados/operations/stretch-mode/)
