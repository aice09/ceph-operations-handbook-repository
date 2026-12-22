---
title: "Failed-disk identification"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Failed-disk identification

A down OSD is a symptom. Pulling a healthy disk while another copy is missing turns an incident into data loss, so
prove which layer failed first.

## Decision diagram

```mermaid
flowchart TD
  A[OSD down or slow] --> B{Other OSDs on the same host down too?}
  B -- all of them --> C{Host answers ping and SSH?}
  C -- no --> H[Host or network failure]
  C -- yes --> N{Cluster network and MTU fine?}
  N -- no --> NET[Network failure]
  N -- yes --> CT[Container engine, controller or backplane]
  B -- a group of them --> DB{Same DB or WAL device?}
  DB -- yes --> SSD[Shared SSD failure]
  DB -- no --> HBA[HBA, expander or backplane]
  B -- only this one --> K{I/O errors for its device in the kernel log?}
  K -- yes --> D[Disk failure]
  K -- no --> S{SMART or NVMe health bad?}
  S -- yes --> D
  S -- no --> L{OSD log}
  L -- EIO or bad label --> D
  L -- auth, OOM, assert, suicide timeout --> DM[Daemon failure]
```

## Decision table

| Evidence | Disk | Daemon | Host | Network |
|---|---|---|---|---|
| Scope | One OSD, or all sharing one DB device | One OSD, any host | Every daemon on the host | Hosts sharing a switch, VLAN or MTU |
| Kernel log | `I/O error, dev sdX`, medium error, link reset | Clean, or OOM kill | Unreachable | NIC link flaps, `rx` errors |
| `systemctl` state | Restarts, then `failed` | `failed`, or crash loop | Unreachable | Running |
| OSD log | `(5) Input/output error`, `unable to mount object store` | Assert, `suicide timed out`, auth error | Stops abruptly | `heartbeat_check: no reply`, `wrongly marked me down` |
| `ceph crash ls` | Possible | Likely | No | No |
| SMART | Reallocated or pending sectors, media errors | Good | Unknown | Good |
| Restart helps | No, or for minutes | Often | After boot | No: it flaps |
| Next page | [Replace a disk](replace-disk.md) | [OSD down](../../runbooks/osd-down.md) | [Host failure](../../runbooks/host-failure.md) | [Network partition](../../runbooks/network-partition.md) |

## Step 1 — Scope

```bash
ceph osd tree down
ceph health detail
ceph crash ls-new
```

`Lab output (19.2.3)`

```text
ID  CLASS  WEIGHT   TYPE NAME      STATUS  REWEIGHT  PRI-AFF
-1         0.02939  root default
-3         0.02939      host vm
 2    hdd  0.00980          osd.2    down   1.00000  1.00000
```

The monitor log also says how the OSD went. These two lines mean different things:

`Lab output (19.2.3)`

```text
osd.2 marked itself down and dead                 <- clean stop: somebody or systemd stopped it
osd.1 reported immediately failed by osd.0        <- process died, its port refuses connections
osd.1 reported failed by osd.2                    <- port open but silent: hung disk, frozen host, or network
```

> A frozen OSD on a small cluster may never be marked down. The monitors need reports from two different hosts
> (`mon_osd_min_down_reporters` = 2, `mon_osd_reporter_subtree_level` = host). In the lab, where all OSDs shared one
> host, a hung OSD stayed `up` and the only sign was `SLOW_OPS`. Look for slow ops as well as down OSDs.

## Step 2 — Map the OSD to a disk, a serial number and a slot

```bash
OSD_ID=12
ceph osd find $OSD_ID
ceph osd metadata $OSD_ID | grep -E '"(hostname|devices|device_ids|device_paths|bluefs_db_devices|rotational)"'
ceph device ls-by-daemon osd.$OSD_ID
```

`Illustrative output`

```text
DEVICE                      HOST:DEV          EXPECTED FAILURE
SEAGATE_ST16000NM_ZL2EXAMP  ceph-osd-01:sdf
```

Then on the host:

```bash
cephadm ceph-volume lvm list
lsblk -o NAME,SIZE,ROTA,SERIAL,WWN,HCTL,MOUNTPOINT
ls -l /dev/disk/by-path/ /dev/disk/by-id/
```

Record the **serial number**. Kernel names (`sdf`) can change at the next boot, and after a hot-unplug the name in
`ceph osd metadata` may already point at another disk. If the disk no longer answers, find it by elimination: the slot
whose serial is missing from `lsblk`.

## Step 3 — Ask the disk

```bash
DEV=/dev/sdf
dmesg -T | grep -iE "I/O error|medium error|blk_update_request|nvme.*(reset|timeout)|link is" | tail -20
smartctl -x $DEV
```

How to read it: [SMART diagnostics](smart-diagnostics.md).

## Step 4 — Ask the daemon

```bash
OSD_ID=12
cephadm logs --name osd.$OSD_ID -- -n 200 --no-pager
cephadm shell --name osd.$OSD_ID -- ceph-bluestore-tool show-label --path /var/lib/ceph/osd/ceph-$OSD_ID
```

What different failures print when the OSD starts:

`Lab output (19.2.3)`

```text
# cephx key deleted from the cluster: nothing wrong with the disk
monclient(hunting): handle_auth_bad_method server allowed_methods [2] but i only support [2]
failed to fetch mon config (--no-mon-config to skip)

# first megabytes of the DB device overwritten: storage problem
bluestore(.../osd.3) _open_db failed to prepare db environment:
osd.3 0 OSD:init: unable to mount object store
 ** ERROR: osd init failed: (5) Input/output error
```

A valid label with the right `whoami` and `ceph_fsid` shows that at least the start of the disk is readable. Then
[repair the key](../../runbooks/auth-failure.md) instead of replacing the disk.

## Step 5 — Mark the slot

Light the LED before anyone walks to the rack, and have the technician read back the serial.

```bash
DEVID=SEAGATE_ST16000NM_ZL2EXAMP
ceph device light on $DEVID fault
ceph device light off $DEVID fault
```

This runs `lsmcli` on the host through cephadm. It depends on the HBA, enclosure and kernel, and may do nothing. Test
it on a healthy disk before you need it. Fallback: `ledctl locate=/dev/sdf` from the `ledmon` package.

## Official references

- [Device Management](https://docs.ceph.com/en/umbrella/rados/operations/devices/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
- [Configuring Monitor/OSD Interaction](https://docs.ceph.com/en/umbrella/rados/configuration/mon-osd-interaction/)
