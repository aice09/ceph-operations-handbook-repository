---
title: "Package-based deployment by hand"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "package-based"
verified: "2026-12-22"
---

# Package-based deployment by hand

> **CAUTION** — creates a new cluster without an orchestrator. You then do placement, upgrades and repairs yourself. Never run it on a host with an existing cluster.

## 1. Purpose

Build a cluster from distribution packages and systemd units: where containers are not allowed, or to learn how the parts fit together.

## 2. Scope

Three monitors, two managers, OSDs, one MDS pair and RGW. For normal new clusters use [cephadm](cephadm-bootstrap.md).

## 3. Applicable versions

Squid, Tentacle and Umbrella. The sequence was run with 19.2.3 binaries on one machine: key creation, monmap, three monitors joining a quorum, MGR, one OSD, MDS and a file system. Systemd units, `ceph-volume` and repository downloads were not part of that test.

## 4. Deployment method

DEB or RPM packages, no containers.

## 5. Prerequisites

- [prerequisites.md](prerequisites.md) for OS, time, names and drives. A container engine is not needed.
- Hosts `ceph-mon-01` to `-03` (10.10.10.11 to .13) and `ceph-osd-01` onwards, names resolvable everywhere.

## 6. Required privileges

root on every host.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Keyrings readable by others | Medium | Full cluster access | `umask 077`; delete temporary copies |
| Second cluster created by a repeated `--mkfs` | Low | Monitors that cannot join | Run each step once, check the FSID |
| Wrong drive given to `ceph-volume` | Medium | Data on it destroyed | Check the serial number first |
| No orchestrator | Certain | More manual work and errors later | Automate, or plan [adoption](adopt-legacy-cluster.md) |

## 8. Pre-operation health checks

```bash
ls -A /etc/ceph /var/lib/ceph/mon 2>/dev/null
hostname
chronyc tracking
lsblk -o NAME,SIZE,ROTA,FSTYPE,MOUNTPOINT,SERIAL
```

No old cluster files and an active time service are required.

## 9. Procedure

### Step 1 — Repository and packages (all hosts)

Ubuntu:

```bash
RELEASE=umbrella
CODENAME=$(. /etc/os-release && echo "$VERSION_CODENAME")
sudo install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://download.ceph.com/keys/release.asc | sudo tee /etc/apt/keyrings/ceph.asc >/dev/null
echo "deb [signed-by=/etc/apt/keyrings/ceph.asc] https://download.ceph.com/debian-${RELEASE}/ ${CODENAME} main" \
  | sudo tee /etc/apt/sources.list.d/ceph.list
sudo apt-get update
apt-cache policy ceph
sudo apt-get install -y ceph ceph-mds ceph-volume
```

Rocky 10 (needs EPEL). `/etc/yum.repos.d/ceph.repo`:

```ini
[ceph]
name=Ceph packages
baseurl=https://download.ceph.com/rpm-umbrella/el10/$basearch
enabled=1
gpgcheck=1
gpgkey=https://download.ceph.com/keys/release.asc

[ceph-noarch]
name=Ceph noarch packages
baseurl=https://download.ceph.com/rpm-umbrella/el10/noarch
enabled=1
gpgcheck=1
gpgkey=https://download.ceph.com/keys/release.asc
```

```bash
sudo dnf install -y epel-release
sudo dnf install -y ceph
```

Check that the version comes from the Ceph repository and not from the distribution. Pin it, so that a routine OS update does not upgrade Ceph.

### Step 2 — Configuration and keys (`ceph-mon-01`, as root)

```bash
umask 077
FSID=$(uuidgen)
cat > /etc/ceph/ceph.conf <<CONF
[global]
fsid = $FSID
mon_initial_members = ceph-mon-01
mon_host = 10.10.10.11,10.10.10.12,10.10.10.13
public_network = 10.10.10.0/24
cluster_network = 10.10.20.0/24
auth_cluster_required = cephx
auth_service_required = cephx
auth_client_required = cephx
osd_pool_default_size = 3
osd_pool_default_min_size = 2
CONF
chmod 644 /etc/ceph/ceph.conf
ceph-authtool --create-keyring /tmp/ceph.mon.keyring --gen-key -n mon. --cap mon 'allow *'
ceph-authtool --create-keyring /etc/ceph/ceph.client.admin.keyring --gen-key -n client.admin \
  --cap mon 'allow *' --cap osd 'allow *' --cap mds 'allow *' --cap mgr 'allow *'
ceph-authtool --create-keyring /var/lib/ceph/bootstrap-osd/ceph.keyring --gen-key -n client.bootstrap-osd \
  --cap mon 'profile bootstrap-osd' --cap mgr 'allow r'
ceph-authtool /tmp/ceph.mon.keyring --import-keyring /etc/ceph/ceph.client.admin.keyring
ceph-authtool /tmp/ceph.mon.keyring --import-keyring /var/lib/ceph/bootstrap-osd/ceph.keyring
chown ceph:ceph /tmp/ceph.mon.keyring /var/lib/ceph/bootstrap-osd/ceph.keyring
```

