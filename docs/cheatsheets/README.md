---
title: "Command cheatsheets"
doc_type: index
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Command cheatsheets

| Sheet | Tool | Typical question |
|---|---|---|
| [Health and status](health-status.md) | `ceph` | Is the cluster healthy, and if not, why? |
| [ceph](ceph.md) | `ceph` | OSD flags, OSD state, pools, PGs, managers, crashes |
| [config](config.md) | `ceph config` | What is this option set to, and who set it? |
| [auth](auth.md) | `ceph auth` | Which keys exist and what may they do? |
| [crush](crush.md) | `ceph osd crush`, `crushtool` | Where does data go? |
| [cephadm](cephadm.md) | `cephadm` | What runs on **this host**? |
| [ceph orch](ceph-orch.md) | `ceph orch` | What runs in **this cluster**, and change it |
| [ceph-volume](ceph-volume.md) | `ceph-volume` | Which disk belongs to which OSD? |
| [rados](rados.md) | `rados` | Objects, inconsistent PGs, benchmark |
| [rbd](rbd.md) | `rbd` | Images, snapshots, clones, trash, mirroring |
| [cephfs](cephfs.md) | `ceph fs`, `ceph tell mds.…` | File systems, subvolumes, clients |
| [rgw](rgw.md) | `radosgw-admin` | Users, buckets, quotas, multisite |
| [Performance diagnostics](performance.md) | `ceph tell`, `ceph daemon` | Why is it slow? |

## How to read the tables

| Column | Meaning |
|---|---|
| Command | UPPERCASE words are values you supply. In the examples they are shell variables |
| Impact | `SAFE`: reads only. `CAUTION`: changes state, can be reversed, or adds load. `CRITICAL`: can lose data or stop client I/O. Ask a second person |
| Privileges | CephX capabilities. `mon r` means `mon 'allow r'`. `mgr rw` means `mgr 'allow rw'`. `admin` means `client.admin` or equal. `root` means root on the host |
| Versions | `all`: 19.2.8, 20.2.6 and 21.2.2 have it. `20+`, `21`: first of these releases that has it. Older releases were not checked |
| Warnings | What goes wrong |

`Lab output (19.2.3)` is real output, sometimes shortened. The lab has one host and three small OSDs, so the numbers have no meaning.

## Conventions

- Add `--id NAME` or `--name client.NAME` to use another key than `client.admin`.
- Add `--format json-pretty` for complete output, and `--format json` for scripts. The plain text layout can change between releases.
- Add `--connect-timeout 10` in scripts. Without it, `ceph` waits forever if there is no quorum.
- `ceph tell osd.3 COMMAND` goes over the network. `ceph daemon osd.3 COMMAND` uses the admin socket, works only on the daemon's host, and also when the monitors are down.
- With cephadm, run client commands in `cephadm shell`, or install `ceph-common` on the host.

## Before a CRITICAL command

1. `ceph -s` and `ceph health detail` were read in the last minute.
2. The target is written down: OSD ID, pool name, device serial number.
3. The matching check passed, for example `ceph osd safe-to-destroy`.
4. A second person agrees.

`HEALTH_OK` alone is not a permission.
