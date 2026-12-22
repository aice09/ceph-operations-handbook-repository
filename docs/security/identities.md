---
title: "CephX, dashboard and RGW identities"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephX, dashboard and RGW identities

## The three systems

| | CephX entity | Dashboard account | RGW user |
|---|---|---|---|
| Example | `client.vmhost`, `osd.3` | `alice` | `app1`, `tenant$app1` |
| Protects | RADOS: monitors, managers, OSDs, MDS | The dashboard web UI and its REST API | S3 and Swift APIs, RGW Admin Ops API |
| Credential | Shared secret in a keyring file | Password, or SSO assertion | Access key and secret key |
| Permission model | Capabilities for each daemon type (`mon`, `osd`, `mds`, `mgr`) | Roles that map security scopes to create, read, update, delete | Ownership, bucket policy, IAM policy, admin caps |
| Stored in | Monitor auth database | Manager module store (in the monitor key/value store) | RADOS pools of the zone (`*.rgw.meta`) |
| Managed with | `ceph auth …`, `ceph fs authorize` | `ceph dashboard ac-user-…` | `radosgw-admin user …`, `key …` |
| Works without | Nothing: every other system depends on it | RGW | Dashboard |
| Multisite | One set for each cluster | One set for each cluster | Replicated to all zones of the realm |
| Lockout after failed logins | No | Yes, 10 attempts by default | No |

```mermaid
flowchart LR
    op["Operator with a keyring"] -->|"CephX key"| mon["Monitors"]
    vm["Hypervisor, CSI, CephFS client"] -->|"CephX key"| mon
    vm -->|"CephX ticket"| osd["OSDs and MDS"]
    human["Person in a browser"] -->|"Password or SSO"| dash["Dashboard in ceph-mgr"]
    dash -->|"CephX key of the mgr"| mon
    dash -->|"RGW system user"| rgw["RGW daemon"]
    app["S3 application"] -->|"Access key and signature"| rgw
    rgw -->|"CephX key of client.rgw"| osd
```

Two consequences of the diagram:

- The OSDs never see an S3 user or a dashboard user. They see the CephX entity of the RGW daemon or the manager. If that daemon entity loses its capabilities, every S3 user fails at once.
- Whoever holds a CephX key with `rw` on the RGW pools bypasses all bucket policies. Do not give applications such a key.

## Which one do I need?

| Request | System | Page |
|---|---|---|
| "Mount an RBD image or CephFS" | CephX | [CephX users](cephx-users.md) |
| "Kubernetes needs storage" | CephX, two entities for CSI | [Ceph CSI security](../kubernetes/ceph-csi/security.md) |
| "I want to look at the cluster in a browser" | Dashboard, role `read-only` | [Dashboard accounts](dashboard-accounts.md) |
| "Automation calls the management REST API" | Dashboard, custom role | [Dashboard REST API](../api/dashboard-rest-api.md) |
| "My application writes objects" | RGW | [RGW credentials](rgw-credentials.md) |
| "Create S3 users from a portal" | RGW user with admin caps | [RGW Admin Ops API](../api/rgw-admin-ops.md) |
| "Prometheus scrapes metrics" | None: the exporters have no Ceph login. Protect the network, or use `secure_monitoring_stack` | [Prometheus and Grafana](../monitoring/prometheus-grafana.md) |

## Commands to list each kind

```bash
ceph auth ls
ceph dashboard ac-user-show
radosgw-admin user list
```

`ceph auth ls` prints all keys. To list names and capabilities only, use this:

```bash
ceph auth ls --format json | python3 -c '
import json, sys
for e in json.load(sys.stdin)["auth_dump"]:
    print(e["entity"], e["caps"])'
```

Lab output (19.2.3), trimmed

```text
osd.0 {'mgr': 'allow profile osd', 'mon': 'allow profile osd', 'osd': 'allow *'}
client.admin {'mds': 'allow *', 'mgr': 'allow *', 'mon': 'allow *', 'osd': 'allow *'}
client.backup {'mon': 'profile rbd', 'osd': 'profile rbd-read-only pool=vms'}
```

## Sources

- <https://docs.ceph.com/en/umbrella/rados/operations/user-management/>
- <https://docs.ceph.com/en/umbrella/mgr/dashboard/>
- <https://docs.ceph.com/en/umbrella/radosgw/admin/>
