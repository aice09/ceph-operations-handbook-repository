---
title: "Ceph network design"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Ceph network design

> **CAUTION** — the reading commands are safe. Changing networks or messenger modes on a running cluster needs daemon restarts, and a wrong value stops daemons from rejoining.

## Who talks to whom

```mermaid
flowchart LR
  C[Clients: RBD, CephFS, RGW] -->|public 3300, 6789| M[MON]
  C -->|public 6800-7568| O[OSD]
  C -->|public 6800-7568| D[MDS]
  M <-->|public| O
  G[MGR] <-->|public| M
  G <-->|public| O
  O <-->|cluster, if configured: replication, recovery, heartbeats| P[Other OSDs]
  O <-->|public: heartbeats| P
```

| Traffic | Network |
|---|---|
| Client to MON, OSD, MDS | public |
| MON to MON, MGR, MDS | public, always |
| OSD replication, recovery, backfill | cluster if set, otherwise public |
| OSD heartbeats | **both** when a cluster network is set |

A client writes once to the primary OSD. With `size=3` the primary then sends two copies, so replication carries about twice the client write volume. Erasure coding `k+m` sends `k+m-1` chunks for each stripe.

## One network or two

| | Single bonded public network | Public plus cluster network |
|---|---|---|
| Failure behaviour | An OSD is reachable or not; simple | The networks can fail separately. If only the cluster network fails, OSDs report each other down while monitors and clients still see them, and they can **flap** |
| Bandwidth | Shared; recovery competes with clients | Separate, if the links really are separate |
| Security | All traffic on one segment | Replication can be on an unrouted segment |
| Use when | Default choice | Links are too slow for both loads, or policy requires isolation |

Two VLANs on the *same* bond isolate traffic but add no bandwidth or redundancy.

## Bandwidth

Time to copy data over one link, from the upstream hardware guide:

| Data | 1 Gb/s | 10 Gb/s |
|---|---|---|
| 1 TiB | 3 h | 20 min |
| 10 TiB | 30 h | 3 h |

Use at least 10 Gb/s, 25 Gb/s for substantial load and 100 Gb/s for dense or NVMe nodes. Compare the sum of the drives' throughput with the NIC: 12 HDDs at about 200 MB/s are roughly 19 Gb/s; four NVMe drives can exceed 100 Gb/s. Also size inter-switch links: with a rack failure domain, most replication crosses racks.

## Subnets, VLANs and routing

- Several subnets are allowed (`10.10.10.0/24,10.10.11.0/24`). All subnets within one network must route to each other.
- The cluster network should not be reachable from clients or the Internet.
- Put the default route on the public (or admin) interface only, never on the cluster VLAN.
- With one subnet per rack, give each host a static route to the other racks' cluster subnets through the cluster gateway. Otherwise that traffic follows the default route through the public network.
- Avoid asymmetric routing and stateful firewalls between OSDs. An idle-session timeout there drops long-lived connections without notice.
- Keep BMC/IPMI on a separate network: you need it when the data network is down.
- IPv4 or IPv6: choose one. `ms_bind_ipv4` is `true` and `ms_bind_ipv6` is `false` by default. cephadm turns IPv4 off when you bootstrap with an IPv6 monitor address.

Set the networks at bootstrap where possible. Later, set them in the central configuration:

```bash
PUBLIC_NET=10.10.10.0/24
CLUSTER_NET=10.10.20.0/24
ceph config set global public_network "$PUBLIC_NET"
ceph config set global cluster_network "$CLUSTER_NET"
ceph config get mon public_network
ceph config get osd cluster_network
```

Daemons read these values at start. Restart OSDs one failure domain at a time ([OSD maintenance](../sop/lifecycle/osd-maintenance.md)) and check the result:

```bash
ceph osd dump | grep '^osd\.'
ceph osd metadata 0 | grep -E '"(front|back)_(addr|iface)"'
```

`front` is the public side and `back` the cluster side. An OSD that finds no address in `cluster_network` logs `Falling back to public interface`, so always check `back_addr`.

Changing `public_network` does **not** move monitors. Add monitors with new addresses and remove the old ones, one at a time ([monitor maintenance](../sop/lifecycle/mon-mgr-maintenance.md)). Do not edit the monmap on a healthy cluster.

## Messenger v2 and encryption

| Port | Protocol | Notes |
|---|---|---|
| 3300 | msgr2 | `crc` or `secure` mode; supports compression |
| 6789 | msgr1 | No encryption; only for old clients |

