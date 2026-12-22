---
title: "OSD down (OSD_DOWN, OSD_HOST_DOWN, OSD_ROOT_DOWN)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# OSD down (OSD_DOWN, OSD_HOST_DOWN, OSD_ROOT_DOWN)

> **CAUTION** — one or more OSDs are not serving. Redundancy is reduced for every PG on them. Restarting daemons is safe
> only after `ok-to-stop` passes. Do not wipe or replace a device from this runbook; that is a separate, gated SOP.

## Impact and data-loss risk

An OSD marked `down` leaves its PGs with fewer copies. Until the cluster marks it `out` (after `mon_osd_down_out_interval`),
PGs stay `degraded`. If another OSD in the same PG fails, the PG can go `inactive` and clients block. A host-level
`OSD_HOST_DOWN` affects every PG on that host at once.

Data is not lost by a down OSD on its own. Loss happens when the disk is damaged and the other copies are also lost, which
is why disk replacement uses the gates in [replace a failed disk](../sop/osd/replace-failed-disk.md).

## Decision tree

```mermaid
flowchart TD
  A[OSD_DOWN raised] --> B{One OSD or a whole host or CRUSH subtree}
  B -- whole host --> H[Check host reachability and power]
  H --> H2{Host answers over SSH}
  H2 -- no --> H3[Host or network fault. Escalate to the platform owner]
  H2 -- yes --> H4[Check cephadm and podman on the host]
  B -- one OSD --> C{Daemon running on its host}
  C -- no --> D[Read the daemon log]
  D --> E{Device error in dmesg or SMART}
  E -- yes --> F[Replace a failed disk SOP]
  E -- no --> G[Read the log then start the daemon]
  C -- yes --> I{Peers cannot reach it}
  I -- yes --> J[Network fault. See network troubleshooting]
  I -- no --> K[Check heartbeat and clock, then restart]
  G --> V[Validation]
  K --> V
```

## Diagnosis

```bash
OSD_ID=12
ceph health detail
ceph osd tree down
ceph osd find osd.$OSD_ID
ceph orch ps --daemon-type osd | grep "osd.$OSD_ID "
ceph orch host ls
```

`Lab output (19.2.3)`: `ceph health detail` with one OSD down in the lab:

```text
HEALTH_WARN 1 osds down; Degraded data redundancy: 261/783 objects degraded (33.333%), 38 pgs degraded
[WRN] OSD_DOWN: 1 osds down
    osd.2 (root=default,host=vm) is down
    pgs:     38 active+undersized+degraded
             23 active+undersized
```

Read the daemon's log from its host (cephadm), and the kernel log for device errors:

```bash
cephadm logs --name osd.$OSD_ID
dmesg -T | tail -n 100
```

The cluster log says how the OSD went. Read it with `ceph log last 100`. These lines mean different things:

`Lab output (19.2.3)`:

```text
osd.2 marked itself down and dead                 <- clean stop: somebody or systemd stopped it
osd.1 reported immediately failed by osd.0        <- process died, its port refuses connections
osd.1 reported failed by osd.2                    <- port open but silent: hung disk, frozen host, or network
```

The daemon's own log tells a key problem from a disk problem. `Lab output (19.2.3)`, two failure types:

```text
# cephx key deleted from the cluster: nothing wrong with the disk
monclient(hunting): handle_auth_bad_method server allowed_methods [2] but i only support [2]
failed to fetch mon config (--no-mon-config to skip)

# first megabytes of the DB device overwritten: storage problem
bluestore(.../osd.3) _open_db failed to prepare db environment:
osd.3 0 OSD:init: unable to mount object store
 ** ERROR: osd init failed: (5) Input/output error
```

Check the device behind the OSD (see [device health](../sop/osd/device-health.md)):

```bash
ceph device ls-by-daemon osd.$OSD_ID
```

Then read the health metrics for the device ID that the previous command printed:

```bash
ceph device get-health-metrics REPLACE_WITH_DEVICE_ID
```

Read the answers this way:

- Log shows an assertion, a bad superblock or a missing key: software or metadata fault. Collect the log and the
  [CephX users](../security/cephx-users-and-caps.md) state, then escalate. Do not zap.
- `dmesg` shows I/O errors or `SMART` shows reallocated or pending sectors: hardware. Go to the replacement SOP.
- Neither: the daemon stopped or the host is unreachable. Continue to Remediation.

If an entire host is down, `ceph osd tree down` lists every OSD under that host. Check `ceph orch host ls` for `offline`.

## Remediation

### R1 — Confirm that stopping or restarting is safe

```bash
OSD_ID=12
ceph osd ok-to-stop $OSD_ID
```

Run this check before stopping or restarting a running OSD. Starting an OSD that is already down does not need it. If it reports that stopping the OSD would reduce availability, do not stop or
restart it: a restart of the wrong OSD can turn a degraded PG into an inactive one. Go to [inactive PGs](inactive-pgs.md).

### R2 — Restart the daemon (cephadm)

```bash
ceph orch daemon restart osd.$OSD_ID
ceph orch ps --daemon-type osd | grep "osd.$OSD_ID "
```

### R3 — Restart on a package-based host

On the OSD host, as root:

```bash
systemctl restart ceph-osd@$OSD_ID
systemctl status ceph-osd@$OSD_ID --no-pager
```

### R4 — Host down or network partition

Check the host from the admin node, then from the host's peers, over the public and cluster networks. Restart the host or
fix the network with the platform owner. Do not mark the host's OSDs `out` to speed things up: the cluster marks them out
by itself after the interval, and the data then moves.

### R5 — Flapping OSD

An OSD that goes `down` and `up` repeatedly is flapping. Stop the cycle before you tune anything. The troubleshooting
guide describes flapping and the `noup` and `nodown` flags. Use those flags only with a named reason and a timer, as set out
in [flags and weights](../sop/osd/osd-flags-and-weights.md). The option table in the 21.2.2 source defines
`osd_max_markdown_count` (default `5`) and `osd_max_markdown_period` (default `10_min`), which limit how often an OSD is
marked down for flapping; read the troubleshooting page before you change them.

### R6 — Device failure

Do not restart a daemon on a device that shows I/O errors more than once. Use [replace a failed disk](../sop/osd/replace-failed-disk.md),
which drains the OSD first.

## Validation

```bash
ceph osd tree down                         # no output for the OSD
ceph orch ps --daemon-type osd | grep "osd.$OSD_ID "   # running
ceph health detail                         # OSD_DOWN gone
ceph -s                                    # PGs returning to active+clean
```

Recovery after a restart is normal; the cluster reports `degraded` until the PGs catch up.

## Escalation

Escalate to the storage owner when:

- the same OSD goes down again within a day,
- `OSD_HOST_DOWN` affects a host that was not touched,
- any PG becomes `inactive` (see [inactive PGs](inactive-pgs.md)),
- `ok-to-stop` says no and the OSD cannot come back.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
- <https://docs.ceph.com/en/umbrella/rados/operations/devices/>
