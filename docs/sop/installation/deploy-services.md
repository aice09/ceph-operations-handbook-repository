---
title: "Deploy services with cephadm"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Deploy services with cephadm

> **CAUTION** — an OSD specification takes over all matching empty drives, now and later. Every `ceph orch apply` replaces the service's earlier placement.

## 1. Purpose

Deploy MON, MGR, OSD, MDS, RGW with ingress, dashboard and monitoring on a bootstrapped cluster.

## 2. Scope

First deployment. For later changes see [add OSDs](../osd/add-osd.md), [RGW](../../storage/README.md) and [monitoring](../../monitoring/README.md).

## 3. Applicable versions

Squid, Tentacle and Umbrella. Differences are marked. The YAML was validated with the v21.2.2 classes.

## 4. Deployment method

cephadm orchestrator.

## 5. Prerequisites

- [Bootstrap](cephadm-bootstrap.md) finished, all hosts in `ceph orch host ls` without errors.
- Labels assigned as in [scenarios.md](scenarios.md).
- Drives known by serial number, and none with data you need.

## 6. Required privileges

`client.admin`, on a host with the `_admin` label or in `cephadm shell`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| OSD filter matches the wrong drives | Medium | Drives formatted | Empty drives only are used; `--dry-run`; narrow filters |
| New drives become OSDs unexpectedly | Medium | Unplanned data movement | Set the OSD service to unmanaged after deployment |
| Placement matches too few hosts | Medium | Daemons removed, quorum weakened | Set labels first; `--dry-run` |
| Virtual IP already in use | Low | S3 outage | Check with `ping` and your IPAM |

## 8. Pre-operation health checks

```bash
ceph -s
ceph orch status
ceph orch host ls
ceph orch device ls --wide --refresh
```

Every drive you intend to use must show `AVAILABLE Yes`. The reject reasons explain the others.

## 9. Procedure

### Step 1 — Monitors and managers

```bash
ceph orch apply mon --placement="label:mon" --dry-run
ceph orch apply mon --placement="label:mon"
ceph orch apply mgr --placement="label:mgr"
ceph mon stat
ceph mgr stat
```

Three monitors, five from five hosts on. Two managers at least. If monitors must be on certain subnets only, set `ceph config set mon public_network 10.10.10.0/24` first.

### Step 2 — OSDs

Write a specification with an ID of your own:

```yaml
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
```

Common variations below `spec:`

| Key | Effect |
|---|---|
| `data_devices: {all: true}` | Every available drive |
| `data_devices: {paths: [/dev/sdb]}` | Named drives. Names can change at reboot; prefer filters |
| `data_devices: {model: 'MODEL'}`, `vendor`, `limit: 4` | Other filters |
| `db_slots: 12` | Number of DB volumes per DB device |
| `encrypted: true`, `tpm2: true` | dm-crypt, with the key sealed in the TPM |
| `osds_per_device: 2` | Split very fast, large NVMe |
| `crush_device_class: nvme` | Set the device class |

The size of a DB volume cannot be changed easily later. Preview, and compare the list with your serial numbers:

```bash
ceph orch apply -i osd.yaml --dry-run
```

Then apply and follow the progress:

```bash
ceph orch apply -i osd.yaml
ceph orch ps --daemon-type osd
ceph osd tree
```

When all OSDs are up, stop cephadm from taking further drives:

```bash
ceph orch set-unmanaged osd.hdd_nvme_db
ceph orch ls osd
```

Use `ceph orch set-managed osd.hdd_nvme_db` before you add or replace drives. In a laboratory, `ceph orch apply osd --all-available-devices` replaces this whole step.

### Step 3 — CephFS (MDS)

```bash
ceph fs volume create cephfs --placement="label:mds"
ceph fs status cephfs
```

This creates the pools, the file system and the MDS daemons. Have one more MDS than the number of active ranks, so that there is a standby. If a specification with `service_id: cephfs` exists already, the same command creates only what is missing.

### Step 4 — RGW

```yaml
service_type: rgw
service_id: default
placement:
  label: rgw
  count_per_host: 1
networks:
  - 10.10.10.0/24
spec:
  rgw_frontend_port: 8080
```

```bash
ceph orch apply -i rgw.yaml
ceph orch ps --daemon-type rgw
RGW_HOST=10.10.10.11
curl -sS -o /dev/null -w '%{http_code}\n' "http://$RGW_HOST:8080/"
```

The answer is `200` for an anonymous request. If you plan multisite, create the realm, zonegroup and zone first and set `rgw_realm`, `rgw_zonegroup` and `rgw_zone`.

### Step 5 — Ingress for RGW

HAProxy balances over the RGW daemons, and keepalived holds the virtual IP.

```yaml
service_type: ingress
service_id: rgw.default
placement:
  label: rgw
spec:
  backend_service: rgw.default
  virtual_ip: 10.10.10.100/24
  frontend_port: 80
  monitor_port: 1967
```