| Mode | Integrity | Encryption |
|---|---|---|
| `crc` | CRC32C, detects accidents and not attackers | None |
| `secure` | Authenticated | AES-GCM for all traffic after authentication |

CephX authenticates peers but does not encrypt data. Without `secure` mode, object data crosses the wire in clear text.

Defaults (read from 19.2.3 with `ceph config help`):

| Option | Default | Applies to |
|---|---|---|
| `ms_mon_cluster_mode`, `ms_mon_service_mode`, `ms_mon_client_mode` | `secure crc` | Connections to and between monitors |
| `ms_cluster_mode` | `crc secure` | OSD to OSD and other daemon links |
| `ms_service_mode` | `crc secure` | What daemons accept from clients |
| `ms_client_mode` | `crc secure` | What clients ask for |

The first value is preferred, so by default monitor traffic is encrypted and data traffic is not.

### Turn on encryption everywhere

1. Check that all monitors have a v2 address, and enable msgr2 if one has not:

   ```bash
   ceph mon dump
   ceph mon enable-msgr2
   ```

2. Find clients that cannot use msgr2. Kernel clients need Linux 5.11 or later for `ms_mode`:

   ```bash
   ceph features
   ```

3. Set the modes:

   ```bash
   ceph config set global ms_cluster_mode secure
   ceph config set global ms_service_mode secure
   ceph config set global ms_client_mode secure
   ```

4. Restart daemons in the usual order (mon, mgr, OSD by failure domain, MDS, RGW). The options are not applied at runtime.
5. Set the mode on kernel clients, which do not read these options:

   ```bash
   sudo mount -t ceph admin@.cephfs=/ /mnt/cephfs -o ms_mode=secure
   sudo rbd device map rbd/vm-01 -o ms_mode=secure
   ```

Once `ms_service_mode` is only `secure`, a `crc`-only client cannot connect. Lab check on 19.2.3: after an OSD restart with `ms_service_mode=secure`, a client forced to `crc` could not reach the OSD and timed out, while a `secure` client connected normally.

Test CPU cost and latency on your hardware first. Encryption needs AES-NI, and small-block NVMe workloads notice it most.

Show the negotiated mode of each connection (documented in 19.2.8, 20.2.6 and 21.2.2; missing in 19.2.3):

```bash
ceph tell osd.0 messenger dump client \
  | jq -r '.messenger.connections[].async_connection | [.peer.type, .protocol.v2.con_mode, .protocol.v2.crypto.rx] | @tsv'
```

To go back, set the options to `crc secure` or remove them with `ceph config rm global ms_service_mode`, and restart again.

On-wire compression between OSDs is separate: `ms_osd_compress_mode` is `none` (default) or `force`. It trades CPU for bandwidth and is mostly useful between sites.

## Impact of network failures

| Failure | What happens | Client impact |
|---|---|---|
| One bond member | Traffic moves to the other link | None, or less bandwidth |
| One switch, bonds across two | Same, on all hosts | Less bandwidth |
| One host isolated | Peers report its OSDs. They go `down` after about 20 s (`osd_heartbeat_grace`), and `out` after 600 s (`mon_osd_down_out_interval`), when recovery starts | Short stall, then degraded. No outage if `min_size` is still met |
| Cluster network only | OSDs report each other down but still reach the monitors; flapping | Repeated I/O stalls, possibly cluster-wide |
| Public network, one rack | Like losing that rack | None beyond degraded if the failure domain is `rack` |
| Monitor majority unreachable | No quorum: no map changes, no new client sessions | Existing I/O may go on for a while, then stalls |
| MTU mismatch | Small packets pass, large ones vanish | Slow requests, stuck peering, OSDs flapping |
| Packet loss or a bad optic | Retransmits, slow heartbeats | High latency with no OSD down |

An OSD is marked down on reports from at least two reporters (`mon_osd_min_down_reporters`) in different `host` subtrees. With only two OSD hosts, an isolated host cannot collect two such reports. Its OSDs then go down only after `mon_osd_report_timeout` (900 s). Three hosts is the practical minimum.

Prepare for the monitor case: spread monitors over racks and switches so that no single failure takes a majority.

## Official references

- [Network configuration reference](https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/)
- [Messenger v2](https://docs.ceph.com/en/umbrella/rados/configuration/msgr2/)
- [Monitor/OSD interaction](https://docs.ceph.com/en/umbrella/rados/configuration/mon-osd-interaction/)
- [Hardware recommendations](https://docs.ceph.com/en/umbrella/start/hardware-recommendations/)
- [mount.ceph](https://docs.ceph.com/en/umbrella/man/8/mount.ceph/)