### Step 3 — First monitor (`ceph-mon-01`, as root)

```bash
FSID=$(awk '/^fsid/ {print $3}' /etc/ceph/ceph.conf)
monmaptool --create --addv ceph-mon-01 '[v2:10.10.10.11:3300,v1:10.10.10.11:6789]' --fsid "$FSID" /tmp/monmap
monmaptool --print /tmp/monmap
chown ceph:ceph /tmp/monmap
sudo -u ceph mkdir -p /var/lib/ceph/mon/ceph-ceph-mon-01
sudo -u ceph ceph-mon --mkfs -i ceph-mon-01 --monmap /tmp/monmap --keyring /tmp/ceph.mon.keyring
systemctl enable --now ceph-mon@ceph-mon-01
ceph -s
```

The cluster allows only `aes256k` CephX keys if the packages are 19.2.6, 20.2.4, 21.2.0 or later. If old kernel clients must connect, see [CephX on new clusters](cephadm-bootstrap.md#cephx-key-type-on-new-clusters).

### Step 4 — Further monitors, one after the other

On `ceph-mon-01`:

```bash
umask 077
ceph auth get mon. -o /tmp/mon.keyring
ceph mon getmap -o /tmp/monmap.current
scp /etc/ceph/ceph.conf /etc/ceph/ceph.client.admin.keyring root@ceph-mon-02:/etc/ceph/
scp /tmp/mon.keyring /tmp/monmap.current root@ceph-mon-02:/tmp/
```

On `ceph-mon-02`:

```bash
NAME=ceph-mon-02
chown ceph:ceph /tmp/mon.keyring /tmp/monmap.current
sudo -u ceph mkdir -p "/var/lib/ceph/mon/ceph-$NAME"
sudo -u ceph ceph-mon --mkfs -i "$NAME" --monmap /tmp/monmap.current --keyring /tmp/mon.keyring
systemctl enable --now "ceph-mon@$NAME"
ceph mon stat
rm -f /tmp/mon.keyring /tmp/monmap.current
```

Wait until the new monitor is in quorum, then repeat for `ceph-mon-03`. While the second joins, the cluster needs both monitors, so expect a short pause.

Finally:

```bash
ceph config set mon auth_allow_insecure_global_id_reclaim false
rm -f /tmp/ceph.mon.keyring /tmp/monmap /tmp/mon.keyring /tmp/monmap.current
```

### Step 5 — Managers (`ceph-mon-01` and `ceph-mon-02`)

```bash
umask 077
NAME=$(hostname)
sudo -u ceph mkdir -p "/var/lib/ceph/mgr/ceph-$NAME"
ceph auth get-or-create "mgr.$NAME" mon 'allow profile mgr' osd 'allow *' mds 'allow *' \
  -o "/var/lib/ceph/mgr/ceph-$NAME/keyring"
chown ceph:ceph "/var/lib/ceph/mgr/ceph-$NAME/keyring"
systemctl enable --now "ceph-mgr@$NAME"
ceph mgr stat
```

### Step 6 — OSDs (each storage host)

Copy `/etc/ceph/ceph.conf` and `/var/lib/ceph/bootstrap-osd/ceph.keyring` to the host. The admin keyring is not needed there. Then, for each drive:

```bash
DEV=/dev/sdb
lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINT,SERIAL "$DEV"
ceph-volume inventory "$DEV"
ceph-volume lvm create --data "$DEV"
```

With a DB on a faster device, prepare a logical volume and add `--block.db ceph-db/db-sdb`. For many drives, preview a batch first:

```bash
ceph-volume lvm batch --report /dev/sdb /dev/sdc /dev/sdd --db-devices /dev/nvme0n1
```

Run it again without `--report` to create the OSDs. `ceph-volume` enables the systemd units. Check with `ceph osd tree`.

### Step 7 — CephFS (two hosts)

```bash
umask 077
NAME=$(hostname)
sudo -u ceph mkdir -p "/var/lib/ceph/mds/ceph-$NAME"
ceph auth get-or-create "mds.$NAME" mon 'allow profile mds' mgr 'allow profile mds' \
  osd 'allow rw tag cephfs *=*' mds 'allow' -o "/var/lib/ceph/mds/ceph-$NAME/keyring"
chown ceph:ceph "/var/lib/ceph/mds/ceph-$NAME/keyring"
systemctl enable --now "ceph-mds@$NAME"
```

Once:

```bash
ceph osd pool create cephfs_metadata
ceph osd pool create cephfs_data --bulk
ceph fs new cephfs cephfs_metadata cephfs_data
ceph fs status
```

### Step 8 — RGW

```bash
umask 077
NAME=rgw.$(hostname)
apt-get install -y radosgw || dnf install -y ceph-radosgw
sudo -u ceph mkdir -p "/var/lib/ceph/radosgw/ceph-$NAME"
ceph auth get-or-create "client.$NAME" mon 'allow rw' osd 'allow rwx' \
  -o "/var/lib/ceph/radosgw/ceph-$NAME/keyring"
chown ceph:ceph "/var/lib/ceph/radosgw/ceph-$NAME/keyring"
ceph config set "client.$NAME" rgw_frontends "beast port=8080"
systemctl enable --now "ceph-radosgw@$NAME"
curl -sS -o /dev/null -w '%{http_code}\n' http://localhost:8080/
```

The upstream page uses the capability `profile rgw`. That profile was found only in the 21.2.2 sources, so the older, working capabilities are shown.

### Step 9 — Dashboard (optional)

```bash
apt-get install -y ceph-mgr-dashboard || dnf install -y ceph-mgr-dashboard
ceph mgr module enable dashboard
ceph dashboard create-self-signed-cert
umask 077
printf '%s' "$DASHBOARD_PASSWORD" > /tmp/dash.pw
ceph dashboard ac-user-create admin -i /tmp/dash.pw administrator
rm -f /tmp/dash.pw
ceph mgr services
```

Install the package on every MGR host and read the password into the variable with `read -rs DASHBOARD_PASSWORD`.

## 10. Expected output

`Lab output (19.2.3)` after the third monitor, shortened:

```text
e3: 3 mons at {ceph-mon-01=[v2:…,v1:…],ceph-mon-02=[…],ceph-mon-03=[…]} … leader 0 ceph-mon-01, quorum 0,1,2 ceph-mon-01,ceph-mon-02,ceph-mon-03
```

and after MGR, OSD and MDS (one OSD, so the lab pool size was 1):

```text
  services:
    mon: 3 daemons, quorum ceph-mon-01,ceph-mon-02,ceph-mon-03 (age 9m)
    mgr: ceph-mon-01(active, since 9m)
    mds: 1/1 daemons up
    osd: 1 osds: 1 up (since 8m), 1 in (since 9m)
```

## 11. Validation

```bash
ceph -s
ceph versions
ceph osd tree
systemctl list-units 'ceph*' --no-pager
systemctl is-enabled ceph-mon@"$(hostname)"
```

Reboot one host at a time and check that all its daemons come back. Then [post-install-validation.md](post-install-validation.md).

## 12. Rollback

- A monitor that did not join: stop its unit, correct the cause, delete **only that monitor's** new directory and repeat its `--mkfs`.
- An OSD on the wrong drive: [remove-osd](../removal/remove-osd.md). The former content of the drive is lost.
- A whole failed test cluster without data: [decommission](../removal/decommission-cluster.md).

## 13. Escalation

| Symptom | Check |
|---|---|
| `ceph -s` hangs | No quorum: `journalctl -u ceph-mon@NAME`, ports 3300 and 6789 |
| Monitor does not join | FSID, the `mon.` key, `public_network`, time |
| `ceph-mon` cannot read its store | Ownership must be `ceph:ceph` |
| OSD does not start | `/var/log/ceph/ceph-osd.ID.log`, `ceph-volume lvm list` |
| `unable to find a keyring` | Path `/var/lib/ceph/TYPE/ceph-ID/keyring` and its owner |

## 14. Post-operation checks

- [ ] No keyrings left in `/tmp`.
- [ ] Admin keyring only on administration hosts.
- [ ] Package versions pinned.
- [ ] Monitoring set up by hand: `ceph mgr module enable prometheus`, node-exporter, alerts.
- [ ] `ceph.conf` identical on all hosts, or its options moved with `ceph config assimilate-conf`.

## 15. Official references

- [Manual deployment](https://docs.ceph.com/en/umbrella/install/manual-deployment/)
- [Get packages](https://docs.ceph.com/en/umbrella/install/get-packages/)
- [Adding and removing monitors](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-mons/)
- [Deploying MDS daemons](https://docs.ceph.com/en/umbrella/cephfs/add-remove-mds/)
- [MGR administrator guide](https://docs.ceph.com/en/umbrella/mgr/administrator/)
