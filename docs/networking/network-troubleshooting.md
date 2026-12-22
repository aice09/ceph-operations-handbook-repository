---
title: "Network troubleshooting"
doc_type: guide
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Network troubleshooting

> **SAFE** — read-only checks. None of the commands here change the cluster. If a check suggests a change, stop and use the
> SOP that owns that change.

## 1. Purpose

Find out whether a Ceph problem is a network problem, and which network, which host and which address. Use it before you
restart daemons or change configuration.

## 2. Scope

Connectivity between monitors, OSDs, managers, clients and the orchestrator, on the public and cluster networks. Hardware
faults on NICs and switches are the network team's; this page says what to check and what to hand over.

## 3. Applicable versions

Verified against Umbrella 21.2.2 documentation (`doc/rados/configuration/network-config-ref.rst`, `msgr2.rst`,
`doc/rados/operations/health-checks.rst`) and the Umbrella source for the cephadm and monitor commands used.

## 4. Deployment method

Any. The commands run from `cephadm shell` on a cephadm host, or from a client with `ceph` installed.

## 5. Prerequisites

- A host that can run `ceph` (through `cephadm shell` or `ceph-common`).
- The list of hosts with their public and cluster addresses, from the plan. The same list is in `ceph orch host ls`.
- Permission to run read-only commands on the hosts.

## 6. Required privileges

Read access to the cluster (`client.admin` or a read-only client) and shell access on the affected hosts.

## 7. Decision tree

```mermaid
flowchart TD
  A[Symptom: slow, down or unreachable] --> B{ceph -s answers?}
  B -- no --> C[Check the public network from this host to each mon]
  C --> D{mon reachable on 3300 or 6789?}
  D -- no --> E[Network path or firewall: section 10]
  D -- yes --> F[Monitor problem: mon quorum loss runbook]
  B -- yes --> G{OSD_DOWN or slow ops?}
  G -- yes --> H[Check the OSD addresses and cluster network: section 9]
  H --> I{Peers reach the OSD on the cluster network?}
  I -- no --> E
  I -- yes --> J[Daemon problem: OSD down runbook or slow ops runbook]
  G -- no --> K{Orchestrator or host warning?}
  K -- yes --> L[Check ceph orch host ls addresses: section 8]
  K -- no --> M[Client side: check the client's ceph.conf monitor addresses]
```

## 8. Diagnosis: addresses the cluster uses

Read the monitor map and the orchestrator host list. Both show the addresses the cluster uses.

```bash
ceph mon dump
ceph orch host ls
ceph config get mon public_network
ceph config get global cluster_network
```

- A monitor address that is not on the public network is a configuration error. Fix it under
  [change the public network](change-public-network.md), not by editing one file.
- A host with an address on the wrong subnet, or a missing address, needs `ceph orch host set-addr`. That command changes
  the cluster; read [add hosts and services](../sop/installation/add-hosts-and-services.md) first.

## 9. Diagnosis: OSD addresses

OSDs publish an address vector for each network. The `ceph osd dump` output has one line per OSD:

```bash
ceph osd dump | grep '^osd\.'
ceph osd find 0
```

`ceph osd find` takes the OSD id and prints where the OSD is and its addresses, as JSON. The address entries are the public
pair and the cluster pair. Compare them with the plan.

> **UNVERIFIED** — the exact JSON field names printed by `ceph osd find` on this release. Run it on a test cluster and
> confirm the layout before writing a script that parses it.

Illustrative output of one `ceph osd dump` line, values made up:

```text
Illustrative output
osd.0 up   in  weight 1 up_from 12 up_thru 40 down_at 0 last_clean_interval [0,0) [v2:10.10.10.21:6800/1234,v1:10.10.10.21:6801/1234] [v2:10.10.20.21:6802/1234,v1:10.10.20.21:6803/1234] exists,up
```

The address vectors here are the public pair and the cluster pair. A cluster address on the public subnet, or a public address
missing, points at the configuration or at the host's interfaces.

## 10. Diagnosis: reachability

Check each path from the affected host. These use standard OS tools; the Ceph documentation does not provide a test
tool for this.

```bash
MON_ADDR=10.10.10.11
nc -vz "$MON_ADDR" 3300
nc -vz "$MON_ADDR" 6789
ping -c 3 "$MON_ADDR"
```

For MTU, send a large packet with fragmentation disabled, at the size of the planned MTU minus headers:

```bash
PEER=10.10.20.21
ping -M do -s 8972 -c 3 "$PEER"
```

`8972` is 9000 minus 28 bytes of IP and ICMP headers. Use the size that matches your planned MTU. A failure at a size the
plan says should work means at least one hop on the path has a smaller MTU than planned. Find that hop with the network team.

Check the firewall for the port set: [ports and firewall](ports-and-firewall.md).

### Heartbeat times between OSDs

Each OSD measures heartbeat times to its peers on the front (public) and back (cluster) networks. Ask one OSD for its
view, with `0` to list every peer, not only the slow ones:

```bash
ceph tell osd.0 dump_osd_network 0 | head -25
ceph tell mgr dump_osd_network
```

Lab output (19.2.3), shortened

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

Look for what the slow pairs share: one `from osd` host, one rack, or one `interface`. Then map an OSD to its host and
addresses:

```bash
OSD=0
ceph osd find "$OSD"
ceph osd metadata "$OSD" | grep -E 'hostname|front_addr|back_addr|front_iface|back_iface'
```

If all slow pairs share one host, look at that host. If only `back` is slow, look at the cluster network.

## 11. Diagnosis: messenger

The connection modes are read at daemon start. A mismatch shows up as refused or closed connections between two daemon
types. Read the modes on the daemon classes in question, and compare them:

```bash
ceph config get mon ms_mon_client_mode
ceph config get osd ms_cluster_mode
ceph config get client ms_client_mode
```

See [msgr2 and encryption](msgr2-and-encryption.md).

> **UNVERIFIED** — the debug option that logs messenger traffic. The option name was not found in the checked option files
> (`debug_ms` did not appear in `src/common/options/*.yaml.in`). Find the name on your release with `ceph config ls`
> before enabling any messenger logging, and turn it back off after use.

## 12. Remediation

Choose the action that matches the diagnosis:

| Finding | Action | Owner |
|---|---|---|
| Monitor address not in the public network | [change the public network](change-public-network.md) | Cluster owner, CRITICAL gate |
| Host address missing or wrong | `ceph orch host set-addr`, then recheck | Operator, after [add hosts](../sop/installation/add-hosts-and-services.md) |
| Port closed on the host | Add the rule in [ports and firewall](ports-and-firewall.md) | Host owner |
| Interface down, bond member down, MTU mismatch | Network team | Network team |
| Mode mismatch | Revert the option, then plan the change in [msgr2 and encryption](msgr2-and-encryption.md) | Operator |
| OSD down with addresses correct | [OSD down runbook](../runbooks/osd-down.md) | On-call |

## 13. Validation

After a remediation:

```bash
ceph -s
ceph health detail
ceph osd dump | grep '^osd\.' | head -3
```

- The symptom is gone in `ceph -s` and in client tests.
- No new `OSD_DOWN`, monitor or slow-ops warning has appeared.

## 14. Escalation

- The path fails and the network team cannot find a fault within their change window: escalate to the owner and open an incident.
- Monitors lose quorum during the investigation: stop and follow [monitor quorum loss](../runbooks/mon-quorum-loss.md).
- Slow requests continue with reachable peers: follow [slow ops](../runbooks/slow-ops.md).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/msgr2/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/>
