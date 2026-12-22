---
title: "Bootstrap a cluster with cephadm"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Bootstrap a cluster with cephadm

> **CAUTION** — creates a new cluster and writes to `/etc/ceph`. Never run it on a host that belongs to another Ceph cluster.

## 1. Purpose

Create the first monitor and manager of a new cluster, then add the other hosts.

## 2. Scope

From a prepared first host to a cluster with all hosts and three or more monitors, including offline installation. OSDs and the other services follow in [deploy-services.md](deploy-services.md). To convert an existing cluster, see [adopt-legacy-cluster.md](adopt-legacy-cluster.md).

## 3. Applicable versions

Squid, Tentacle and Umbrella. The options were checked against `cephadm bootstrap --help` of 21.2.2. The `cephadm` tool and the image must be of the same release.

## 4. Deployment method

cephadm with Podman or Docker.

## 5. Prerequisites

- [prerequisites.md](prerequisites.md) complete on **every** host.
- A filled-in specification from [scenarios.md](scenarios.md).
- The static IP address of the first monitor, and the public subnet.
- An answer to "which clients will connect, and with which kernels?" ([CephX key type](#cephx-key-type-on-new-clusters)).

## 6. Required privileges

root (or `sudo`) on the first host. SSH as root, or as a user with passwordless `sudo`, to all others.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Host already belongs to a cluster | Low | Files in `/etc/ceph` lost, clients broken | Step 1. Do not use `--allow-overwrite` |
| Wrong monitor IP or network | Medium | Monitors on the wrong network, awkward to change | Check with `cephadm list-networks` |
| Image changes later | Medium | Mixed versions | Exact version or digest |
| Kernel clients cannot authenticate | Medium | Mounts and maps fail | Decide the key type now |
| Passwords left in shell history | Medium | Credential leak | Use `--registry-json`, change the dashboard password |

## 8. Pre-operation health checks

There is no cluster yet, so check the host:

```bash
ls -l /etc/ceph /var/lib/ceph 2>/dev/null
sudo cephadm ls
sudo cephadm check-host --expect-hostname "$(hostname)"
sudo cephadm list-networks
sudo ss -tlnp | grep -E ':(3300|6789|8443|9283|8765)\b'
```

Go on only if there are no Ceph files, `cephadm ls` prints `[]`, the host check passes, your public subnet is listed, and the ports are free.

## 9. Procedure

### Step 1 — Set the variables

```bash
export MON_IP=10.10.10.11
export CLUSTER_NET=10.10.20.0/24
export CEPH_IMAGE=quay.io/ceph/ceph:v21.2.2
sudo cephadm --image "$CEPH_IMAGE" pull
```

### Step 2 — Write the initial configuration

Options here exist from the first start. Keep it short; everything can be changed later with `ceph config set`.

```bash
cat > initial-ceph.conf <<'CONF'
[global]
public_network = 10.10.10.0/24
osd_pool_default_size = 3
osd_pool_default_min_size = 2
CONF
```

### Step 3 — Bootstrap

Global options such as `--image` go **before** the word `bootstrap`.

Production, two networks:

```bash
sudo cephadm --image "$CEPH_IMAGE" bootstrap \
  --mon-ip "$MON_IP" \
  --cluster-network "$CLUSTER_NET" \
  --config initial-ceph.conf
```

Leave out `--cluster-network` if you have a single network. For a laboratory on one host, add `--single-host-defaults`.

| Option | Use it when |
|---|---|
| `--ssh-user USER` | Root SSH is not allowed. The user needs passwordless `sudo` on all hosts, and SSH to the first host must work too |
| `--ssh-private-key`, `--ssh-public-key` | You bring your own key pair |
| `--ssh-signed-cert` instead of `--ssh-public-key` | Your keys are signed by an SSH CA |
| `--apply-spec FILE` | Add hosts and services in the same run. Copies the SSH key to the hosts in the file, except with signed certificates |
| `--registry-json FILE` | Images come from a registry with login |
| `--skip-monitoring-stack` | You use your own Prometheus and Grafana |
| `--skip-dashboard` | No dashboard |
| `--initial-dashboard-user` | The dashboard user should not be `admin` |
| `--mon-addrv` | Non-standard monitor ports, for example `[v2:10.10.10.11:3300,v1:10.10.10.11:6789]` |
| `--allow-fqdn-hostname` | `hostname` returns a full name and you cannot change it |
| `--skip-firewalld` | You manage the firewall yourself |
| `--log-to-file` | You want classic files in `/var/log/ceph/FSID/` instead of journald |
| `--with-centralized-logging` | Loki and a log shipper should be deployed |
| `--no-cleanup-on-failure` | You want to inspect a failed bootstrap |

What it does: pulls the image; creates the keys, one MON and one MGR; stores the public network; turns on OSD memory autotuning; disables insecure global-ID reclaim; creates an SSH key and enables the orchestrator; enables the dashboard and deploys monitoring; labels the host `_admin`, which keeps `ceph.conf` and the admin keyring in its `/etc/ceph`.

### Step 4 — Get a working CLI

```bash
sudo cephadm shell -- ceph -s
sudo cephadm install ceph-common
sudo ceph -v
sudo ceph -s
```

Change the dashboard password that bootstrap printed. It asks for this at the first login.

### Step 5 — Allow kernel clients if needed

Only if clients cannot use `aes256k` keys: [CephX key type](#cephx-key-type-on-new-clusters).

### Step 6 — Add the hosts

Skip this if you used `--apply-spec`. Install the cluster's public key, then add each host with its address:

```bash
ceph cephadm get-pub-key > ceph.pub
for h in 10.10.10.12 10.10.10.13 10.10.10.14 10.10.10.15; do
  ssh-copy-id -f -i ceph.pub "root@$h"
done
ceph orch host add ceph-node-02 10.10.10.12 --labels _admin,mon,mgr
ceph orch host add ceph-node-03 10.10.10.13 --labels mon
ceph orch host add ceph-node-04 10.10.10.14 --labels mon
ceph orch host add ceph-node-05 10.10.10.15 --labels mon
ceph orch host ls
```

The name must equal the output of `hostname` on that host. With `--ssh-user`, replace `root`.

### Step 7 — Place the monitors and managers

cephadm deploys up to five monitors by default as hosts join. Make the placement explicit:

```bash
ceph orch host label add ceph-node-01 mon
ceph orch host label add ceph-node-01 mgr
ceph orch apply mon --placement="label:mon" --dry-run
ceph orch apply mon --placement="label:mon"
ceph orch apply mgr --placement="label:mgr"
ceph mon stat
```

Label the hosts first: a placement that matches fewer hosts removes the monitors elsewhere.

### CephX key type on new clusters

The fix for CVE-2025-30156 (19.2.6, 20.2.4, 21.2.0) added the key type `aes256k`. A cluster **created** with a fixed version allows only this type. Clusters that were upgraded keep the old type until migrated.

| Client | Works with `aes256k` |
|---|---|
| librbd, libcephfs, RGW, `rbd-nbd` and others from a fixed release | Yes |
| Older Ceph client packages | No: update them |
| Kernel 7.0 and later; CentOS Stream 9 and 10 kernels with the backport | Yes |
| Other kernels below 7.0 | No |

Show what the cluster allows:

```bash
ceph --format=json mon dump | jq -r '.auth_allowed_ciphers | map(.name) | join(",")'
```

Best: update the clients. If you cannot, permit the old type and use it only for the keys that need it:

```bash
ceph mon set auth_allowed_ciphers aes,aes256k
ceph auth get-or-create client.legacy-kernel mon 'profile rbd' osd 'profile rbd pool=rbd' --key-type=aes
```

This brings back the weakness for those keys and raises `AUTH_INSECURE_*` health warnings. Do not mute them for good; plan the [key migration](../upgrades/cephx-key-migration.md).

### Air-gapped or private registry

1. On a connected host, list the images of your `cephadm` version, copy them to your registry, and compare the digests:

   ```bash
   sudo cephadm list-images
   ```

2. Trust the registry's CA on every host. Do not use an insecure registry in production.
3. Put the login into a file with mode 0600, and delete it after bootstrap:

   ```json
   {
     "url": "registry.example.com",
     "username": "ceph-pull",
     "password": "REPLACE_WITH_REGISTRY_PASSWORD"
   }
   ```

4. Point the monitoring images to your registry in the bootstrap configuration. The names and versions below are the defaults of 21.2.2:

   ```bash
   cat >> initial-ceph.conf <<'CONF'
   [mgr]
   mgr/cephadm/container_image_prometheus = registry.example.com/prometheus/prometheus:v3.6.0
   mgr/cephadm/container_image_node_exporter = registry.example.com/prometheus/node-exporter:v1.9.1
   mgr/cephadm/container_image_alertmanager = registry.example.com/prometheus/alertmanager:v0.28.1
   mgr/cephadm/container_image_grafana = registry.example.com/ceph/grafana:12.3.1
   mgr/cephadm/container_image_haproxy = registry.example.com/ceph/haproxy:2.3
   mgr/cephadm/container_image_keepalived = registry.example.com/ceph/keepalived:2.2.4
   CONF
   ```

5. Bootstrap from the registry:

   ```bash
   sudo cephadm --image registry.example.com/ceph/ceph:v21.2.2 bootstrap \
     --mon-ip "$MON_IP" --registry-json registry.json --config initial-ceph.conf
   rm -f registry.json
   ```

6. Later upgrades use `ceph orch upgrade start --image registry.example.com/ceph/ceph:v21.2.3` with images you copied before.

The packages (`cephadm`, `ceph-common`, Podman, LVM2, chrony) need a local mirror as well.

## 10. Expected output

`Illustrative output` of the end of a bootstrap (the password is random):

```text
Ceph Dashboard is now available at:

	     URL: https://ceph-node-01:8443/
	    User: admin
	Password: (generated)

Bootstrap complete.
```

`ceph -s` then shows `HEALTH_WARN` with `OSD count 0 < osd_pool_default_size 3`. That is right at this stage.

## 11. Validation

```bash
ceph -s
ceph versions
ceph orch status
ceph orch host ls
ceph orch ps
ceph quorum_status -f json-pretty | grep -A8 quorum_names
ceph config get mon public_network
ceph config get mgr container_image
```

- `ceph orch status` shows `Backend: cephadm` and `Available: Yes`.
- All hosts are listed with an empty status, and all monitors are in quorum.
- One version only; the image is the one you chose.

## 12. Rollback

- **Bootstrap failed:** it cleans up by itself, unless you used `--no-cleanup-on-failure`. Fix the cause and repeat.
- **Bootstrap worked but the cluster is wrong, and it holds no data:** remove it with the [decommission SOP](../removal/decommission-cluster.md). That destroys the cluster, so check the FSID twice.
- **A host was added by mistake:** drain and remove it ([remove-host](../removal/remove-host.md)).

There is no undo once the cluster holds data.

## 13. Escalation

| Symptom | Look at |
|---|---|
| `Cannot infer CIDR network` | `--mon-ip` must be configured on this host. Otherwise set `public_network` in `--config` |
| Release mismatch between cephadm and the image | Install the right `cephadm` |
| `/etc/ceph/ceph.conf already exists` | The host may belong to a cluster. Stop and find out |
| MGR does not start | `sudo cephadm logs --name mgr.NAME`, `/var/log/ceph/cephadm.log` |
| MON crashes at once in a VM | CPU without x86-64-v3 |
| Host cannot be added | `ceph cephadm check-host ceph-node-02`; SSH key, `sudo`, host name, time service |

Collect `/var/log/ceph/cephadm.log`, `sudo cephadm ls` and `journalctl` before you ask for help.

## 14. Post-operation checks

- [ ] Dashboard password changed; `registry.json` deleted.
- [ ] `/etc/ceph/ceph.client.admin.keyring` only on `_admin` hosts, mode 0600, with an offline copy.
- [ ] FSID, image digest and specification file stored in your documentation.
- [ ] Next: [deploy-services.md](deploy-services.md), then [post-install-validation.md](post-install-validation.md).

## 15. Official references

- [Deploying a new Ceph cluster](https://docs.ceph.com/en/umbrella/cephadm/install/)
- [Host management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [CephX configuration](https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/)
- [Monitoring images and offline use](https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/)
