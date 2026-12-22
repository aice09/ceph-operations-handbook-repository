---
title: "Bonding, VLANs, bridges and MTU"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Bonding, VLANs, bridges and MTU

> **CAUTION** — changing a host's network can cut it off, along with every Ceph daemon on it. Work on one host at a time, with console (BMC) access.

The Netplan file below was run through `netplan generate` 1.1.2, and the `nmcli` commands through `nmcli --offline` 1.46. They have not been applied to real NICs and switches.

## Before changing a running host

```bash
HOST=ceph-osd-01
ceph -s
ceph orch host ok-to-stop "$HOST"
ceph orch host maintenance enter "$HOST"
```

Change the network, validate it as shown below, then leave maintenance:

```bash
HOST=ceph-osd-01
ceph orch host maintenance exit "$HOST"
ceph osd tree
```

Wait for all PGs to be `active+clean` before the next host. For monitor hosts, also check `ceph quorum_status`.

## Bond modes

| Mode | Switch configuration | Use |
|---|---|---|
| `802.3ad` (LACP) | LACP port channel; MLAG/vPC for two switches | Default for Ceph |
| `active-backup` | None | When the switches cannot do MLAG. Only one link carries traffic |
| `balance-rr` | Static channel | Avoid: it reorders packets |
| L3 multipath (ECMP, for example with FRR) | Routing on the host | Large routed fabrics |

One TCP connection uses one member link, so two 25 Gb/s links do not give a single flow 50 Gb/s. Ceph has many flows. Hash on `layer3+4` (or `layer2+3`) so they spread, and set the switch's hash as well: it decides the inbound direction.

## Netplan (Ubuntu)

Save as `/etc/netplan/60-ceph.yaml`, mode 0600:

```yaml
network:
  version: 2
  renderer: networkd
  ethernets:
    ens1f0: {mtu: 9000}
    ens2f0: {mtu: 9000}
  bonds:
    bond0:
      interfaces: [ens1f0, ens2f0]
      mtu: 9000
      parameters:
        mode: 802.3ad
        lacp-rate: fast
        mii-monitor-interval: 100
        transmit-hash-policy: layer3+4
  vlans:
    bond0.10:
      id: 10
      link: bond0
      mtu: 1500
      addresses: [10.10.10.21/24]
      routes:
        - to: default
          via: 10.10.10.1
      nameservers:
        addresses: [10.10.10.2, 10.10.10.3]
        search: [example.com]
    bond0.20:
      id: 20
      link: bond0
      mtu: 9000
      addresses: [10.10.20.21/24]
```

Without a cluster network, leave out `bond0.20`. Apply with an automatic rollback:

```bash
sudo chmod 600 /etc/netplan/60-ceph.yaml
sudo netplan generate
sudo netplan try --timeout 120
```

`netplan try` does not reliably revert bond parameters, so keep the console open.

## NetworkManager (RHEL family)

```bash
PUB_IP=10.10.10.21/24
CLU_IP=10.10.20.21/24
sudo nmcli connection add type bond con-name bond0 ifname bond0 \
  bond.options "mode=802.3ad,miimon=100,lacp_rate=fast,xmit_hash_policy=layer3+4" \
  802-3-ethernet.mtu 9000 ipv4.method disabled ipv6.method disabled
for nic in ens1f0 ens2f0; do
  sudo nmcli connection add type ethernet con-name "bond0-$nic" ifname "$nic" \
    slave-type bond master bond0 802-3-ethernet.mtu 9000
done
sudo nmcli connection add type vlan con-name bond0.10 ifname bond0.10 dev bond0 id 10 \
  802-3-ethernet.mtu 1500 ipv4.method manual ipv4.addresses "$PUB_IP" \
  ipv4.gateway 10.10.10.1 ipv4.dns "10.10.10.2,10.10.10.3" ipv4.dns-search example.com \
  ipv6.method disabled
sudo nmcli connection add type vlan con-name bond0.20 ifname bond0.20 dev bond0 id 20 \
  802-3-ethernet.mtu 9000 ipv4.method manual ipv4.addresses "$CLU_IP" \
  ipv4.never-default yes ipv6.method disabled
sudo nmcli connection up bond0
```

`ipv4.never-default yes` keeps the default route off the cluster VLAN. A static route to another rack's cluster subnet:

