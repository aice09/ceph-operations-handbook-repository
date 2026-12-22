---
title: "Monitor quorum loss"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Monitor quorum loss

## Impact and data-loss risk

Without a majority of monitors no map can change. Clients that are already connected keep doing I/O for a while; new
clients, and anything that needs a new map or ticket, hang. Data on OSDs is safe. The risk comes from the repair:
discarding the best monitor store.

| Situation | Possible loss |
|---|---|
| A majority can be started again | None |
| One store survives | None, if you use the newest store |
| Umbrella backup of a store | Changes since the backup |
| Rebuild from OSDs | Config database, client keys, FS map, `config-key` data (**dm-crypt keys**, cephadm state) |

## Decision tree

```mermaid
flowchart TD
  A[ceph -s hangs] --> B{How many monitor hosts are reachable?}
  B -- majority --> C[Start daemons, fix disk space, clock and network]
  B -- fewer --> D{Can hosts or disks be brought back?}
  D -- yes --> C
  D -- no --> E{One intact store left?}
  E -- yes --> F[STOP: shrink the monmap]
  E -- no --> G{Umbrella mon backup?}
  G -- yes --> H[STOP: restore the backup]
  G -- no --> I[STOP: rebuild from OSDs]
```

## Diagnosis

The admin socket works without quorum. On each monitor host:

```bash
MON=ceph-mon-01
cephadm ls | grep -A12 '"name": "mon'
cephadm shell --name mon.$MON -- ceph daemon mon.$MON mon_status
df -h /var/lib/ceph
chronyc tracking
cephadm logs --name mon.$MON -- -n 100 --no-pager
```

`Lab output (19.2.3)` — a cluster that lost its majority:

```text
$ ceph -s --connect-timeout 8
timed out
$ ceph daemon mon.lab1 mon_status
    "state": "probing",
    "quorum": [],
    "outside_quorum": [ "lab1" ],
```

| `state` | Meaning |
|---|---|
| `leader`, `peon` | In quorum |
| `probing` | Looking for peers: network, firewall or wrong monmap |
| `electing` for minutes | Clock skew, flapping links |
| `synchronizing` | Catching up: wait, do not restart it |
| Socket missing | Daemon dead: disk full, store corruption, or bad key |

Compare `monmap` in the outputs of different hosts: names, addresses and `epoch` must match.

## Remediation

### Start the monitors you have

```bash
MON=ceph-mon-01
cephadm unit --name mon.$MON restart
```

- **Disk full:** a monitor shuts itself down when its file system drops below `mon_data_avail_crit` (5 % free). Free
  space, mostly logs, then start it.
- **Clock skew:** more than 0.05 s raises a warning, and larger skew breaks leases. Fix chrony on all monitors.
- **`Corruption:` in the log of one monitor while the others have quorum:** do not repair it. Remove it and deploy it
  again, and it will sync: [monitor maintenance](../sop/lifecycle/mon-mgr-maintenance.md).

> Never add a monitor to a cluster that is down to one or two of them unless the new one is reachable. In the lab,
> `ceph mon add` with a dead address broke quorum at once: one of two is not a majority.

### One monitor survives

You will tell the surviving store that the others no longer exist.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The other monitors cannot be started, now or in the next hours. If they come back later with the old map, they
>       could form a second quorum.
> - [ ] All monitor daemons are stopped and disabled, including the lost hosts, or those hosts are powered off.
> - [ ] You chose the store with the newest `last_committed`, and you have a copy of the complete `mon` directory.

```bash
MON=ceph-mon-01
FSID=$(ls /var/lib/ceph | grep -E '^[0-9a-f-]{36}$')
cephadm unit --name mon.$MON stop
cp -a /var/lib/ceph/$FSID/mon.$MON /root/mon.$MON.backup
cephadm shell --name mon.$MON
```

Inside that shell:

```bash
MON=ceph-mon-01
ceph-mon -i $MON --extract-monmap /tmp/monmap
monmaptool --print /tmp/monmap
cp /tmp/monmap /tmp/monmap.orig
monmaptool /tmp/monmap --rm ceph-mon-02
monmaptool /tmp/monmap --rm ceph-mon-03
ceph-mon -i $MON --inject-monmap /tmp/monmap
exit
```

Then start only this monitor:

```bash
MON=ceph-mon-01
cephadm unit --name mon.$MON start
ceph mon stat
```

`Lab output (19.2.3)`

```text
monmaptool: removing ghost
monmaptool: writing epoch 2 to /tmp/monmap (1 monitors)
$ ceph mon stat
e3: 1 mons at {lab1=[v2:127.0.0.1:3340/0,v1:127.0.0.1:6749/0]} removed_ranks: {1} ... leader 0 lab1, quorum 0 lab1
```

Check that the files still belong to user `ceph` (UID 167 in the containers) if the daemon does not start. Wipe the
data directories of the removed monitors before their hosts return, then deploy new ones until you have three or five.

### No monitor survives: restore an Umbrella backup

