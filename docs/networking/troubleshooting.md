---
title: "Network troubleshooting"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Network troubleshooting

> **CAUTION** — the diagnostic commands are read-only. The cluster flags near the end change failure handling and must be removed afterwards.

## Impact and data-loss risk

A network fault does not itself destroy data, but it can make PGs degraded or inactive and block client I/O. The risk of loss comes from the reaction: do not remove, recreate or mark OSDs lost because they are unreachable. Their data is intact and returns with the link.

## Decision tree

```mermaid
flowchart TD
  A[Slow requests, OSDs down or flapping] --> B{ceph -s answers?}
  B -->|No| C[Test TCP 3300 and 6789 to each MON]
  C --> C1[Quorum lost: MON quorum runbook]
  B -->|Yes| D{Affected OSDs share a host or rack?}
  D -->|One host| E[Link, bond, errors, firewall on that host]
  D -->|One rack| F[Switch, uplink, VLAN on trunk]
  D -->|Spread out| G{Slow heartbeats on back only?}
  G -->|Yes| H[Cluster network: VLAN, MTU, routing]
  G -->|No| I[MTU test across all hosts, then drives and load]
```

## Diagnosis

### Step 1 — What Ceph reports

```bash
ceph -s
ceph health detail
ceph osd tree down
ceph log last 100
```

| Sign | Suspect |
|---|---|
| `OSD_SLOW_PING_TIME_BACK` | Cluster network |
| `OSD_SLOW_PING_TIME_FRONT` | Public network |
| `OSD_DOWN` for all OSDs of a host | That host's link or firewall |
| `wrongly marked me down` in an OSD log | The daemon was alive but peers could not reach it: network or overload |
| `CEPHADM_CHECK_MTU`, `CEPHADM_CHECK_LINKSPEED` | A host differs from the others |
| `CEPHADM_HOST_CHECK_FAILED`, `CEPHADM_REFRESH_FAILED` | SSH from the MGR to the host |
| `MON_CLOCK_SKEW` | NTP, or high latency between monitors |

### Step 2 — Heartbeat times

The threshold in milliseconds is the argument; 0 shows every pair:

```bash
ceph tell mgr dump_osd_network 0
ceph tell osd.0 dump_osd_network 0
```

`Lab output (19.2.3)`, shortened:

```text
{
    "threshold": 0,
    "entries": [
        {
            "last update": "Tue Dec 22 18:02:21 2026",
            "stale": false,
            "from osd": 2,
            "to osd": 0,
            "interface": "front",
            "average": { "1min": 0.516, "5min": 0.856, "15min": 1.156 },
            ...
```

Look for what the slow pairs share: one `from osd` host, one rack, or one `interface`. Then map an OSD to its host and addresses:

```bash
OSD=0
ceph osd find "$OSD"
ceph osd metadata "$OSD" | grep -E 'hostname|front_addr|back_addr|front_iface|back_iface'
```

### Step 3 — The host

```bash
NIC=ens1f0
ip -br link
ip -br addr
ip route get 10.10.20.22
ip -s link show "$NIC"
ethtool "$NIC" | grep -E 'Speed|Duplex|Link detected'
ethtool -S "$NIC" | grep -Ei 'err|drop|crc|discard' | grep -v ': 0$'
cat /proc/net/bonding/bond0
dmesg -T | grep -Ei 'link is|bond|mtu' | tail -20
```

| Finding | Meaning |
|---|---|
| CRC errors that grow | Cable, optic or port |
| Drops that grow, no CRC errors | Ring buffer or CPU; check interrupts and `ethtool -g` |
| One bond member down, or different Aggregator IDs | LACP problem ([bond checks](bonding-vlan-mtu.md#validate-the-bond-and-vlans)) |
| Lower speed than the sister hosts | Autonegotiation, wrong cable |
| `ip route get` shows the wrong interface | Missing static route, or addresses in the same subnet on two NICs |

Counters are totals since boot. Read them twice, a minute apart.

### Step 4 — The path

```bash
PEER=10.10.20.22
ping -c 20 -i 0.2 "$PEER"
ping -c 3 -W 1 -M do -s 1472 "$PEER"
ping -c 3 -W 1 -M do -s 8972 "$PEER"
ss -ti dst "$PEER" | grep -oE 'retrans:[0-9/]+|rtt:[0-9./]+' | sort | uniq -c
```

If 1472 passes and 8972 does not on a 9000 network, the MTU is wrong at some hop. Repeat between hosts on the same switch and across switches to locate it.

Test the ports. TCP works even where ICMP is blocked:

```bash
PEER=10.10.10.21
for p in 3300 6789 6800 6801; do
  timeout 3 bash -c "</dev/tcp/$PEER/$p" 2>/dev/null && echo "$p open" || echo "$p closed or filtered"
done
```

"Connection refused" at once means nothing listens there. A timeout means a filter or a routing fault.

### Step 5 — Messenger problems

| Symptom | Cause |
|---|---|
| Client hangs; TCP to 3300 works; daemons require `secure` | The client offers only `crc` ([modes](design.md#messenger-v2-and-encryption)) |
| Kernel mount fails with error -110 (timeout) | MON or OSD ports filtered, or `ms_mode` mismatch |
| `cannot identify monitors to contact` | No `mon_host` and no usable SRV record ([DNS](firewall-dns.md#find-monitors-through-srv-records)) |
| Authentication error after an upgrade | Probably CephX key types and not the network: [auth troubleshooting](../security/auth-troubleshooting.md) |

Raise client logging for one command only:

```bash
ceph -s --debug-ms 1 --debug-monc 10 2>&1 | head -50
```

## Remediation

| Cause | Action |
|---|---|
| Cable, optic, switch port | Replace it. With a healthy bond, disable the bad member first |
| LACP not formed | Correct the port channel on the switch, one host at a time |
| MTU mismatch | Fix the hop, or return **all** hosts to 1500 on that network |
| Firewall | Add the missing range ([ports](firewall-dns.md#ports)) |
| Wrong route or address | Correct the persistent configuration, not only the running one |
| OSD bound to the wrong network | Fix `public_network` or `cluster_network`, then restart the OSD |

### Contain flapping OSDs

First fix or isolate the bad link. If the cluster network of one host is bad, stopping that host's OSDs is often better than letting them flap. Flags only buy time, and they hide real failures:

```bash
ceph osd set noout
ceph osd set nodown
```

- `noout` stops rebalancing while a host is away.
- `nodown` stops the monitors from marking OSDs down. Client I/O to an OSD that really is dead then **hangs**. Use it for minutes, with someone watching.

Remove both when the network is stable, and confirm:

```bash
ceph osd unset nodown
ceph osd unset noout
ceph osd dump | grep flags
ceph -s
```

## Validation

- `ceph health detail` shows no slow heartbeats and no down OSDs.
- All PGs are `active+clean`.
- The large-packet ping succeeds from every host to every host on each network.
- Error counters did not grow for an hour.

## Escalation

Give the network team: source and destination IP, VLAN, both switch ports, the packet size that fails, the time range, and error counters from both ends. Escalate at once if monitors lose quorum or PGs are `inactive`: [monitor quorum loss](../runbooks/mon-quorum-loss.md), [network partition](../runbooks/network-partition.md).

## Official references

- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/)
- [Monitor/OSD interaction](https://docs.ceph.com/en/umbrella/rados/configuration/mon-osd-interaction/)
- [Monitoring: messenger status](https://docs.ceph.com/en/umbrella/rados/operations/monitoring/)
