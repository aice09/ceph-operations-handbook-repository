---
title: "cephadm-ansible playbooks"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# cephadm-ansible playbooks

> **CAUTION** — the preflight playbook installs and enables packages on every host and can add repositories. The clients
> playbook copies a keyring to client hosts. The purge playbook is destructive and is covered only as a pointer here.

## 1. Purpose

Use the `cephadm-ansible` playbooks to prepare hosts before bootstrap or host addition, to distribute the cephadm SSH key
and client keyrings, and to set an insecure registry. They replace hand-run commands on each host with one reviewed run.

## 2. Scope

The playbooks in the `cephadm-ansible` repository that a cluster operator uses: preflight, clients, distribute SSH key,
insecure registries, and purge (pointer only). Playbooks for RHEL subscription checks and RocksDB resharding exist in the
repository but are not covered here. Bootstrapping with Ansible modules is out of scope; use [cephadm bootstrap](cephadm-bootstrap.md).

## 3. Applicable versions

Playbook names and variables were read from the `cephadm-ansible` repository at `devel` (commit `4ae67f3`, "modules:
suppress sensitive params from Ansible output"). The [release support matrix](../../releases/release-support-matrix.md)
lists `cephadm-ansible` v5.0.3 as the version checked for the handbook. Read the playbook header of the release you
install; the variables below are the ones in `devel`.

> **UNVERIFIED** — the variable defaults in `devel` may not match the v5.0.3 release. In particular the role default
> `ceph_defaults_ceph_release` is `quincy` in `devel`. Always set `ceph_defaults_ceph_release` yourself to the series you
> install, and confirm the default in the tag you use.

## 4. Deployment method

Ansible on a controller host, against the hosts in your inventory. The controller needs SSH access to every host. The
playbooks are run from a clone of the repository; the collection is also published as `ceph.cephadm`.

## 5. Prerequisites

- An Ansible controller with the collection requirements from the repository's `requirements.txt`.
- An inventory with groups:
  - `admin`: one host where `/etc/ceph/ceph.client.admin.keyring` exists (usually the bootstrap host).
  - `clients` (default `ceph_defaults_client_group`): client hosts that need keyrings.
  - All cluster hosts in `all`.
- SSH access from the controller, with sudo for the playbook user.
- A dedicated inventory file per cluster. Do not reuse an inventory from another cluster.

Example inventory, with placeholder names:

```ini
[admin]
ceph-mon-01

[clients]
app-host-01
```

## 6. Required privileges

The playbook user needs sudo on every host it touches. The `admin` host must hold `client.admin`, so treat the
controller as privileged and keep it under the same change control as the cluster.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Preflight changes the repository on a production host | Medium | Package upgrade on the next install | Run `--limit` to one host first; read the play before running |
| Keyring distributed to the wrong host | Low | Client gets admin-grade access | Give the clients playbook a keyring with minimal caps, not `client.admin` |
| Inventory points at a different cluster | Low | Keyrings from one cluster go to another | Check `fsid` is the cluster you mean |
| Purge playbook run by mistake | Low | Cluster and data destroyed | Do not run purge from this page; use the purge SOP and its gate |

## 8. Pre-operation health checks

On the admin host:

```bash
cephadm shell -- ceph -s
cephadm shell -- ceph orch host ls
```

`HEALTH_OK` alone does not authorise a host change. Read the playbook's output for each host before you go on.

## 9. Procedure

### Step 1 — Preflight hosts

Preflight configures the Ceph repository and installs the prerequisites (for example Podman, LVM2, chrony and cephadm),
and can configure firewalld. Run it with an explicit series and origin:

```bash
ansible-playbook -i inventory.ini cephadm-preflight.yml \
  --limit ceph-osd-01 \
  --extra-vars "ceph_defaults_ceph_release=umbrella ceph_defaults_ceph_origin=community"
```

`ceph_defaults_ceph_origin` accepts the values the playbook checks for: `community`, `rhcs`, `ibm`, `shaman`, `custom`
and `testing`. Use `community` for upstream packages. Set `ceph_defaults_configure_firewalld=false` if firewalld must not be
touched.

Upgrade of packages is off by default (`ceph_defaults_upgrade_ceph_packages: false`). Leave it off during a bootstrap or host
addition.

Remove `--limit` only after the first host has been checked.

### Step 2 — Set an insecure registry, only if you need one

For an airgapped registry that uses plain HTTP, see [offline registry install](offline-registry-install.md). The playbook
adds a `[[registry]]` entry with `insecure = true` to `/etc/containers/registries.conf`:

```bash
ansible-playbook -i inventory.ini cephadm-set-container-insecure-registries.yml \
  -e insecure_registry=registry.example.internal:5000
```

### Step 3 — Distribute the cephadm SSH public key

Use this when a host needs the cephadm key and you cannot use `ssh-copy-id` from the bootstrap host. The playbook gets
the key from `cephadm get-pub-key` on `admin_node` unless you give a file:

```bash
ansible-playbook -i inventory.ini cephadm-distribute-ssh-key.yml \
  -e admin_node=ceph-mon-01 \
  -e cephadm_ssh_user=root
```

The playbook stops if `admin_node` is not set. With `cephadm_pubkey_path` set, it reads the key from that file on the
controller instead.

### Step 4 — Distribute client keyring and config

Run for a named client group. The playbook needs the cluster `fsid`, the full path of the keyring on the admin host, and
optionally a config file:

```bash
ansible-playbook -i inventory.ini cephadm-clients.yml \
  -e fsid=REPLACE_WITH_CLUSTER_FSID \
  -e client_group=clients \
  -e keyring=/etc/ceph/ceph.client.app01.keyring
```

Optional variables: `conf` (a config file on the admin host; without it the playbook writes a minimal config) and
`keyring_dest` (default `/etc/ceph/ceph.keyring` on the client). The keyring must belong to a client with least-privilege
caps. See [CephX users and caps](../../security/cephx-users-and-caps.md) for how to create one. Never use `client.admin`
for an application host.

### Step 5 — Purge (pointer only)

`cephadm-purge-cluster.yml` purges a cephadm-managed cluster. It is destructive. Do not run it from this page.
Follow [purge cluster](../removal/purge-cluster.md), which has the gate and the evidence required first.

## 10. Expected output

Illustrative recap of an Ansible run. Values are made up. A non-zero `failed` count is a stop condition.

```text
Illustrative output
PLAY RECAP *********************************************************************
ceph-osd-01                : ok=14   changed=3    unreachable=0    failed=0    skipped=2
```

## 11. Validation

```bash
ansible -i inventory.ini all -m command -a "cephadm version"
ansible -i inventory.ini clients -m command -a "ls -l /etc/ceph/"
```

- Every host reports the cephadm version you expect.
- Each client has its keyring with the expected mode and owner. Do not print the keyring to the terminal or to a ticket.
- `cephadm shell -- ceph orch host ls` on the admin host shows any host you added.

## 12. Rollback

- Preflight changes packages and repository files. Roll back by reverting the repository file and reinstalling the
  previous package version on the host, with the same change control as any package change.
- Insecure registry entry: remove the block that the playbook wrote, identified by the marker line
  `# <mark> cephadm-ansible managed : <registry>`.
- Client keyring: delete the file on the client host and revoke the client key on the cluster with `ceph auth rm` only
  after the application has moved to another key.

## 13. Escalation

- A play fails on one host: stop the run, fix the host, and re-run with `--limit` for that host only.
- A keyring or key appears in Ansible output: stop, rotate that key, and read [key rotation](../../security/key-rotation.md).
  The `devel` tree suppresses sensitive module parameters (commit `4ae67f3`), but confirm this on the release you run.
- A repository mismatch you did not expect: escalate before the next package install.

## 14. Post-operation checks

- Keep the inventory and the `--extra-vars` used for the run with the change record.
- Confirm the clients can reach the cluster with their own key, not `client.admin`.

## 15. Official references

- <https://github.com/ceph/cephadm-ansible>
- <https://docs.ceph.com/en/umbrella/cephadm/install/>
- <https://docs.ceph.com/en/umbrella/cephadm/host-management/>
