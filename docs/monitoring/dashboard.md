---
title: "Ceph Dashboard"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Ceph Dashboard

The dashboard is a module of `ceph-mgr`. It runs on the active manager only. Standby managers redirect to it. It is not a separate service, so a manager failover interrupts it for some seconds.

Accounts, roles and login policy are in [Dashboard accounts](../security/dashboard-accounts.md). The REST API is in [Dashboard REST API](../api/dashboard-rest-api.md).

## Find it

```bash
ceph mgr services
```

Illustrative output

```json
{
    "dashboard": "https://10.10.10.11:8443/",
    "prometheus": "http://10.10.10.11:9283/"
}
```

An empty result or a missing `dashboard` key means that the module is not enabled or did not start.

## Enable it

cephadm enables it during bootstrap. In a package-based cluster, install `ceph-mgr-dashboard` on every manager host first. Then:

```bash
ceph mgr module enable dashboard
ceph dashboard create-self-signed-cert
umask 077
PWFILE=$(mktemp)
read -rs -p 'Password: ' PW; printf '%s' "$PW" > "$PWFILE"; unset PW
ceph dashboard ac-user-create admin -i "$PWFILE" administrator
rm -f "$PWFILE"
```

| Option | Default | Note |
|---|---|---|
| `mgr/dashboard/server_addr` | `::` (all addresses) | Set the management address |
| `mgr/dashboard/ssl_server_port` | 8443 | Used with TLS |
| `mgr/dashboard/server_port` | 8080 | Used without TLS |
| `mgr/dashboard/ssl` | true | Do not turn off, except behind a TLS proxy on the same host |

The module reads these options at start only:

```bash
ceph config set mgr mgr/dashboard/ssl_server_port 8443
ceph mgr module disable dashboard
ceph mgr module enable dashboard
```

This interrupts the dashboard only. It does not fail over the manager.

## Install a real certificate

```bash
ceph dashboard set-ssl-certificate -i dashboard.crt
ceph dashboard set-ssl-certificate-key -i dashboard.key
ceph mgr module disable dashboard
ceph mgr module enable dashboard
```

Include the intermediate certificates in `dashboard.crt`. Add the names of all manager hosts, because the active one changes. In 20.2 and later, cephadm can also manage certificates (`ceph orch certmgr cert ls`). A single stable address needs a load balancer or, from 20.2, the `mgmt-gateway` service.

## Connect the monitoring stack

cephadm sets these for its own services. Set them by hand for external ones:

```bash
ceph dashboard set-prometheus-api-host 'https://prometheus.example.com:9095'
ceph dashboard set-alertmanager-api-host 'https://alertmanager.example.com:9093'
ceph dashboard set-grafana-api-url 'https://grafana.example.com:3000'
ceph dashboard set-grafana-frontend-api-url 'https://grafana.example.com:3000'
```

The graphs are embedded, so the **browser** loads them from Grafana. `set-grafana-frontend-api-url` must be a URL that the user's computer can reach. The other URLs are used by the manager.

## Reduce what is exposed

```bash
ceph dashboard feature status
ceph dashboard feature disable iscsi nfs
```

A disabled feature disappears from the menu and its API returns 404. Limit access to the port to the management network. See [Firewall and DNS](../networking/firewall-dns.md).

## It does not load

| Symptom | Check | Cause and fix |
|---|---|---|
| Connection refused | `ceph mgr services`, `ceph mgr stat` | Module is disabled, or you connect to a standby whose redirect address is not reachable |
| Module does not start | `ceph health detail`, code `MGR_MODULE_ERROR` | Often a port in use or a bad certificate. After the fix: `ceph mgr module disable dashboard`, then enable |
| Login fails with the right password | `ceph dashboard ac-user-show NAME` | Account is locked. See [Lockout](../security/dashboard-accounts.md#lockout) |
| Empty graphs | Browser developer tools, network tab | The browser cannot reach Grafana or does not trust its certificate |
| "No active Prometheus" or no alerts | `ceph dashboard get-prometheus-api-host` | URL is wrong or not reachable from the manager |
| Slow on a large cluster | `ceph daemon mgr.NAME perf dump` on the manager host | The manager is overloaded. See [Prometheus and Grafana](prometheus-grafana.md#large-clusters) |

For a traceback in the browser, turn debug mode on for a short time. It shows internal data to every user, so turn it off again:

```bash
ceph dashboard debug enable
ceph dashboard debug disable
```

## Sources

- <https://docs.ceph.com/en/umbrella/mgr/dashboard/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/mgmt-gateway/>
