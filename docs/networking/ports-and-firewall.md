---
title: "Ports and firewall rules"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Ports and firewall rules

> **CAUTION** — changing firewall rules on a host can cut daemons off from the cluster. Apply one host at a time and
> check `ceph -s` from another host after each change.

## 1. Purpose

List the TCP ports each Ceph daemon uses by default, how cephadm opens them in firewalld, and what to allow by hand.
Use this page when a daemon is reachable on one network and not on another.

## 2. Scope

Defaults set in the Ceph and cephadm source. Ports you set in a service specification or in configuration override
these. Network design is in [network design](network-design.md); symptoms are in [network troubleshooting](network-troubleshooting.md).

## 3. Applicable versions

Verified against the Umbrella 21.2.2 source (`src/common/options/global.yaml.in`, `src/cephadm/cephadmlib/`,
`src/pybind/mgr/cephadm/services/`) and documentation. Only the Umbrella source was checked here. Confirm the defaults on
Squid and Tentacle before using them for those series.

## 4. Deployment method

cephadm opens firewalld rules for the daemons it deploys, unless told not to. Package-based hosts need the rules by hand.

## 5. Prerequisites

- The list of hosts and their public and cluster addresses.
- The firewall tool in use on each host. cephadm uses firewalld. Hosts with another firewall need rules written by hand.
- Access to the host's firewall, and a way back in (console or out-of-band) before the first change.

## 6. Required privileges

Root on each host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Ports closed on the public network | Medium | Clients and monitors cannot connect | Open the ports on the public network first; check from a client |
| Only the first OSD port open | High | OSDs bind higher ports after restart and disappear | Open the whole 6800 to 7568 range |
| Cluster network left out of the rules | Medium | OSDs show down or slow while clients still work | Open the range on both networks |
| `--skip-firewalld` used and rules never added | Medium | Daemons unreachable | Keep a list of rules to add whenever the flag is used |
| Firewall reloaded on a host with the wrong rules | Low | Host lockout | Test rules on one host with console access |

## 8. Pre-operation health checks

```bash
ceph -s
ceph orch ps | grep -v running
ceph health detail
```

Also check the host itself: the firewall state before the change, and that the listening ports are what you expect
after the change.

## 9. Port reference

### Monitors

| Port | Protocol | Network | Notes |
|---|---|---|---|
| 3300 | msgr2 (v2) | Public | Monitors bind 3300 for msgr2 by default. |
| 6789 | msgr1 (v1) | Public | Legacy protocol, bound by default (`ms_bind_msgr1` is true). |

Monitors always operate on the public network (upstream). See [msgr2 and encryption](msgr2-and-encryption.md) for the bind options.

### OSDs, MDS and managers

| Range | Used by | Notes |
|---|---|---|
| 6800 to 7568 | OSD and MDS binds | Default `ms_bind_port_min` 6800 and `ms_bind_port_max` 7568. Their option text says OSD and MDS daemons bind in this range. |
| 6800 onwards | Managers | Upstream says a manager binds the first free port on the public network starting at 6800. |

Each OSD uses up to four ports: one for clients and monitors, one for replication to other OSDs, and two for heartbeats, one on each
interface. When a daemon restarts without releasing its port it binds a new one, so open the whole range on both the public and
cluster networks.

### Dashboard and monitoring stack

| Port | Service | Source |
|---|---|---|
| 8443 | Dashboard, HTTPS (default). Bootstrap option `--ssl-dashboard-port`. | `cephadm bootstrap` default, dashboard documentation |
| 8080 | Dashboard, when SSL is disabled | Dashboard documentation |
| 9283 | Manager Prometheus module (`mgr prometheus`) | cephadm `DEFAULT_MGR_PROMETHEUS_PORT` |
| 9095 | Prometheus web | cephadm monitoring `port_map` |
| 9093 | Alertmanager web | cephadm monitoring `port_map` |
| 9094 | Alertmanager cluster | cephadm monitoring `port_map` |
| 3000 | Grafana | cephadm monitoring `port_map` |
| 9100 | node-exporter | cephadm monitoring `port_map` |
| 3100 | Loki (centralised logging) | cephadm monitoring `port_map` |
| 9080 | Promtail | cephadm monitoring `port_map` |
| 9926 | ceph-exporter | cephadm `DEFAULT_PORT` |
| 9464 | SNMP gateway | cephadm SNMP daemon `DEFAULT_PORT` |

The dashboard documentation points to Prometheus on 9283 and Node Exporter on 9100 when it describes scraping.

### Gateways and other services

| Port | Service | Source |
|---|---|---|
| 7480 | RGW default frontend (`beast port=7480`) | `rgw_frontends` default. A service spec's `rgw_frontend_port` overrides it. |
| 2049 | NFS (Ganesha) | cephadm NFS daemon `port_map` |
| 9587 | NFS exporter | cephadm NFS service `DEFAULT_EXPORTER_PORT` |
| 3260 | iSCSI | cephadm firewalld external ports |

