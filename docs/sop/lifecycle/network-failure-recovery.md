---
title: "Recover after a network failure"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Recover after a network failure

> **CAUTION** — stabilises a cluster whose hosts lost contact. Clients see hanging I/O until PGs peer again.

## 1. Purpose

Stop flapping, repair the network, and return to full redundancy without starting needless recovery.

## 2. Scope

Failures of the public network, the cluster network, a switch, a bond or the MTU. The triage tree is in
[network partition](../../runbooks/network-partition.md); measurements are in
[network troubleshooting](../../networking/troubleshooting.md).

## 3. Applicable versions

All.

## 4. Deployment method

Any.

## 5. Prerequisites

A path to the hosts that does not use the failed network (BMC, management VLAN), and a contact in the network team.

## 6. Required privileges

`client.admin`; root on hosts.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| OSDs flap up and down | High with partial loss | Peering storms, blocked I/O | Repair or isolate; temporary `nodown`/`noup` |
| Cluster network fails, public network works | Medium | OSDs report each other down; writes hang | Check both networks separately |
| Wrong MTU on one port | Medium | Heartbeats pass, large messages hang | Ping with full size and no fragmentation |
| Rebuild starts for hosts that are only unreachable | High after 10 minutes | Load, full OSDs | `noout` during repair |
| Flags are forgotten | Medium | Dead OSDs look alive | Step 5 |

## 8. Pre-operation health checks

`HEALTH_OK` is no proof here either: with `nodown` set, dead OSDs are shown as up. Find out who can see whom:

```bash
timeout 20 ceph -s
ceph health detail
ceph osd tree down
ceph osd dump | grep -E '^flags'
ceph config get osd public_network
ceph config get osd cluster_network
```

From one OSD host to another, for both networks (jumbo frames: 9000 − 28 = 8972 bytes; for MTU 1500 use 1472):

```bash
PEER_PUBLIC=10.10.10.22
PEER_CLUSTER=10.10.20.22
ping -M do -s 8972 -c 3 "$PEER_PUBLIC"
ping -M do -s 8972 -c 3 "$PEER_CLUSTER"
ip -br link
cat /proc/net/bonding/bond0 | grep -E 'Slave|MII|Speed'
```

## 9. Procedure

### Step 1 — Is there quorum?

If `ceph` hangs from every host, the MONs are split. The side with a majority continues, and the minority cannot serve. Do
not change the monmap to make the minority side work: that creates two clusters. Repair the network, and use
[MON quorum loss](../../runbooks/mon-quorum-loss.md) only if hosts are really lost.

### Step 2 — Calm the cluster

Prevent rebuilding while the hosts are only unreachable:

```bash
ceph osd set noout
```

If OSDs flap (repeatedly down and up), freeze their state for a short time:

```bash
ceph osd set nodown
ceph osd set noup
```

`nodown` also hides OSDs that are really dead, and clients that need them hang. Use it for minutes, not hours, and only while
somebody works on the network. If one host causes the trouble, stop **its** OSDs instead. That is usually better:

```bash
HOST=ceph-osd-03
ceph osd ok-to-stop $(ceph osd ls-tree "$HOST")
ssh "root@$HOST" "systemctl stop 'ceph*@osd.*' 'ceph-osd@*'"
```

If `ok-to-stop` refuses, stopping makes PGs inactive. Compare that with the present state: they may already be.

### Step 3 — Repair

Repair the switch, cable, bond or MTU. Repeat both pings from **every** host to at least two others.

### Step 4 — Thaw, in this order

```bash
ceph osd unset noup
ceph osd unset nodown
ceph osd stat
ceph osd tree down
```

Start the OSDs that you stopped, and wait until all are up.

### Step 5 — Allow recovery

```bash
ceph pg stat
ceph osd unset noout
ceph osd dump | grep '^flags'
```

### Step 6 — Clients

Look for clients that were evicted or blocklisted during the failure:

```bash
FS=cephfs
ceph osd blocklist ls
ceph tell "mds.$FS:0" session ls | grep -c '"entity"'
```

Evicted CephFS clients must remount. VMs with a blocklisted RBD client need a restart. Do not clear the blocklist to save the
effort: an evicted client can still have old cached writes.

## 10. Expected output

Illustrative output, flapping in the cluster log:

```text
cluster [WRN] Health check failed: 4 osds down (OSD_DOWN)
cluster [WRN] Health check failed: Slow OSD heartbeats on back (longest 12034.123ms) (OSD_SLOW_PING_TIME_BACK)
```

`BACK` is the cluster network and `FRONT` the public network, which tells you where to look. After the repair the number
of down OSDs falls to zero, and PGs go through `peering` to `active+clean`.

## 11. Validation

```bash
ceph -s
ceph osd dump | grep '^flags'
ceph osd tree down
ceph health detail | grep -E 'SLOW|PING' || echo "no slow heartbeats"
ceph mon stat
ceph pg stat
```

`noout`, `nodown` and `noup` are gone, no OSD has restarted in the last 15 minutes, and the MON election epoch does not grow.

## 12. Rollback

Set `noout` again if the network becomes unstable. Reverse the last network change first; it is the most likely cause.

## 13. Escalation

To the network team with facts: which hosts, which network, packet size, and time of the first `OSD_SLOW_PING_TIME` or
`OSD_DOWN` message. Escalate in Ceph if PGs stay `peering` or `down` although all OSDs are up and all pings pass:
[inactive PGs](../../runbooks/inactive-pgs.md).

## 14. Post-operation checks

- Check interface error counters again after a day (`ip -s link`).
- Add alerts for bond degradation, port speed and MTU, which the cluster cannot name itself.
- Check whether the failed switch was a single point of failure for a CRUSH failure domain; see
  [network design](../../networking/design.md).

## 15. Official references

- [Troubleshooting OSDs: flapping](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Monitor and OSD interaction](https://docs.ceph.com/en/umbrella/rados/configuration/mon-osd-interaction/)
- [Network configuration](https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/)
- [Monitoring: slow heartbeats](https://docs.ceph.com/en/umbrella/rados/operations/monitoring/)
- [Client eviction](https://docs.ceph.com/en/umbrella/cephfs/eviction/)
