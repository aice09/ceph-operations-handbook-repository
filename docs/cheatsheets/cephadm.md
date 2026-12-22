---
title: "cephadm host command cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# cephadm host command cheatsheet

`cephadm` works on **one host**, as root, and does not need a running cluster. For changes to the cluster use [`ceph orch`](ceph-orch.md). A daemon that you change with `cephadm` alone can be changed back by the orchestrator.

> **UNVERIFIED** — The lab cannot run containers, so the outputs here are marked as illustrative. Commands and options were checked with `cephadm COMMAND --help` (19.2.3) and against the sources of 19.2.8, 20.2.6 and 21.2.2.

## See what runs on this host

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `cephadm ls` | Daemons on this host as JSON, also stopped ones | SAFE | root | all | |
| `cephadm ls --no-detail` | Faster, without the state | SAFE | root | all | |
| `cephadm logs --name NAME -- ARGS` | `journalctl` for a daemon | SAFE | root | all | Arguments for `journalctl` come after `--` |
| `cephadm check-host` | Checks container engine, LVM and time sync | SAFE | root | all | |
| `cephadm gather-facts` | Hardware and kernel facts as JSON | SAFE | root | all | |
| `cephadm list-networks` | Networks of this host | SAFE | root | all | Needs the `ip` command |
| `cephadm version` | Version of the tool | SAFE | root | all | |
| `cephadm list-images` | Default container images | SAFE | root | 20+ | Useful to prepare a disconnected site |

```bash
sudo cephadm ls | python3 -c 'import json,sys; [print(d["name"], d.get("state"), d.get("version")) for d in json.load(sys.stdin)]'
sudo cephadm logs --name osd.3 -- -n 100 --no-pager
sudo cephadm check-host
```

Lab output (19.2.3), `check-host` on a host with no time service

```text
docker (/usr/bin/docker) is present
systemctl is present
lvcreate is present
No time sync service is running; checked for ['chrony.service', 'chronyd.service', 'systemd-timesyncd.service', 'ntpd.service', 'ntp.service', 'ntpsec.service', 'openntpd.service', 'timemaster.service']
ERROR: No time synchronization is active
```

## Get a shell

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `cephadm shell` | New container with the Ceph tools and the admin key | SAFE | root | all | What you do **inside** can be critical |
| `cephadm shell -- ceph -s` | One command | SAFE | root | all | |
| `cephadm shell --name osd.3` | Container with the data directory of a daemon | CAUTION | root | all | Stop the daemon first for offline tools such as `ceph-objectstore-tool` |
| `cephadm shell --mount DIR` | Makes a host directory visible under `/mnt` | SAFE | root | all | |
| `cephadm enter --name NAME` | Shell in the **running** container | CAUTION | root | all | For the admin socket: `ceph daemon` |

```bash
sudo cephadm shell -- ceph -s
sudo cephadm enter --name osd.3 -- ceph daemon osd.3 status
```

## Control one daemon

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `cephadm unit --name NAME restart` | `systemctl` action on the unit | CAUTION | root | all | Run `ceph osd ok-to-stop` first |
| `cephadm run --name NAME --fsid FSID` | Runs the daemon in the foreground, to see why it fails | CAUTION | root | all | Stop the unit first |
| `cephadm signal --name NAME --signal-name SIG` | Sends a signal | CAUTION | root | 20+ | |
| `cephadm host-maintenance enter` | Stops all daemons of this host | CRITICAL | root | all | No check for the cluster. Use `ceph orch host maintenance enter` |
| `cephadm disk-rescan` | Rescans the HBAs for new disks | SAFE | root | all | |

```bash
FSID=$(sudo cephadm ls | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["fsid"])')
sudo cephadm unit --fsid "$FSID" --name mgr.ceph-mon-01.abcdef restart
systemctl list-units "ceph-$FSID@*"
```

`systemctl stop "ceph-$FSID.target"` stops every daemon of the cluster on this host.

## Bootstrap and prepare

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `cephadm prepare-host` | Installs what `check-host` misses | CAUTION | root | all | |
| `cephadm bootstrap --mon-ip IP` | New cluster with one monitor and manager | CRITICAL | root | all | Never on a host of an existing cluster |
| `cephadm pull`, `inspect-image` | Gets an image, shows its version | SAFE | root | all | Needs network and disk space |
| `cephadm registry-login --registry-json FILE` | Login to a private registry | CAUTION | root | all | Protect the file |
| `cephadm adopt --style legacy --name NAME` | Converts a package-based daemon | CRITICAL | root | all | No tool converts it back |

Procedures: [Bootstrap](../sop/installation/cephadm-bootstrap.md), [Adopt a legacy cluster](../sop/installation/adopt-legacy-cluster.md).

## ceph-volume in a container

```bash
sudo cephadm ceph-volume -- inventory
sudo cephadm ceph-volume -- lvm list
```

Reading is SAFE. For the other subcommands see [ceph-volume](ceph-volume.md).

## Whole cluster, from one host (Umbrella)

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `cephadm cluster-status` | Shutdown and startup state | SAFE | root | 21 | |
| `cephadm cluster-shutdown --dry-run` | Shows the plan | SAFE | root | 21 | |
| `cephadm cluster-shutdown --yes-i-really-mean-it` | Stops the entire cluster in order | CRITICAL | root | 21 | Unmount all clients first |
| `cephadm cluster-start` | Starts it again. Option `--parallel` | CAUTION | root | 21 | |

```bash
FSID=REPLACE_WITH_FSID
sudo cephadm cluster-shutdown --fsid "$FSID" --dry-run
```

On older releases, follow the manual procedure in the lifecycle SOPs.

## Remove

> **STOP — CONFIRM**
> `rm-cluster --zap-osds` erases all OSD disks of this cluster on this host. Check the FSID against `ceph fsid`, not against memory. See [Removal SOPs](../sop/removal/README.md).

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `cephadm rm-daemon --name NAME --fsid FSID --force` | Removes one daemon. Keeps a copy of the data of most types | CRITICAL | root | all | With cephadm active, use `ceph orch daemon rm` |
| `cephadm rm-daemon … --force-delete-data` | Also deletes the data | CRITICAL | root | all | |
| `cephadm zap-osds --fsid FSID --force` | Erases the OSD devices of a cluster | CRITICAL | root | all | |
| `cephadm rm-cluster --fsid FSID --force --zap-osds` | Removes everything of the cluster from this host | CRITICAL | root | all | Run `ceph orch pause` first, or cephadm deploys the daemons again |

## Related pages

- <https://docs.ceph.com/en/umbrella/man/8/cephadm/>
- <https://docs.ceph.com/en/umbrella/cephadm/troubleshooting/>