Umbrella (21.2) can back up monitor stores by itself; see
[disaster recovery planning](disaster-recovery-planning.md#monitor-backup-umbrella-and-later). Squid and Tentacle have no
such feature. Stop all monitors, then restore **each monitor from its own backup**:

> **STOP — CONFIRM**
>
> - [ ] No original store can be used, and the current `mon` directory was copied away.
> - [ ] Pools, keys and CRUSH changes made after the backup are written down: they are lost from the map.

```bash
MON=ceph-mon-01
BACKUPS=/var/backups/ceph/mon/ceph-$MON
ceph-mon -i $MON --list-backups $BACKUPS
ceph-mon -i $MON --restore-backup $BACKUPS --yes-i-really-mean-it
```

Without `--backup-version` it restores the latest one. Restore a majority and start them. If you can restore only one, shrink
its monmap as above. Files restored as root must be changed back to `ceph:ceph`.

> **UNVERIFIED** — taken from the 21.2.2 documentation and source; the lab runs 19.2.3, which lacks the feature. Rehearse it on
> a test cluster before you rely on it.

### No monitor survives

Every OSD keeps old and new OSD maps and its own key. `ceph-objectstore-tool` can collect them into a new store.

**What comes back:** pools, CRUSH, OSD map, OSD keys. **What does not:** everything else. What we found when we did it in the lab (19.2.3):

| Command | Before | After the rebuild |
|---|---|---|
| `ceph auth ls` | 14 entities | `mon.`, `osd.0` to `osd.2`, and the `client.admin` and `mgr.x` we supplied |
| `ceph config dump` | 4 options | Empty |
| `ceph config-key ls` | Our test key and others | Only new `mgr/telemetry` entries |
| `ceph fs ls` | `cephfs` | `No filesystems enabled` |
| `ceph -s` | Healthy | 8 pools, 279 objects, PGs active and clean, `HEALTH_OK` |

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] No monitor store can be opened, including on disks pulled from dead hosts.
> - [ ] The OSDs are **not** encrypted, or you have the LUKS keys elsewhere. They exist only in the monitor store.
> - [ ] The `client.admin` and `mgr` keys are at hand (`/etc/ceph/ceph.client.admin.keyring`), or new ones are acceptable.
> - [ ] All OSDs are stopped, and the damaged monitor directories were copied, not deleted.

1. On every OSD host, with all its OSDs stopped, collect the maps. Carry the same directory from host to host:

```bash
MS=/root/mon-store
mkdir -p $MS
for d in /var/lib/ceph/osd/ceph-*; do
  ceph-objectstore-tool --data-path $d --no-mon-config --op update-mon-db --mon-store-path $MS
done
```

In a cephadm cluster run it for each OSD through `cephadm shell --name osd.12 --mount /root/mon-store:/root/mon-store --`,
so that the OSD directory is activated and mounted.

`Lab output (19.2.3)`

```text
osd.0   : 0 osdmaps trimmed, 268 osdmaps added.
osd.1   : 0 osdmaps trimmed, 2 osdmaps added.
```

2. Build a keyring with `mon.`, `client.admin` and at least one manager. **Every entry must have caps**:

```bash
K=/root/rebuild.keyring
ceph-authtool --create-keyring $K --gen-key -n mon. --cap mon 'allow *'
ceph-authtool $K --import-keyring /etc/ceph/ceph.client.admin.keyring
ceph-authtool $K -n client.admin --cap mon 'allow *' --cap osd 'allow *' --cap mds 'allow *' --cap mgr 'allow *'
ceph-authtool $K --gen-key -n mgr.x --cap mon 'allow profile mgr' --cap osd 'allow *' --cap mds 'allow *'
```

3. Rebuild, naming the monitors in the order of their IP addresses, and read the output:

```bash
cp -a /root/mon-store /root/mon-store.pristine
ceph-monstore-tool /root/mon-store rebuild -- --keyring /root/rebuild.keyring --mon-ids ceph-mon-01
```

> The tool **returns 0 even when it fails to import keys**. In the lab one keyring entry without caps made it print
> `no caps granted to: mds.a` and stop importing. The store started, formed quorum, and then rejected everybody, `client.admin`
> included. You must see one `adding auth for '...'` line per entity. If not, start again from the pristine copy.

4. Put the new `store.db` into the `mon` directory next to a `keyring` that holds the same `mon.` key, fix ownership, and start this
   one monitor, the manager, then the OSDs.
5. Recreate what is missing: client, MDS and RGW keys from your backup (`ceph auth import -i FILE`), configuration,
   the [CephFS map](cephfs-unavailable.md#file-system-map-lost-with-the-monitors), and the cephadm module with its hosts and
   service specs. Then add monitors until you have three or five.

## Validation

```bash
ceph mon stat
ceph quorum_status -f json-pretty
ceph -s
ceph auth ls | grep -E "^(client|mds|mgr|osd)"
ceph config dump
```

At least three monitors are in quorum, all pools exist and PGs are `active+clean`.

## Escalation

Escalate before any STOP block if this is a production cluster, and always when OSDs are encrypted and no `config-key`
backup exists: the data may be unreadable for good.

## Official references

- [Troubleshooting Monitors](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/)
- [Adding/Removing Monitors](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-mons/)
- [Monitor Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/)
- [Troubleshooting](https://docs.ceph.com/en/umbrella/cephadm/troubleshooting/)
