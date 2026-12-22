---
title: "Deployment scenarios and service specifications"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Deployment scenarios and service specifications

> **CAUTION** — applying an OSD specification makes cephadm take over every matching empty drive, now and in future. Always preview it first.

Pick a topology, change names and addresses, and use the file with `cephadm bootstrap --apply-spec` or `ceph orch apply -i`. Every YAML key on this page was found in the service-spec sources of 21.2.2 (`src/python-common/ceph/deployment`). The specifications were not applied to a cluster, and the "Survives" column is arithmetic from the placement rules, not a test result.2.2. They were not applied to real hosts.

| Scenario | Hosts | Survives | Use |
|---|---|---|---|
| [Single node](#single-node-laboratory) | 1 | One drive | Laboratory only |
| [Three nodes](#three-nodes) | 3 | One host, without self-healing | Small or edge sites |
| [Five nodes](#five-node-production) | 5 | Two MONs; one host with self-healing | Default for production |
| [Racks](#multi-node-high-availability-across-racks) | 9 or more | One rack | Larger sites |
| [Dedicated roles](#dedicated-monmgr-and-storage-nodes) | 3 + n | As designed | Many OSDs, heavy load |
| [Hyperconverged, external, Kubernetes](external-and-hyperconverged.md) | – | – | See that page |

## How to use a specification

```bash
ceph orch apply -i cluster.yaml --dry-run
```

The preview of OSD specs needs the host inventory, which can take some minutes to appear. Repeat the command until the device list is complete, check it, and then apply:

```bash
ceph orch apply -i cluster.yaml
ceph orch ls
ceph orch ps
```

- One file holds many documents separated by `---`. Keep it in version control; it contains no secrets.
- Applying a service again **replaces** the earlier specification of that service.
- `ceph orch ls --export` prints the current state as a file.

## Single-node laboratory

Bootstrap with `--single-host-defaults`. It sets `osd_crush_chooseleaf_type=0`, `osd_pool_default_size=2` and `mgr_standby_modules=false`, so that PGs become clean on one host.

```bash
MON_IP=10.10.10.11
sudo cephadm --image quay.io/ceph/ceph:v21.2.2 bootstrap --mon-ip "$MON_IP" --single-host-defaults
sudo cephadm shell -- ceph orch apply osd --all-available-devices
```

- There is no protection against the loss of the host. Never put real data here.
- Run two MGR daemons, so that a failover is possible: `ceph orch apply mgr 2`.
- Do not mount kernel RBD or CephFS on the same host as the OSDs: it can deadlock. Use a VM as the client.
- `--all-available-devices` keeps taking every new empty drive. To stop that: `ceph orch apply osd --all-available-devices --unmanaged=true`.

## Three nodes

All roles on all hosts. With `size=3` each host holds one copy: after a host failure the cluster keeps working, but it cannot restore the third copy until the host is back.

```yaml
service_type: host
hostname: ceph-node-01
addr: 10.10.10.11
labels: [_admin, mon, mgr, osd]
---
service_type: host
hostname: ceph-node-02
addr: 10.10.10.12
labels: [_admin, mon, mgr, osd]
---
service_type: host
hostname: ceph-node-03
addr: 10.10.10.13
labels: [mon, osd]
---
service_type: mon
placement:
  label: mon
---
service_type: mgr
placement:
  label: mgr
---
service_type: osd
service_id: all_flash
placement:
  label: osd
spec:
  data_devices:
    rotational: 0
    size: '1T:'
```

Use replication, not erasure coding. With k=2, m=1 and `min_size=2`, a pool goes on writing after one host failure with no redundancy at all. Upstream recommends `min_size` of K+1 or more (`doc/rados/operations/erasure-code.rst`). The default `min_size` for an EC pool of this shape was not verified.

## Five-node production

Five monitors, two managers, HDD OSDs with NVMe DB devices, CephFS, RGW behind an ingress address, and monitoring. This is the reference example of this handbook.

```yaml
service_type: host
hostname: ceph-node-01
addr: 10.10.10.11
labels: [_admin, mon, mgr, osd, rgw]
---
service_type: host
hostname: ceph-node-02
addr: 10.10.10.12
labels: [_admin, mon, mgr, osd, rgw]
---
service_type: host
hostname: ceph-node-03
addr: 10.10.10.13
labels: [mon, osd, rgw, mds]
---
service_type: host
hostname: ceph-node-04
addr: 10.10.10.14
labels: [mon, osd, mds, monitoring]
---
service_type: host
hostname: ceph-node-05
addr: 10.10.10.15
labels: [mon, osd, mds, monitoring]
---
service_type: mon
placement:
  label: mon
---
service_type: mgr
placement:
  label: mgr
---
service_type: osd
service_id: hdd_nvme_db
placement:
  label: osd
spec:
  data_devices:
    rotational: 1
    size: '7T:'
  db_devices:
    rotational: 0
    size: '900G:4T'
---
service_type: mds
service_id: cephfs
placement:
  label: mds
---
service_type: rgw
service_id: default
placement:
  label: rgw
spec:
  rgw_frontend_port: 8080
---
service_type: ingress
service_id: rgw.default
placement:
  label: rgw
spec:
  backend_service: rgw.default
  virtual_ip: 10.10.10.100/24
  frontend_port: 80
  monitor_port: 1967
---
service_type: prometheus
placement:
  label: monitoring
---
service_type: alertmanager
placement:
  label: monitoring
---
service_type: grafana
placement:
  label: monitoring
  count: 1
---
service_type: node-exporter
placement:
  host_pattern: '*'
---
service_type: ceph-exporter
placement:
  host_pattern: '*'
```

- The MDS service serves a file system called `cephfs`, which you must still create ([add hosts and services](add-hosts-and-services.md)).
- Add TLS before production use of RGW: `ssl` options in the ingress specification.
- All five hosts carry a MON, so losing two keeps the quorum.
- The filters are examples. The `size` filters keep the boot drives out; compare them with `ceph orch device ls --wide`.

## Multi-node high availability across racks

Put the location into the host entry when you add the host. It is used only at that first time; later changes need CRUSH commands ([CRUSH](../../storage/pools-and-crush.md)).

```yaml
service_type: host
hostname: ceph-osd-01
addr: 10.10.10.21
labels: [osd, mon]
location:
  root: default
  rack: rack1
---
service_type: host
hostname: ceph-osd-04
addr: 10.10.10.24
labels: [osd, mon]
location:
  root: default
  rack: rack2
---
service_type: host
hostname: ceph-osd-07
addr: 10.10.10.27
labels: [osd, mon]
location:
  root: default
  rack: rack3
---
service_type: mon
placement:
  label: mon
```

Repeat the host block for the other hosts of each rack. Then make pools use the rack as the failure domain:

```bash
ceph osd tree
ceph osd crush rule create-replicated replicated_rack default rack
ceph osd crush rule ls
```

- With `size=3` you need three racks, and four for self-healing after the loss of a rack.
- Spread monitors so that no rack holds a majority: 1+1+1 or 2+2+1.
- Set the rule before you load data. Changing it later moves most of it.
- Two sites need stretch mode with a tie-breaker monitor in a third place. That is a different design: read the upstream stretch-mode page first.

## Dedicated MON/MGR and storage nodes

For many OSDs, or where recovery load must not disturb monitors:

```yaml
service_type: host
hostname: ceph-mon-01
addr: 10.10.10.11
labels: [_admin, mon, mgr]
---
service_type: host
hostname: ceph-mon-02
addr: 10.10.10.12
labels: [_admin, mon, mgr]
---
service_type: host
hostname: ceph-mon-03
addr: 10.10.10.13
labels: [mon, monitoring]
---
service_type: host
hostname: ceph-osd-01
addr: 10.10.10.21
labels: [osd]
---
service_type: host
hostname: ceph-osd-02
addr: 10.10.10.22
labels: [osd]
---
service_type: host
hostname: ceph-osd-03
addr: 10.10.10.23
labels: [osd]
---
service_type: host
hostname: ceph-osd-04
addr: 10.10.10.24
labels: [osd]
---
service_type: mon
placement:
  label: mon
---
service_type: mgr
placement:
  label: mgr
---
service_type: osd
service_id: nvme
placement:
  label: osd
spec:
  data_devices:
    rotational: 0
    size: '1T:'
  encrypted: true
```

Storage nodes then need no `_admin` label, so the admin keyring stays on two hosts. `encrypted: true` uses dm-crypt with keys kept in the MON store; decide now, because changing it means recreating the OSDs.

## Official references

- [Service management](https://docs.ceph.com/en/umbrella/cephadm/services/)
- [Host management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [OSD service](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [RGW service and ingress](https://docs.ceph.com/en/umbrella/cephadm/services/rgw/)
- [Stretch mode](https://docs.ceph.com/en/umbrella/rados/operations/stretch-mode/)
