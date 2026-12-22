---
title: "Installation prerequisites"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Installation prerequisites

> **CAUTION** — the steps install packages and change host settings. Run them on hosts that carry no other workload.

## Operating system

From the upstream table for each release. "Host" means tested as a container host for cephadm.

| Distribution | Squid 19 | Tentacle 20 | Umbrella 21 |
|---|---|---|---|
| CentOS Stream 9 | Packages, host | Packages, host | Packages, host. Upstream stops EL9 packages when the distribution ends (May 2027) |
| Rocky Linux 10 | – | Packages, host (from 20.2.2) | Packages, host |
| Ubuntu 22.04 | Packages, host | Packages, host | Packages, host |
| Ubuntu 24.04 | – | Listed as upcoming | Packages, host |
| Ubuntu 26.04 | – | – | – |
| Debian 12 | Packages, untested | Packages, untested | Packages, untested |
| Debian 13 | – | – | Packages, untested |

- Containers bring their own userland (CentOS Stream 9 before Umbrella, Rocky 10 from Umbrella), so the host OS need not match.
- For an Umbrella production cluster choose Rocky 10 or Ubuntu 24.04. RHEL and its other rebuilds are close to Rocky but are not in the upstream table.
- Never upgrade the host OS and Ceph in the same step.
- ARM64: upstream says that ARM container images exist for a limited set of daemons.

**Kernel.** Servers need nothing special. For kernel clients: RBD needs at least 4.19, and 5.3 for a useful feature set; encrypted msgr2 needs 5.11; `aes256k` keys need 7.0 or a backport (CentOS Stream 9 and 10 have it).

**CPU.** Umbrella containers need x86-64-v3. Check every host:

```bash
/lib64/ld-linux-x86-64.so.2 --help | grep 'x86-64-v3'
```

The line must end in `(supported, searched)`. In virtual machines set the CPU model to `host` or `x86-64-v3`; the generic default is often lower.

## Software on every host

| Requirement | Detail |
|---|---|
| Python | 3.9 or later for the Umbrella `cephadm`. The upstream install page still says 3.6; the release notes are newer |
| Container engine | Podman or Docker |
| systemd, LVM2 | cephadm checks for `systemctl` and `lvcreate` |
| Time synchronisation | An **active** unit: chrony, systemd-timesyncd, ntpd, ntpsec, openntpd or timemaster |
| SSH server | root, or a user with passwordless `sudo` |

### Podman compatibility

| Podman | Ceph 16.2.1 and later |
|---|---|
| 2.0, 2.1 | Works (code minimum: 2.0.2) |
| 2.2 | **Broken**, do not use |
| 3.0 and later | Works |

Upstream gives no minimum Docker version. With Docker, consider `"live-restore": true` in `/etc/docker/daemon.json`, so that a daemon upgrade does not stop all containers of the host.

### Install

RHEL family:

```bash
sudo dnf install -y podman lvm2 chrony python3
sudo systemctl enable --now chronyd
```

Ubuntu or Debian:

```bash
sudo apt-get update
sudo apt-get install -y podman lvm2 chrony python3
sudo systemctl enable --now chrony
```

Install these yourself, although `cephadm prepare-host` can. On Ubuntu, `prepare-host` first tries to add an external Podman repository with the retired `apt-key` tool, which can fail. If Podman is already there, it skips this.

Do **not** install the `ceph-osd` package on cephadm hosts: its udev rules and units interfere with the containers.

## Names, addresses, time

```bash
hostname
getent hosts "$(hostname)"
chronyc tracking
timedatectl show -p NTPSynchronized
```

- `hostname` must return the exact name you give to the orchestrator. Use short names (`ceph-mon-01`).
- Every host needs a static address on the public network.
- Use at least three NTP sources that all hosts share. Monitors warn at a difference of 0.05 s.

