---
title: "Bootstrap a new cephadm cluster"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Bootstrap a new cephadm cluster

> **CAUTION** — creates the first monitor and manager and writes the admin keyring to `/etc/ceph`. Run it once, on the
> first host, after [planning](planning-and-hardware.md). It does not disturb clients because there are none yet.

## 1. Purpose

Create a new Ceph cluster on one host with `cephadm bootstrap`. Bootstrap starts the first monitor and manager, creates
the SSH key that cephadm uses for the other hosts, and writes the files a Ceph client needs on this host.

## 2. Scope

A new cluster on a host that has no Ceph cluster. To convert an existing cluster use [adopt a legacy cluster](adopt-legacy-cluster.md).
To add more hosts and services after bootstrap use [add hosts and services](add-hosts-and-services.md). A registry
without internet access is covered in [offline registry install](offline-registry-install.md).

## 3. Applicable versions

Any release that cephadm can deploy. Flags below were checked against the cephadm source in Umbrella 21.2.2
(`src/cephadm/cephadm.py`). Flags marked **Umbrella** exist in that source; check `cephadm bootstrap -h` on your
cephadm build, because the flag set changes between releases.

## 4. Deployment method

cephadm. Bootstrap needs a `cephadm` executable on the host. Install it with the distribution package or the curl method
from the [upstream install page](https://docs.ceph.com/en/umbrella/cephadm/install/). The two methods are mutually
exclusive on one host.

Upstream also states that `ssh` must be installed and running, and that the chosen `--mon-ip` must be reachable by
every host that will join the cluster.

## 5. Prerequisites

- The host meets the [requirements](planning-and-hardware.md): Python 3, systemd, Podman or Docker, time sync, LVM2, and
  for Umbrella an x86-64-v3 CPU.
- `cephadm` is on the host and runs: `cephadm version` prints a version.
- The IP address that the other hosts will use to reach this host's monitor. This is the `--mon-ip` value.
- The public network, and the cluster network if you use one, decided and written down.
- The image you will pin, as a full version tag. This page uses `quay.io/ceph/ceph:v21.2.2` as an example. Never
  use `latest`.
- If the image comes from a registry that needs a login: a JSON file for `--registry-json` (see step 3).

## 6. Required privileges

Root on the bootstrap host. Bootstrap writes to `/etc/ceph`, starts containers and adds the SSH key to root's
`authorized_keys` (or to the `--ssh-user` account).

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Wrong `--mon-ip`, so other hosts cannot join | Medium | Hosts need re-bootstrap or monitor IP change | Use the address that other hosts can reach; check ping from another host first |
| Wrong public network written to config | Medium | Clients and daemons bind to the wrong network | Pass the right `--mon-ip`; check `ceph config get mon public_network` after bootstrap |
| Dashboard password printed to the terminal | Certain when generated | Credential in shell history or log | Let cephadm generate it, copy it once, change it at first login |
| Registry password stored in shell history | Medium | Credential exposure | Use `--registry-json` with a file mode 600, delete the file after bootstrap |
| Mixed release: cephadm and image differ | Low | Bootstrap refuses, or mismatched daemons | Use the same release for both; bootstrap checks unless `--allow-mismatched-release` is given |

## 8. Pre-operation health checks

Run on the host before bootstrap. There is no cluster yet, so `ceph -s` is not available.

```bash
cephadm version
cephadm check-host --expect-hostname "$(hostname -s)"
ip -brief address show
```

`check-host` checks the host configuration. A failure here stops the procedure before anything is written.

## 9. Procedure

### Step 1 — Set the variables

```bash
MON_IP=10.10.10.11
CLUSTER_NET=10.10.20.0/24
IMAGE=quay.io/ceph/ceph:v21.2.2
```

Replace the values with your site's addresses. The cluster network is optional.

### Step 2 — Run bootstrap

```bash
cephadm --image "$IMAGE" bootstrap --mon-ip "$MON_IP" --cluster-network "$CLUSTER_NET"
```

`--image` is a global option and comes before `bootstrap`. Bootstrap pulls the image unless `--skip-pull` is given.

What bootstrap does, in the order the source performs it:

- Starts a monitor and a manager on this host, with a new cluster FSID.
- Sets `public_network` from the subnet of `--mon-ip`, unless `--skip-mon-network` is given.
- Sets `cluster_network` from `--cluster-network` when it is given.
- Generates the cephadm SSH key and writes the public key to `/etc/ceph/ceph.pub`.
- Writes `/etc/ceph/ceph.conf` and `/etc/ceph/ceph.client.admin.keyring`.
- Adds the `_admin` label to this host.
- Opens the dashboard port in firewalld, unless `--skip-firewalld` is given.
- Prints the dashboard URL, user and password.

### Step 3 — Choose the bootstrap options you need

Only add what you need. The table lists options checked in the Umbrella source.

| Option | What it does |
|---|---|
| `--mon-ip IP` | Address of the first monitor. Mutually exclusive with `--mon-addrv`. |
| `--mon-addrv VECTOR` | Explicit monitor address vector such as `[v2:IP:3300,v1:IP:6789]`. Mutually exclusive with `--mon-ip`. |
| `--cluster-network CIDR` | Subnet for replication, recovery and heartbeats. |
| `--ssh-user USER` | Non-root SSH user for cephadm. That user needs passwordless sudo. |
| `--registry-json FILE` | Login for a registry that needs one. Cephadm stores the login in its config database. |
| `--registry-url`, `--registry-username`, `--registry-password` | Same login given on the command line. Avoid: the password ends up in shell history. |
| `--initial-dashboard-user USER` | Dashboard user (default `admin`). |
| `--initial-dashboard-password PASS` | Dashboard password. If omitted cephadm generates one. |
| `--dashboard-password-noupdate` | Do not force a password change at first dashboard login. |
| `--ssl-dashboard-port PORT` | Dashboard HTTPS port (default 8443). |
| `--skip-dashboard` | Do not enable the dashboard. |
| `--skip-monitoring-stack` | Do not deploy Prometheus, Grafana, Alertmanager and node-exporter. |
| `--with-centralized-logging` | Deploy Alloy and Loki for centralised logs. |
| `--skip-admin-label` | Do not add the `_admin` label to this host. |
| `--skip-ssh` | Do not set up the SSH key on this host. |
| `--skip-firewalld` | Do not change firewalld on this host. |
| `--skip-pull` | Do not pull the image before bootstrap; the image must already be present. |
| `--skip-ping-check` | Do not check that the monitor IP answers ping. |
| `--skip-mon-network` | Do not write `public_network` from `--mon-ip`. |
| `--allow-fqdn-hostname` | Accept a hostname that contains a dot. Default: refused. |
| `--allow-mismatched-release` | Bootstrap a release different from this cephadm. |
| `--allow-overwrite` | Overwrite existing `--output-*` files. |
| `--output-dir DIR` | Where `ceph.conf`, keyring and public key are written (default `/etc/ceph`). |
| `--config FILE` | Initial configuration from an ini-style file, merged at bootstrap. |
| `--no-minimize-config` | Do not assimilate and minimise the config file. |
| `--single-host-defaults` | Defaults for a one-host lab cluster. Not for production. |
| `--log-to-file` | Also write daemon logs under `/var/log/ceph/$fsid`. |
| `--apply-spec FILE` | Apply a cluster spec after bootstrap: copy SSH key, add hosts, apply services. |
| `--orphan-initial-daemons` | Make the initial mon and mgr unmanaged. |
| `--no-cleanup-on-failure` | Keep the partial cluster files after a failed bootstrap (default: they are removed). |
| `--ssh-private-key FILE`, `--ssh-public-key FILE` | Use your own SSH key pair. |
| `--ssh-signed-cert FILE` | Use a CA-signed certificate with the private key. Do not combine it with `--ssh-public-key`. |
| `--dashboard-key FILE`, `--dashboard-crt FILE` | Dashboard TLS key and certificate. |
| `--custom-prometheus-alerts FILE` | Extra Prometheus alert rules. |

Global options for any cephadm command: `--image`, `--docker` (use Docker instead of Podman), `--log-dir`,
`--timeout` and `--retry`. Check `cephadm --help` for their defaults.

For a registry that needs a login, write the file with mode 600. The JSON shape is set by upstream:

```json
{"url": "REPLACE_WITH_REGISTRY_URL", "username": "REPLACE_WITH_USERNAME", "password": "REPLACE_WITH_PASSWORD"}
```

Then bootstrap with `--registry-json /root/registry.json`, and delete the file once bootstrap has finished.

### Step 4 — Read the dashboard credentials once

The dashboard URL, user and password are printed at the end. Copy the password into your password manager now. Do not
paste it into a ticket or a chat.

### Step 5 — Enable the Ceph CLI on the host

The `cephadm shell` command starts a container with the Ceph tools. Use it instead of installing packages:

```bash
cephadm shell -- ceph -s
```

If you want the `ceph` command on the host itself, install `ceph-common` from the matching release:

```bash
cephadm add-repo --release umbrella
cephadm install ceph-common
```

Use the series you bootstrapped. The `--release` help text in this cephadm says it takes "the latest version of a named
release" and names `umbrella` as the latest stable release. The other series names are not in the checked source.

> **UNVERIFIED** — the release names `tentacle` and `squid` for `--release`. Confirm with `cephadm add-repo --release <name>`
> on a test host before using them in a runbook.

## 10. Expected output

Illustrative output of `ceph -s` from `cephadm shell` one minute after bootstrap. Values are made up. A single
monitor with no OSDs is expected at this stage, so `HEALTH_WARN` is normal until storage is added.

```text
Illustrative output
  cluster:
    id:     0a1b2c3d-0000-0000-0000-000000000000
    health: HEALTH_WARN
            OSD count 0 < osd_pool_default_size 3

  services:
    mon: 1 daemons, quorum ceph-mon-01 (age 1m)
    mgr: ceph-mon-01.abcdef(active, since 40s)
```

The health warning about the OSD count is expected until [adding OSDs](../osd/add-osd.md).

## 11. Validation

```bash
cephadm shell -- ceph orch host ls
cephadm shell -- ceph config get mon public_network
cephadm shell -- ceph config get global cluster_network
ls -l /etc/ceph/ceph.conf /etc/ceph/ceph.client.admin.keyring /etc/ceph/ceph.pub
```

- `orch host ls` lists this host with the `_admin` label.
- `public_network` is the subnet of `--mon-ip`.
- `cluster_network` is the value you passed, or empty if you did not pass one.
- The three files exist. Check the keyring's owner and mode with `ls -l` and keep it readable by root only.

## 12. Rollback

A failed bootstrap cleans up after itself unless `--no-cleanup-on-failure` was given. To remove a cluster that bootstrap
finished, use [purge cluster](../removal/purge-cluster.md). That page is CRITICAL and destroys the cluster and its data
on the host. Do not run it to "retry" bootstrap on a cluster that has data.

## 13. Escalation

- Bootstrap stops at `check-host`, the ping check, or image pull: fix the host or the network first. Do not skip the checks
  with `--skip-ping-check` unless you know why the ping fails.
- The first monitor is up but other hosts cannot reach `--mon-ip`: stop and read [network troubleshooting](../../networking/network-troubleshooting.md).
  Changing the monitor address later is a CRITICAL procedure ([change the public network](../../networking/change-public-network.md)).
- Anything you cannot explain in the output: escalate before running a second bootstrap on the same host.

## 14. Post-operation checks

- Add the second and third hosts and their monitors ([add hosts and services](add-hosts-and-services.md)).
- Give the `_admin` label to one or two more hosts so `cephadm shell` works there too.
- Remove any registry JSON file you used.
- Record the FSID, the dashboard URL and the release in your change record.

> **UNVERIFIED** — the Ceph documentation shows the dashboard password is printed once. Confirm on your build that the
> password is not written to a log file on the host (for example under `journalctl` for the cephadm container).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/install/>
- <https://docs.ceph.com/en/umbrella/cephadm/host-management/>
- <https://docs.ceph.com/en/umbrella/mgr/dashboard/>
- <https://docs.ceph.com/en/umbrella/cephadm/troubleshooting/>