Other gateways (SMB, NVMe-oF, Jaeger, and so on) have their own ports in their service specification. Check their pages.

### Monitor lookup through DNS

Without `mon_host` in `ceph.conf`, a client looks up the SRV record `_ceph-mon._tcp` in its DNS search domain. The service
name comes from `mon_dns_srv_name`, whose default is `ceph-mon`. Upstream example, with the search domain `example.com`:

```text
_ceph-mon._tcp.example.com. 60 IN SRV 10 20 6789 mon1.example.com.
_ceph-mon._tcp.example.com. 60 IN SRV 10 30 6789 mon2.example.com.
_ceph-mon._tcp.example.com. 60 IN SRV 20 50 6789 mon3.example.com.
```

The target names must lie in the same domain as the SRV record. To use a domain that is not the host's search domain, add
it to the service name: `mon_dns_srv_name = ceph-mon_other.net`. Test with an empty configuration file, so that no
`mon_host` setting is read:

```bash
printf '[global]\n' > ./srv.conf
ceph -c ./srv.conf -n client.admin -k /etc/ceph/ceph.client.admin.keyring mon stat
```

Lab output (19.2.3), for a target outside the domain

```text
unable to get monitor info from DNS SRV with service name: ceph-mon
resolved target not in search domain: mon.other.net / .example.com
monclient: get_monmap_and_config cannot identify monitors to contact
```

> **UNVERIFIED** — the kernel clients do not do this SRV lookup themselves; `mount.ceph` and `rbd` resolve monitors in user
> space. Test your mounts, including `/etc/fstab` at boot, before you remove `mon_host`.

Upstream: [looking up monitors through DNS](https://docs.ceph.com/en/umbrella/rados/configuration/mon-lookup-dns/).

## 10. Procedure

### Step 1 — Use what cephadm already opens

cephadm adds firewalld rules when it deploys a daemon, unless the host was bootstrapped or adopted with `--skip-firewalld`:

- Monitors: the firewalld service `ceph-mon`.
- Managers, MDS and OSDs: the firewalld service `ceph`.
- NFS: the firewalld service `nfs`.
- Every daemon with endpoints: the endpoint ports are opened explicitly (`open_ports`).
- Bootstrap: the dashboard port.

> **UNVERIFIED** — the port list inside the firewalld services `ceph` and `ceph-mon`. These definitions ship with the
> firewalld package, not with Ceph, and were not checked. Print them on a host with `firewall-cmd --info-service=ceph` and
> `firewall-cmd --info-service=ceph-mon` before you rely on them.

### Step 2 — Add rules by hand where cephadm does not

For hosts without firewalld, or for daemons deployed another way, upstream gives iptables rules. Set the variables to your
interface and subnet first:

```bash
IFACE=eth0
NET=10.10.10.0/24
iptables -A INPUT -i "$IFACE" -p tcp -s "$NET" --dport 6789 -j ACCEPT
iptables -A INPUT -i "$IFACE" -m multiport -p tcp -s "$NET" --dports 3300 -j ACCEPT
iptables -A INPUT -i "$IFACE" -m multiport -p tcp -s "$NET" --dports 6800:7568 -j ACCEPT
```

Repeat the last rule for the cluster network interface and its subnet. Rules made with `iptables` do not survive a reboot
unless the host saves them. The persistence method is the distribution's, not Ceph's.

### Step 3 — Open the dashboard and monitoring ports

If the dashboard or the monitoring stack is reached from outside its host, allow the ports from section 9 only for the
clients that need them, and nothing else.

## 11. Validation

From a client on the public network:

```bash
ceph -s
ceph mon stat
```

From another OSD host, on the cluster network, after the change:

```bash
ceph osd dump | grep '^osd\.' | head -3
ceph health detail
```

- `ceph mon stat` lists every monitor in quorum.
- `ceph osd dump` shows each OSD's address vector. On an OSD host, confirm listeners on the ports in section 9 with the
  host's socket listing tool (`ss -tlnp`). Ceph does not supply that tool.
- `ceph health detail` shows no `OSD_DOWN` or monitor reachability warning that did not exist before the change.

## 12. Rollback

Remove only the rule you added, and reload the firewall. Keep the rule list in the change record so the removal matches.
Never flush all rules on a host without console access.

## 13. Escalation

- A daemon is up but unreachable from one network: check the rules for that interface and subnet before anything else.
- Rules reloaded and daemons still do not connect: follow [network troubleshooting](network-troubleshooting.md).
- A host has lost SSH access after a firewall change: use console access, and do not repeat the change until the rule is understood.

## 14. Post-operation checks

- Update the firewall documentation for the site with the rules added.
- Repeat the port check after each upgrade, and compare the defaults with the source of the release you run.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/msgr2/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/>
- <https://docs.ceph.com/en/umbrella/mgr/dashboard/>
- <https://docs.ceph.com/en/umbrella/cephadm/install/>
