---
title: "Add hosts, labels and services"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Add hosts, labels and services

> **CAUTION** — adds hosts to the orchestrator, starts daemons on them and can move monitors and managers. Clients can
> see short latency while new daemons join. Adding a host does not remove data; the monitor and OSD placement
> steps change where data and quorum live, so do them in a quiet window.

## 1. Purpose

After [bootstrap](cephadm-bootstrap.md), bring the other hosts under cephadm, label them, and declare which services run
where. Services are declared with service specifications: small YAML documents applied with `ceph orch apply`.

## 2. Scope

Adding hosts, host labels, the `_admin` label, and service specifications for monitors, managers, OSDs, MDS, RGW and the
monitoring stack. Removing hosts is in [remove host](../removal/remove-host.md). Replacing a failed disk is in
[replace failed disk](../osd/replace-failed-disk.md). Scaling out an existing cluster is in [scale out](../lifecycle/scale-out.md).

## 3. Applicable versions

Verified against Umbrella 21.2.2 source (`src/pybind/mgr/orchestrator/module.py`, `src/python-common/ceph/deployment/service_spec.py`).
The service spec fields used here exist in that source.

## 4. Deployment method

cephadm only. Hosts must be reachable over SSH from the cephadm manager.

## 5. Prerequisites

- Bootstrap finished. `ceph -s` answers from `cephadm shell`.
- Each new host meets the [requirements](planning-and-hardware.md): Python 3, systemd, a container runtime, time sync,
  LVM2, and for Umbrella an x86-64-v3 CPU.
- The cluster's public SSH key is on each new host, see step 1.
- Each new host is added under the name its `hostname` reports. Use the short name: bootstrap refuses a dotted host name unless `--allow-fqdn-hostname` is given, and the host management page warns that the name given to `ceph orch host add` must match the host.

## 6. Required privileges

`client.admin`, from `cephadm shell` on the bootstrap host or on a host with the `_admin` label. The SSH key owner on
the new hosts needs root, or passwordless sudo for a non-root `--ssh-user`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Monitor count changed to an even number | Medium | No gain in fault tolerance | Use 3 or 5 monitors |
| Monitor placed on a host with an OSD data drive | Medium | Slow monitor, data-drive contention | Monitors on dedicated or OS drives, see planning |
| `orch apply osd --all-available-devices` takes every free disk | Medium | Large rebalance starts | Use `--dry-run` or a spec with filters first |
| Host added with a wrong address | Medium | Orchestrator cannot reach it | Give the address explicitly; check `ceph orch host ls` |
| Two managers on one host with the same port | Low | Manager fails to start | Let the placement spread managers across hosts |
| Service spec applied with a typo | Medium | Unintended daemons or removed ones | Always `--dry-run` first |

## 8. Pre-operation health checks

```bash
ceph -s
ceph orch host ls
ceph orch ls
ceph orch ps | grep -v running
```

`HEALTH_OK` alone does not authorise this change. Also check that the new host has free disks you intend to use, and that
the monitor count change keeps quorum healthy. The full gate list is in [pre-upgrade checks](../upgrades/pre-upgrade-checks.md)
for the general pattern.

## 9. Procedure

### Step 1 — Copy the cluster SSH key to each new host

Run on the bootstrap host, once per new host:

```bash
NEW_HOST=ceph-osd-01
ssh-copy-id -f -i /etc/ceph/ceph.pub root@$NEW_HOST
```

### Step 2 — Add the host

```bash
NEW_HOST=ceph-osd-01
NEW_ADDR=10.10.10.21
ceph orch host add "$NEW_HOST" "$NEW_ADDR" --labels osd
```

Give the address explicitly. If you leave it out, the host name is resolved through DNS. Labels can also be added later
with `ceph orch host label add`:

```bash
ceph orch host label add "$NEW_HOST" osd
ceph orch host label rm "$NEW_HOST" osd          # to undo
```

Cephadm checks the host when it is added. A failed check stops the add and reports why.

### Step 3 — Set the special labels that matter

These labels start with `_` and have a meaning to cephadm. The list below is from the upstream host management page.

| Label | Effect |
|---|---|
| `_admin` | Copy `ceph.conf` and the `client.admin` keyring to `/etc/ceph` on this host. |
| `_no_schedule` | Do not place daemons here. Adding it to a host with daemons moves them away (OSDs are not moved). |
| `_no_conf_keyring` | Do not deploy `ceph.conf` or client keyrings here. |
| `_no_autotune_memory` | Do not autotune daemon memory on this host. |

Give a second and third host the `_admin` label so the CLI works on more than one host:

```bash
ceph orch host label add ceph-mon-02 _admin
```

### Step 4 — Place the monitors

Use three monitors for a small cluster, and five once the cluster has five or more hosts. Upstream says most clusters do
not benefit from seven or more.

To place monitors by hand, first stop cephadm from placing them automatically:

```bash
ceph orch apply mon --unmanaged
ceph orch daemon add mon ceph-mon-02:10.10.10.12
ceph orch daemon add mon ceph-mon-03:10.10.10.13
```

To return to automatic placement, use labels so that new labelled hosts get a monitor:

```yaml
service_type: mon
service_name: mon
placement:
  count: 3
  label: mon
```

Apply it after a dry run:

```bash
cat > mon.yaml <<'EOF'
service_type: mon
service_name: mon
placement:
  count: 3
  label: mon
EOF
ceph orch apply -i mon.yaml --dry-run
ceph orch apply -i mon.yaml
```