- `frontend_port` and `monitor_port` are both required, and must not collide with the RGW port on the same host.
- Upstream recommends at least three RGW and three ingress hosts.
- Allow VRRP between the ingress hosts ([firewall](../../networking/firewall-dns.md)).
- For TLS add `ssl: true` with a certificate from your PKI. The keys changed with the certificate manager in newer releases, so follow the RGW service page of **your** release.

```bash
ceph orch apply -i ingress.yaml
curl -sS -o /dev/null -w '%{http_code}\n' http://10.10.10.100/
```

### Step 6 — Dashboard

Bootstrap enables it on port 8443 of the active MGR.

```bash
ceph mgr services
```

Create named users with small roles instead of sharing `admin`: [dashboard accounts](../../security/dashboard-accounts.md). From Tentacle on, the optional `mgmt-gateway` service gives one stable entry point for the dashboard and the monitoring tools.

### Step 7 — Monitoring

Bootstrap deploys it unless you used `--skip-monitoring-stack`. Adjust the placement:

```bash
ceph orch apply node-exporter --placement="*"
ceph orch apply ceph-exporter --placement="*"
ceph orch apply prometheus --placement="label:monitoring"
ceph orch apply alertmanager --placement="label:monitoring"
ceph orch apply grafana --placement="label:monitoring count:1"
ceph orch ps
```

Two Prometheus daemons collect independently; that is redundancy, not a cluster. Alert receivers and authentication for the stack are in [monitoring](../../monitoring/README.md).

### Step 8 — First pool

```bash
ceph osd pool create rbd
rbd pool init rbd
ceph osd pool ls detail
```

The PG autoscaler chooses the number of PGs. For a large pool, say so at creation with `--bulk`.

## 10. Expected output

`Illustrative output` of `ceph orch ls` for the five-node example:

```text
NAME                PORTS                RUNNING  REFRESHED  AGE  PLACEMENT
alertmanager        ?:9093,9094              2/2  2m ago     1h   label:monitoring
ceph-exporter       ?:9926                   5/5  2m ago     1h   *
grafana             ?:3000                   1/1  2m ago     1h   count:1;label:monitoring
ingress.rgw.default 10.10.10.100:80,1967     6/6  2m ago     1h   label:rgw
mds.cephfs                                   3/3  2m ago     1h   label:mds
mgr                                          2/2  2m ago     1h   label:mgr
mon                                          5/5  2m ago     1h   label:mon
node-exporter       ?:9100                   5/5  2m ago     1h   *
osd.hdd_nvme_db                               60  2m ago     1h   <unmanaged>
prometheus          ?:9095                   2/2  2m ago     1h   label:monitoring
rgw.default         ?:8080                   3/3  2m ago     1h   label:rgw
```

Ingress counts two daemons per host: HAProxy and keepalived.

## 11. Validation

```bash
ceph -s
ceph orch ls
ceph orch ps --refresh
ceph osd df tree
ceph osd pool autoscale-status
ceph health detail
```

- RUNNING equals the expected number for every service.
- OSDs have the right device class and lie under the right host and rack.
- All PGs are `active+clean`.

## 12. Rollback

| Service | Undo |
|---|---|
| MON, MGR, monitoring | Apply the earlier specification again |
| RGW, ingress, MDS without data | `ceph orch rm rgw.default` stops and removes the daemons. Pools stay |
| OSD | Removing the service entry does **not** remove OSDs. Use [remove-osd](../removal/remove-osd.md) |
| Pools, file systems | Deleting them destroys data: [removal SOPs](../removal/README.md) |

Drives that became OSDs have been formatted. Their earlier content is gone.

## 13. Escalation

| Symptom | Check |
|---|---|
| Nothing happens after `apply` | `ceph log last cephadm`, `ceph orch ls --format yaml` (events), `ceph health detail` |
| Drive is not offered | `ceph orch device ls --wide`: reject reasons |
| OSD created on the wrong drives | Stop with `ceph orch set-unmanaged`, then remove the OSDs properly |
| Daemon in `error` state | On its host: `sudo cephadm logs --name DAEMON` |
| Placement cannot be satisfied | Labels, `_no_schedule`, port conflicts |

## 14. Post-operation checks

- [ ] OSD services unmanaged, or their filters accepted on purpose.
- [ ] `ceph orch ls --export` saved in version control, after a check that it holds no secrets.
- [ ] [Post-installation validation](post-install-validation.md) complete.

## 15. Official references

- [Service management](https://docs.ceph.com/en/umbrella/cephadm/services/)
- [OSD](https://docs.ceph.com/en/umbrella/cephadm/services/osd/), [MON](https://docs.ceph.com/en/umbrella/cephadm/services/mon/), [MGR](https://docs.ceph.com/en/umbrella/cephadm/services/mgr/), [MDS](https://docs.ceph.com/en/umbrella/cephadm/services/mds/)
- [RGW and ingress](https://docs.ceph.com/en/umbrella/cephadm/services/rgw/), [monitoring](https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/)
- [Management gateway](https://docs.ceph.com/en/umbrella/cephadm/services/mgmt-gateway/)
