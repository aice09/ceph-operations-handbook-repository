---
title: "Host failure"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Host failure

## Impact and data-loss risk

All OSDs of the host are down. With `host` as the failure domain, each PG loses at most one copy, so I/O continues. Risk rises only if
another host fails. After 10 minutes its OSDs are marked `out` and recovery starts, if the other hosts have room.

## Decision tree

```mermaid
flowchart TD
  A[All OSDs of one host down] --> B{Host reachable by BMC?}
  B -- yes, can boot --> C{Back within an hour?}
  C -- yes --> D[Set noout on the host, repair, boot]
  C -- no --> E[Let recovery run]
  B -- OS disk dead, data disks fine --> F[Reinstall, then activate the OSDs]
  B -- host destroyed --> G{Can disks move to another chassis?}
  G -- yes --> F
  G -- no --> H[STOP: remove the host offline]
```

## Diagnosis

```bash
HOST=ceph-osd-01
ceph osd tree down
ceph orch host ls
ceph orch ps $HOST
ceph pg dump_stuck inactive
ceph osd df tree
```

A whole-host failure is reported with `OSD_HOST_DOWN`. Did the host also run a monitor, manager, MDS or RGW? Check `ceph mon stat` and
`ceph fs status`.

Can the rest absorb it? Used space divided by the remaining raw capacity must stay below 0.85.

## Remediation

### The host will be back soon

```bash
HOST=ceph-osd-01
ceph osd set-group noout $HOST
ceph osd unset-group noout $HOST
```

Unset the flag as soon as the OSDs are up.

### The OS is lost, but the data disks are good

Nothing has to be copied over the network. Reinstall the OS with the **same host name**, install the container engine and `cephadm`,
authorise the cluster's SSH key, then:

```bash
HOST=ceph-osd-01
ceph cephadm get-pub-key > ceph.pub
ssh-copy-id -f -i ceph.pub root@$HOST
ceph cephadm check-host $HOST
ceph cephadm osd activate $HOST
```

`osd activate` finds existing OSDs on the disks and creates their daemons again. Encrypted OSDs work too, because their keys are in the
monitors. The same method works when you move all disks into a spare chassis.

### The host is gone for good

**What is lost:** the only remaining copy of a PG, if any other copy is missing at this time. `ceph orch host rm --offline --force` purges
the host's OSDs without checking that.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The host and its disks will not come back.
> - [ ] All PGs are `active+clean` without this host, or at least active, with the rebuild accepted as running later.
> - [ ] `ceph osd safe-to-destroy` passes for all its OSDs.
> - [ ] Monitors keep a majority without it.

```bash
HOST=ceph-osd-01
ceph osd safe-to-destroy $(ceph osd ls-tree $HOST)
ceph orch host rm $HOST --offline --force
ceph osd crush rm $HOST
```

Service specs that name the host have to be edited. Details: [remove a host](../sop/removal/remove-host.md).

## Validation

```bash
ceph orch host ls
ceph osd tree
ceph pg stat
ceph osd dump | grep ^flags
```

## Escalation

Escalate when PGs are inactive with only one host down: the CRUSH rule probably uses `osd` as the failure domain or `min_size` equals
`size`.

## Official references

- [Host Management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [List Devices](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
