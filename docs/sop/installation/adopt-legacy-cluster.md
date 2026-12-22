---
title: "Adopt an existing cluster into cephadm"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "package-based"
verified: "2026-12-22"
---

# Adopt an existing cluster into cephadm

> **CAUTION** — every daemon restarts as a container. Adoption moves the daemon's data directory and has no undo command.

## 1. Purpose

Convert a cluster deployed with packages or `ceph-ansible` to cephadm, in place and without copying data.

## 2. Scope

MON, MGR and OSD are converted. MDS and RGW are replaced by new daemons. The Ceph version does not change: upgrade before or after, never at the same time.

## 3. Applicable versions

Squid, Tentacle and Umbrella. Older clusters must first be upgraded to a supported release ([upgrade paths](../../releases/upgrade-paths.md)). The procedure follows the upstream page and the `cephadm adopt` source of 21.2.2.

> **UNVERIFIED** — the build environment could not run containers, so the adoption itself was not rehearsed. Rehearse it on a test cluster with your version and OS.

## 4. Deployment method

From package-based (or `ceph-ansible` with packages or containers) to cephadm.

## 5. Prerequisites

- All OSDs use **BlueStore**. cephadm rejects FileStore; convert such OSDs first by [recreating them](../osd/recreate-osd.md).
- [prerequisites.md](prerequisites.md) met on every host, including the container engine and, for Umbrella, the CPU level.
- `cephadm` installed on every host, of the same release as the cluster.
- An image of **exactly** the running version, reachable from every host.
- A backup of `/etc/ceph`, the keyrings and the monitor store of each monitor host.
- `ceph-ansible` runs and other automation stopped, so nothing restarts the old units.

## 6. Required privileges

root on all hosts and `client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A monitor does not come back | Low | Quorum at risk | One at a time; check the quorum each time |
| Image differs from the running version | Medium | Unplanned upgrade | Take the version from `ceph versions` |
| OSDs on several hosts down together | Medium | Inactive PGs | One host at a time, `ok-to-stop` |
| Data directory partly moved after an error | Low | Daemon does not start | Backup; `--name` one daemon; stop at the first error |
| RGW or MDS interruption | Medium | Client stalls | Start the new daemons first, then stop the old |

## 8. Pre-operation health checks

```bash
ceph -s
ceph versions
ceph health detail
ceph osd metadata | jq -r '.[].osd_objectstore' | sort | uniq -c
ceph quorum_status -f json | jq -r '.quorum_names[]'
sudo cephadm ls | jq -r '.[] | [.style, .name] | @tsv'
```

Go on only if all PGs are `active+clean`, all daemons have one version, only `bluestore` is listed, and the daemons show the style `legacy`.

## 9. Procedure

### Step 1 — Set the image (every host)

```bash
export CEPH_IMAGE=quay.io/ceph/ceph:v19.2.8
sudo cephadm --image "$CEPH_IMAGE" pull
sudo cephadm prepare-host
```

Replace the tag by your running version. If it is an old one without a public image, upgrade first.

### Step 2 — Move the configuration into the cluster

On each host whose `ceph.conf` differs, otherwise on one:

```bash
sudo cp -a /etc/ceph /root/ceph-etc-backup
ceph config assimilate-conf -i /etc/ceph/ceph.conf
ceph config dump
```

If hosts disagree, the last one wins. Check the dump.

### Step 3 — Monitors, one host at a time

```bash
ceph mon ok-to-stop "$(hostname)"
sudo cephadm --image "$CEPH_IMAGE" adopt --style legacy --name "mon.$(hostname)"
ceph quorum_status -f json | jq -r '.quorum_names[]'
```

Do not touch the next monitor before this one is back in quorum.

### Step 4 — Managers, standby first

```bash
ceph mgr stat
sudo cephadm --image "$CEPH_IMAGE" adopt --style legacy --name "mgr.$(hostname)"
ceph -s
```

### Step 5 — Turn on the orchestrator (once)

```bash
ceph config set global container_image "$CEPH_IMAGE"
ceph mgr module enable cephadm
ceph orch set backend cephadm
ceph cephadm generate-key
ceph cephadm get-pub-key > ~/ceph.pub
ceph orch status
```

If the module is missing in the package-based MGR, install `ceph-mgr-cephadm`. After Step 4 the containers already include it.

### Step 6 — Add all hosts

```bash
for h in 10.10.10.11 10.10.10.12 10.10.10.13 10.10.10.21; do
  ssh-copy-id -f -i ~/ceph.pub "root@$h"
done
ceph orch host add ceph-mon-01 10.10.10.11
ceph orch host add ceph-mon-02 10.10.10.12
ceph orch host add ceph-mon-03 10.10.10.13
ceph orch host add ceph-osd-01 10.10.10.21
ceph orch apply mon --unmanaged
ceph orch apply mgr --unmanaged
ceph orch ps
```

`--unmanaged` keeps cephadm from adding or removing monitors and managers during the conversion.

### Step 7 — OSDs, one host at a time

```bash
ceph osd set noout
for id in $(sudo ls /var/lib/ceph/osd | sed 's/^ceph-//'); do
  until ceph osd ok-to-stop "$id"; do sleep 30; done
  sudo cephadm --image "$CEPH_IMAGE" adopt --style legacy --name "osd.$id" || break
  sleep 30