Network and firewall: [design](../../networking/design.md), [ports](../../networking/firewall-dns.md#ports).

## Disks

cephadm uses a drive only if it has no partitions, no LVM state, no file system or BlueStore label, is not mounted, and is at least 5 GB.

```bash
lsblk -o NAME,SIZE,ROTA,TYPE,FSTYPE,MOUNTPOINT,MODEL,SERIAL
sudo pvs
```

If a drive holds old data, find out whose it is before you wipe it. The wipe is in [remove-osd](../removal/remove-osd.md) with its confirmations.

- One OSD per drive. Put HBAs in IT/JBOD mode, no hardware RAID below an OSD.
- Separate, mirrored drives for the operating system.
- Confirm that serial numbers are visible and that you can switch on drive locator LEDs.

## Choose the image

```bash
export CEPH_IMAGE=quay.io/ceph/ceph:v21.2.2
```

| Reference | Meaning |
|---|---|
| `:v21`, `:v21.2` | Moves with every release. Avoid in production |
| `:v21.2.2` | One Ceph version; may be rebuilt for OS fixes |
| `:v21.2.2-20261221` (pattern `vX.Y.Z-YYYYMMDD`) | One build |
| `@sha256:…` | Exactly one image. Best for production |
| `:latest` | Never |

Resolve a tag to its digest and record it:

```bash
sudo podman pull "$CEPH_IMAGE"
sudo podman image inspect --format '{{index .RepoDigests 0}}' "$CEPH_IMAGE"
```

> **UNVERIFIED** — the dated tag in the table shows the pattern only; quay.io was not reachable from the build environment. List the real tags with `skopeo list-tags docker://quay.io/ceph/ceph`.

## Get cephadm

Use **one** of the two ways.

**A. Standalone file** from the release you deploy (upstream documents the `el9` path):

```bash
CEPH_RELEASE=21.2.2
curl --silent --fail --remote-name --location "https://download.ceph.com/rpm-${CEPH_RELEASE}/el9/noarch/cephadm"
chmod +x cephadm
./cephadm version
sudo ./cephadm add-repo --release umbrella
sudo ./cephadm install
sudo cephadm install ceph-common
which cephadm
```

> **UNVERIFIED** — download.ceph.com was not reachable from the build environment. If `el9` returns 404 for a 21.2.x version, try `el10` in the path.

**B. Distribution package** (`dnf install cephadm`, `apt install cephadm`). The version can be older than you want. Bootstrap refuses an image of another release than the tool, so update it with `add-repo` and `install` as above.

Do not bootstrap with the `cephadm` of 21.2.0: it identified itself as a development build and used a development image by default. This was fixed in 21.2.1.

Repositories written by `add-repo`:

| Family | File |
|---|---|
| Debian, Ubuntu | `/etc/apt/sources.list.d/ceph.list` |
| RHEL family | `/etc/yum.repos.d/ceph.repo` |

## Check a host

```bash
sudo cephadm check-host --expect-hostname "$(hostname)"
sudo cephadm gather-facts | head -40
sudo cephadm list-networks
```

Go on when `check-host` ends with `Host looks OK`.

## Checklist

- [ ] OS and CPU level supported for the chosen release, on every host.
- [ ] Container engine, LVM2, Python and an active time service.
- [ ] Unique short host names, static addresses, MTU tested end to end.
- [ ] Firewall open between all hosts.
- [ ] Drives empty, serial numbers recorded.
- [ ] Image version or digest written down, and reachable from every host.
- [ ] Kernel client versions known (CephX key type).
- [ ] BMC access works.

## Official references

- [OS recommendations](https://docs.ceph.com/en/umbrella/start/os-recommendations/)
- [cephadm compatibility](https://docs.ceph.com/en/umbrella/cephadm/compatibility/)
- [cephadm installation](https://docs.ceph.com/en/umbrella/cephadm/install/)
- [Ceph container images](https://docs.ceph.com/en/umbrella/install/containers/)
- [OSD service: device rules](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