```bash
sudo nmcli connection modify bond0.20 +ipv4.routes "10.10.21.0/24 10.10.20.1"
sudo nmcli connection up bond0.20
```

## Bridges

Ceph daemons do not need a bridge: cephadm runs containers with host networking. Bridges matter on hyperconverged hosts, where VMs share the bond. Put the host's address on the bridge, not on the VLAN interface below it:

```bash
sudo nmcli connection add type bridge con-name br10 ifname br10 bridge.stp no \
  ipv4.method manual ipv4.addresses 10.10.10.21/24 ipv4.gateway 10.10.10.1 ipv6.method disabled
sudo nmcli connection add type vlan con-name br10-vlan ifname bond0.10 dev bond0 id 10 \
  slave-type bridge master br10
```

- This replaces the `bond0.10` profile above; do not keep both.
- A bridge takes the lowest MTU of its ports. One VM interface at 1500 can reduce the whole bridge.
- If `br_netfilter` is loaded, bridged packets pass through the host firewall.

## Jumbo frames

MTU 9000 lowers per-packet CPU cost, mainly for large replication traffic. It works only if **every** interface, bond, VLAN, bridge, switch port and inter-switch link on the path allows it. If you cannot guarantee that, stay at 1500: a mismatch is worse than no jumbo frames.

Order of change: switches first (many use 9216), then the hosts' NICs, bonds and VLANs. To go back, use the reverse order. The VLAN MTU cannot be larger than its parent's.

### Validate the MTU

The ICMP payload is the MTU minus 28 bytes for IPv4 (minus 48 for IPv6): 8972 for MTU 9000, 1472 for 1500. `-M do` forbids fragmentation. Run it from every host to every other host, on each network:

```bash
PEERS="10.10.20.21 10.10.20.22 10.10.20.23"
for ip in $PEERS; do
  if ping -c 3 -W 1 -M do -s 8972 "$ip" >/dev/null; then echo "$ip ok"; else echo "$ip FAIL"; fi
done
```

What the failures look like, reproduced between two network namespaces on a `veth` pair:

| Case | Large ping | Small ping |
|---|---|---|
| Both ends 9000 | Replies | Replies |
| Peer at 1500 | **100% loss, no useful message** | Replies |
| Own interface at 1500 | `ping: local error: message too long, mtu=1500` | Replies |

The second row is the dangerous one: login, `ceph -s` and small I/O all work while large writes hang.

Ceph helps to detect this. OSD heartbeats are padded to `osd_heartbeat_min_size` (2000 bytes), so a path limited to 1500 fails heartbeats. cephadm can compare hosts and raise `CEPHADM_CHECK_MTU`:

```bash
ceph config set mgr mgr/cephadm/config_checks_enabled true
ceph cephadm config-check ls
ceph health detail
```

It compares interface settings only and does not test switches.

## Validate the bond and VLANs

```bash
cat /proc/net/bonding/bond0
ip -d link show bond0.20
ip -br addr
ip route
ethtool ens1f0 | grep -E 'Speed|Duplex|Link detected'
```

Check in the bonding output:

- `Bonding Mode: IEEE 802.3ad Dynamic link aggregation` and `Transmit Hash Policy: layer3+4 (1)`.
- Every member is `MII Status: up` at the same speed.
- All members have the **same Aggregator ID**. Different IDs mean the switch did not form one port channel.
- `Partner Mac Address` is not `00:00:00:00:00:00`, which would mean that no LACP partner answers.

Test redundancy before production: disable one switch port at a time during `iperf3` and confirm that traffic continues.

Measure throughput with several streams, because one stream uses one link:

```bash
iperf3 -s -D
```

```bash
PEER=10.10.20.22
iperf3 -c "$PEER" -P 8 -t 30
iperf3 -c "$PEER" -P 8 -t 30 -R
```

Run it before the cluster holds data, or in a maintenance window: it saturates the link.

## Official references

- [Network configuration reference](https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/)
- [Hardware recommendations: networks](https://docs.ceph.com/en/umbrella/start/hardware-recommendations/)
- [cephadm operations: configuration checks](https://docs.ceph.com/en/umbrella/cephadm/operations/)
- [Netplan reference](https://netplan.readthedocs.io/en/stable/netplan-yaml/)
- [Linux bonding documentation](https://docs.kernel.org/networking/bonding.html)