done
ceph osd tree
ceph pg stat
```

Wait for `active+clean` before the next host. After the last host:

```bash
ceph osd unset noout
```

### Step 8 — MDS

```bash
ceph fs ls
ceph orch apply mds cephfs --placement="2 ceph-mon-01 ceph-mon-02"
ceph orch ps --daemon-type mds
ceph fs status cephfs
```

When the new daemons are listed as standby, stop the old ones, standby first. The active rank moves to a new daemon, with a short pause for clients:

```bash
sudo systemctl disable --now ceph-mds.target
ceph fs status cephfs
```

### Step 9 — RGW

Use a different port, or other hosts, while both run. For multisite add `--realm` and `--zone`.

```bash
ceph orch apply rgw default --placement="2 ceph-mon-01 ceph-mon-02" --port=8080
ceph orch ps --daemon-type rgw
```

Copy options set for the old RGW client names (`ceph config dump | grep client.rgw`) to the new service. Move the load balancer, watch errors, and then stop the old daemons:

```bash
sudo systemctl disable --now ceph-radosgw.target
```

### Step 10 — Take over the services

```bash
ceph orch host label add ceph-mon-01 mon
ceph orch host label add ceph-mon-02 mon
ceph orch host label add ceph-mon-03 mon
ceph orch apply mon --placement="label:mon" --dry-run
ceph orch apply mon --placement="label:mon"
ceph orch apply mgr --placement="2 ceph-mon-01 ceph-mon-02"
ceph orch host label add ceph-mon-01 _admin
```

Adopted OSDs belong to no specification. Write one for future drives ([deploy-services](deploy-services.md)).

### With ceph-ansible

`infrastructure-playbooks/cephadm-adopt.yml` does the same in one run: it checks the pools, installs cephadm, adopts MON, MGR and OSD, and redeploys the rest. It asks for confirmation. Use the branch that matches your Ceph release, and rehearse it. It is built for clusters whose inventory it knows.

## 10. Expected output

`cephadm ls` changes each daemon from `"style": "legacy"` to `"style": "cephadm:v1"`. What `adopt` does to a daemon:

1. Stops and disables the old systemd unit.
2. **Moves** its data to `/var/lib/ceph/FSID/TYPE.ID` and changes the owner to the container's user.
3. For OSDs, disables the old `ceph-volume` activation unit.
4. Moves its logs to `/var/log/ceph/FSID/`.
5. Creates and starts the unit `ceph-FSID@TYPE.ID`.

## 11. Validation

```bash
ceph -s
ceph versions
ceph health detail
ceph orch ps
ceph orch host ls
sudo cephadm ls | jq -r '.[] | [.style, .name] | @tsv'
systemctl list-units 'ceph-osd@*' 'ceph-mon@*' 'ceph-mgr@*' --no-pager
```

- No legacy daemon left, and no old unit active.
- No `CEPHADM_STRAY_DAEMON` or `CEPHADM_STRAY_HOST` warning.
- `ceph versions` shows the same version as before.

Reboot one host and check that all of its daemons start.

## 12. Rollback

There is **no supported way back** for an adopted daemon. In practice:

- Not adopted yet: nothing changed, stop there. A mixed cluster works for a while.
- Monitor failed: remove it and create a new one from the quorum ([monitor maintenance](../lifecycle/mon-mgr-maintenance.md)). Do not force anything if the quorum is at risk.
- OSD does not start: read its log and correct the cause (image, permissions, SELinux). The BlueStore device itself is not converted, so the data is still there. Do not recreate it unless all PGs are `active+clean` without it.

## 13. Escalation

| Symptom | Check |
|---|---|
| `adopt` cannot find the daemon | `sudo cephadm ls`; host name against daemon ID; `--cluster` if the name is not `ceph` |
| Container starts and stops | `sudo cephadm logs --name osd.0`; image version; SELinux |
| `CEPHADM_STRAY_HOST` | Host not added, or its name differs from `hostname` |
| Old unit starts again | Automation still active, or the unit was not disabled |

Stop and ask for help if a monitor does not rejoin, or if PGs are inactive.

## 14. Post-operation checks

- [ ] Old directories `/var/lib/ceph/mds/ceph-*` and `/var/lib/ceph/radosgw/ceph-*` removed after a week of stable running.
- [ ] `ceph-osd`, `ceph-mon` and `ceph-mgr` packages removed from the hosts; `ceph-common` stays.
- [ ] Old monitoring replaced or pointed to the new endpoints.
- [ ] `ceph-ansible` inventory archived and marked as retired.
- [ ] Future upgrades through [cephadm-upgrade](../upgrades/cephadm-upgrade.md).

## 15. Official references

- [Converting an existing cluster to cephadm](https://docs.ceph.com/en/umbrella/cephadm/adoption/)
- [cephadm source, v21.2.2](https://github.com/ceph/ceph/blob/v21.2.2/src/cephadm/cephadm.py)
- [ceph-ansible adoption playbook](https://github.com/ceph/ceph-ansible/blob/main/infrastructure-playbooks/cephadm-adopt.yml)