Changing the address of an existing monitor is not covered by this SOP. It is CRITICAL and is in
[change the public network](../../networking/change-public-network.md).

### Step 5 — Place the managers

Two managers give a standby:

```yaml
service_type: mgr
service_name: mgr
placement:
  count: 2
```

Restrict manager addresses to one network with the `networks` field, as upstream shows for the MGR service:

```yaml
service_type: mgr
networks:
- 10.10.10.0/24
```

### Step 6 — Declare the OSD service

For the first OSDs, use the spec in [add OSD](../osd/add-osd.md), which covers device filters and the DB and WAL
devices. The short form used by upstream consumes every available device on matching hosts:

```bash
ceph orch apply osd --all-available-devices --dry-run
```

Read the dry run before running it without the flag. Devices that cephadm considers unavailable are not used. To see why a
device is rejected, run `ceph orch device ls --wide`, which prints the reject reasons.

### Step 7 — Declare MDS, RGW and monitoring

MDS: one spec per filesystem. The service id is the filesystem name, and the count is the number of daemons:

```bash
ceph orch apply mds cephfs 2
```

RGW: upstream example, port 8080 and two per host on hosts labelled `rgw`:

```yaml
service_type: rgw
service_id: foo
placement:
  label: rgw
  count_per_host: 2
spec:
  rgw_frontend_port: 8080
```

Realm, zone, SSL and frontend options are in [deploy RGW](../../storage/rgw/deploy-rgw.md).

Monitoring: the stack (Prometheus, Grafana, Alertmanager, node-exporter) is deployed by bootstrap unless
`--skip-monitoring-stack` was given. To place or change it, use specs such as:

```yaml
service_type: prometheus
placement:
  count: 1
---
service_type: grafana
placement:
  count: 1
---
service_type: alertmanager
placement:
  count: 1
```

Default ports, from the cephadm source: Prometheus 9095, node-exporter 9100, Grafana 3000, Alertmanager 9093 (web) and
9094 (cluster), Loki 3100, Promtail 9080. See [ports and firewall](../../networking/ports-and-firewall.md).

### Step 8 — Check each spec before you apply it

Export what the cluster has, so you can see the current specs and keep them in version control:

```bash
ceph orch ls --export > current-specs.yaml
ceph orch ls
```

### Step 9 — Ingress for RGW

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
- Allow VRRP between the ingress hosts ([ports and firewall](../../networking/ports-and-firewall.md)).
- For TLS add `ssl: true` with a certificate from your PKI. The keys changed with the certificate manager in newer releases, so follow the RGW service page of **your** release.

```bash
ceph orch apply -i ingress.yaml
curl -sS -o /dev/null -w '%{http_code}\n' http://10.10.10.100/
```

### Step 10 — Dashboard

Bootstrap enables it on port 8443 of the active MGR.

```bash
ceph mgr services
```

Create named users with small roles instead of sharing `admin`: [dashboard accounts](../../security/dashboard-accounts.md). The optional `mgmt-gateway` service can give one stable entry point for the dashboard and the monitoring tools; check the dashboard documentation of your release before you use it.

### Step 11 — First pool

```bash
ceph osd pool create rbd
rbd pool init rbd
ceph osd pool ls detail
```

The PG autoscaler chooses the number of PGs. For a large pool, say so at creation with `--bulk`.

## 10. Expected output

Illustrative output of `ceph orch host ls` after two hosts are added. Values are made up.

```text
Illustrative output
HOST         ADDR         LABELS          STATUS
ceph-mon-01  10.10.10.11  _admin mon
ceph-mon-02  10.10.10.12  _admin mon
ceph-osd-01  10.10.10.21  osd
3 hosts in cluster
```

## 11. Validation

```bash
ceph orch host ls
ceph orch ls
ceph orch ps | grep -v running
ceph mon stat
ceph -s
```

- Each new host appears with the expected labels and a status that is not `offline`.
- `ceph orch ls` shows the mon count you declared (3 or 5), mgr count 2, and each service you applied.
- `ceph orch ps | grep -v running` prints nothing for the services you changed.
- `ceph mon stat` lists every monitor in quorum.

## 12. Rollback

- A host added by mistake: `ceph orch host rm` is in [remove host](../removal/remove-host.md). Drain it first.
- A service spec applied by mistake: re-apply the previous spec from `current-specs.yaml`, or set `unmanaged: true`
  for that service so cephadm stops changing it.
- Monitors added by mistake: remove the extra monitor with [remove monitor](../removal/remove-monitor.md). Never remove a
  monitor in a cluster that has only two working monitors.

## 13. Escalation

- Quorum lost while adding or moving monitors: stop, and follow [monitor quorum loss](../../runbooks/mon-quorum-loss.md).
- Orchestrator cannot reach a host: check SSH and the host address first ([SSH configuration](https://docs.ceph.com/en/umbrella/cephadm/host-management/#cephadm-ssh-configuration)).
- Daemons do not start on a new host: follow [restart daemons](../lifecycle/restart-daemons.md) only after the logs have been read.

## 14. Post-operation checks

- Save `ceph orch ls --export` output with the change record.
- Check the monitoring stack shows the new hosts ([dashboards](../../monitoring/dashboards.md)).
- Confirm the `_admin` hosts have `/etc/ceph/ceph.conf` and the keyring.
- Watch `ceph -s` for an hour; expect recovery traffic only if OSDs were added.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/host-management/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/mon/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/mgr/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/rgw/>
