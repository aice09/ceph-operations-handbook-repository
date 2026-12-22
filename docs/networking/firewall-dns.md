---
title: "Firewall rules and DNS"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Firewall rules and DNS

> **CAUTION** — a wrong rule set can cut SSH and stop the OSDs on a host. Change one host at a time, with console access.

## Ports

| Service | TCP port | Source |
|---|---|---|
| MON msgr2 / msgr1 | 3300 / 6789 | Clients, all cluster hosts |
| OSD, MGR, MDS | 6800-7568 | Clients, all cluster hosts; OSDs also on the cluster network |
| SSH, for the cephadm MGR | 22 | MGR hosts, administrators |
| Dashboard | 8443 (HTTPS) | Administrators, Prometheus hosts |
| MGR Prometheus module | 9283 | Prometheus hosts |
| cephadm service discovery | 8765 | Prometheus hosts |
| cephadm agent (optional) | 7150 and up | Cluster hosts |
| node-exporter / ceph-exporter | 9100 / 9926 | Prometheus hosts |
| Prometheus / Alertmanager | 9095 / 9093, 9094 | Administrators, MGR and monitoring hosts |
| Grafana | 3000 | Administrators' browsers |
| Loki / Promtail or Alloy | 3100 / 9080 | Cluster hosts, Grafana |
| RGW | 80 or 443, or the spec's port | S3 clients or ingress hosts |
| Ingress | `frontend_port`, `monitor_port` from the spec | S3 clients; monitoring |
| keepalived | IP protocol 112 (VRRP), no port | Between ingress hosts |
| NFS | 2049; NFS over RDMA 20049 (Umbrella) | NFS clients |
| iSCSI gateway | 3260, API 5000 | Initiators, MGR hosts |

- An OSD uses up to four ports, and ports are not fixed. Open the whole range 6800-7568 (`ms_bind_port_min`, `ms_bind_port_max`).
- Allow ICMP. Blocking "fragmentation needed" messages breaks path MTU discovery.
- Hosts also need NTP and DNS, and HTTPS to the image registry.

## firewalld

cephadm opens the ports of the daemons it places, permanently, if firewalld is running. It does so in the default zone only, and does not restrict sources. If the Ceph interfaces are in another zone, open the ports yourself.

> **The packaged `ceph` service is too narrow.** In firewalld 2.1.1 (Ubuntu 24.04) `ceph.xml` contains 6800-7300, while Ceph binds up to 7568. Dense hosts can go past 7300. Add the full range as below.

Create one zone per Ceph network:

```bash
sudo firewall-cmd --permanent --new-zone=ceph-public
sudo firewall-cmd --permanent --zone=ceph-public --add-source=10.10.10.0/24
sudo firewall-cmd --permanent --zone=ceph-public --add-source=10.10.30.0/24
sudo firewall-cmd --permanent --zone=ceph-public --add-service=ssh
sudo firewall-cmd --permanent --zone=ceph-public --add-service=ceph-mon
sudo firewall-cmd --permanent --zone=ceph-public --add-port=6800-7568/tcp
sudo firewall-cmd --permanent --new-zone=ceph-cluster
sudo firewall-cmd --permanent --zone=ceph-cluster --add-source=10.10.20.0/24
sudo firewall-cmd --permanent --zone=ceph-cluster --add-port=6800-7568/tcp
sudo firewall-cmd --check-config
sudo firewall-cmd --reload
sudo firewall-cmd --zone=ceph-public --list-all
```

`ceph-mon` contains 3300 and 6789. A source zone takes precedence over the interface's zone, so also add the monitoring, dashboard and RGW ports here if hosts in these subnets need them. On ingress hosts:

```bash
sudo firewall-cmd --permanent --zone=ceph-public --add-protocol=vrrp
sudo firewall-cmd --permanent --zone=ceph-public --add-service=https
sudo firewall-cmd --reload
```

## nftables

cephadm does not manage nftables. This complete rule set passed `nft -c` (syntax check). Remove the lines for services the host does not run.

```text
#!/usr/sbin/nft -f
table inet ceph
delete table inet ceph
table inet ceph {
  set ceph_nets {
    type ipv4_addr
    flags interval
    elements = { 10.10.10.0/24, 10.10.20.0/24 }
  }
  set client_nets {
    type ipv4_addr
    flags interval
    elements = { 10.10.10.0/24, 10.10.30.0/24 }
  }
  set admin_nets {
    type ipv4_addr
    flags interval
    elements = { 10.10.40.0/24 }
  }
  chain input {
    type filter hook input priority filter; policy drop;
    ct state established,related accept
    ct state invalid drop
    iif "lo" accept
    ip protocol icmp accept
    meta l4proto ipv6-icmp accept
    ip saddr { 10.10.40.0/24, 10.10.10.0/24 } tcp dport 22 accept
    ip saddr @client_nets tcp dport { 3300, 6789 } accept comment "mon msgr2 and msgr1"
    ip saddr @client_nets tcp dport 6800-7568 accept comment "osd, mgr, mds"
    ip saddr @ceph_nets tcp dport 6800-7568 accept comment "osd replication and heartbeat"
    ip saddr @client_nets tcp dport { 80, 443 } accept comment "rgw or ingress"
    ip saddr @admin_nets tcp dport { 8443, 3000, 9093, 9095 } accept comment "dashboard, grafana, alertmanager, prometheus"
    ip saddr @ceph_nets tcp dport { 7150, 8443, 8765, 9093, 9094, 9095, 9100, 9283, 9926 } accept comment "cephadm and monitoring"
    ip saddr @ceph_nets ip protocol vrrp accept comment "keepalived"
    limit rate 5/minute log prefix "ceph-drop: "
  }
}
```

The policy is `drop`, so whatever is not listed is blocked, including on interfaces unrelated to Ceph. Use nftables or firewalld on a host, not both. Load the file with an automatic removal after two minutes, in case it locks you out:

```bash
sudo nft -c -f /etc/nftables.d/ceph.nft
sudo systemd-run --on-active=120 --unit=nft-rollback /usr/sbin/nft delete table inet ceph
sudo nft -f /etc/nftables.d/ceph.nft
```

Open a **new** SSH session, check the daemons, then cancel the rollback and make the file persistent through your distribution's `nftables.service`:

```bash
sudo systemctl stop nft-rollback.timer
sudo nft list table inet ceph
```

Reloading firewall rules can disturb Docker and Podman. Upstream advises host maintenance mode, one host after the other. Do not use `nft flush ruleset` on a container host: it also deletes the container engine's rules.

## Check reachability

From a client or another node:

```bash
MON=10.10.10.11
for p in 3300 6789; do
  timeout 3 bash -c "</dev/tcp/$MON/$p" && echo "$p open" || echo "$p closed"
done
```

On a node, list the ports Ceph uses: `sudo ss -tlnp | grep -E 'ceph|radosgw'`.

## DNS and host names

- `hostname` must return the exact name used in `ceph orch host add`. Short names are the norm; `cephadm bootstrap` refuses a dotted name without `--allow-fqdn-hostname`.
- cephadm connects to the address stored for the host. Give it explicitly, so that DNS is not needed to manage the cluster: `ceph orch host add ceph-osd-01 10.10.10.21`.
- Do not map the host's own name to `127.0.1.1` if other tools use it to find the public address.
- `mon_host` can be one DNS name with several A records; all are tried. `ceph.conf` with IP addresses keeps working when DNS is down.
- RGW virtual-host buckets need a wildcard record: `*.s3.example.com`.

### Find monitors through SRV records

Without `mon_host`, clients look up `_ceph-mon._tcp` in the DNS search domain. The service name comes from `mon_dns_srv_name` (default `ceph-mon`).

```text
ceph-mon-01.example.com. 60 IN A   10.10.10.11
ceph-mon-02.example.com. 60 IN A   10.10.10.12
ceph-mon-03.example.com. 60 IN A   10.10.10.13
_ceph-mon._tcp.example.com. 60 IN SRV 10 20 3300 ceph-mon-01.example.com.
_ceph-mon._tcp.example.com. 60 IN SRV 10 20 3300 ceph-mon-02.example.com.
_ceph-mon._tcp.example.com. 60 IN SRV 10 20 3300 ceph-mon-03.example.com.
```

Rules found in the source and checked in the lab with 19.2.3:

- Port 3300 gives a v2 address and 6789 a v1 address. For any other port both protocols are tried. The upstream example uses 6789; prefer 3300.
- The target must be in the same domain as the SRV record. Otherwise the client fails with `resolved target not in search domain`.
- To use a domain other than the host's search domain, append it to the option: `mon_dns_srv_name = ceph-mon_example.com`.
- `mon_host` in `ceph.conf` takes precedence. Remove it from clients that should use SRV.

Test it with an otherwise empty configuration:

```bash
dig +short SRV _ceph-mon._tcp.example.com
printf '[global]\n' > /tmp/srv.conf
ceph -c /tmp/srv.conf -n client.admin -k /etc/ceph/ceph.client.admin.keyring mon stat
```

`Lab output (19.2.3)` for a target outside the domain:

```text
unable to get monitor info from DNS SRV with service name: ceph-mon
resolved target not in search domain: mon.other.net / .example.com
monclient: get_monmap_and_config cannot identify monitors to contact
```

> **UNVERIFIED** — the kernel clients do not do this SRV lookup themselves; `mount.ceph` and `rbd` resolve monitors in user space. Test your mounts, including `/etc/fstab` at boot, before you remove `mon_host`.

## Official references

- [Network configuration reference](https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/)
- [Looking up monitors through DNS](https://docs.ceph.com/en/umbrella/rados/configuration/mon-lookup-dns/)
- [cephadm host management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [firewalld `ceph.xml`](https://github.com/firewalld/firewalld/blob/v2.1.1/config/services/ceph.xml)
