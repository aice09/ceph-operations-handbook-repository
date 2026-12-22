---
title: "Host failure"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Host failure

## Impact and data-loss risk

All OSDs of the host are down. With `host` as the failure domain, each PG loses at most one copy, so I/O continues.
Risk rises only when a second host fails before the first one has recovered. Ten minutes after its OSDs went down, they
are marked `out` (`mon_osd_down_out_interval`, 10 minutes by default). Recovery then starts, if the other hosts have room.

A host that is destroyed and whose disks are gone is different: those PGs must be rebuilt from the surviving copies.

## Decision tree

```mermaid
flowchart TD
  A[All OSDs of one host down] --> B{Host reachable by BMC}
  B -- yes, can boot --> C{Back within an hour}
  C -- yes --> D[Set noout on the host, repair, boot]
  C -- no --> E[Let recovery run]
  B -- OS disk dead, data disks fine --> F[Reinstall, then activate the OSDs]
  B -- host destroyed --> G{Can the disks move to another chassis}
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

A whole-host failure is reported as `OSD_HOST_DOWN`. Check whether the host also ran a monitor, a manager, an MDS or an RGW:
`ceph mon stat` and `ceph fs status` show that.

Can the rest absorb the data? The used space must stay below the nearfull ratio (0.85 by default) once the host's share
moves to the other hosts. `ceph osd df tree` shows the per-host usage.

## Remediation

### The host will be back soon

Stop the OSDs of this host from being marked out while it is down. The flag is set per OSD, so list them first:

```bash
HOST=ceph-osd-01
ceph osd set-group noout $(ceph osd ls-tree $HOST)
```

When the OSDs are up again, remove the flag from the same list:

```bash
ceph osd unset-group noout $(ceph osd ls-tree $HOST)
```

Do not leave `noout` on after the host is back. A failure later on would then never be marked out.

### The OS is lost, but the data disks are good

Nothing has to be copied over the network. Reinstall the OS with the **same host name**, install the container engine,
authorise the cluster's SSH key, and then let cephadm find the OSDs again:

```bash
HOST=ceph-osd-01
ceph cephadm get-pub-key > ceph.pub
ssh-copy-id -f -i ceph.pub root@$HOST
ceph cephadm check-host $HOST
ceph cephadm osd activate $HOST
```

`ceph cephadm osd activate` finds the existing OSDs on the disks and creates their daemons again. Encrypted OSDs work too,
because their keys are kept by the monitors. The same method works when all the disks are moved into a spare chassis.

### The host is gone for good

**What is lost:** any PG whose only remaining copy was on this host. `ceph orch host rm --offline --force` removes the host's
OSDs without checking that.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The host and its disks will not come back.
> - [ ] Every PG is active without this host, or the rebuild after the removal is accepted.
> - [ ] `ceph osd safe-to-destroy` passes for every OSD of the host.
> - [ ] The monitors keep a majority without the host.

```bash
HOST=ceph-osd-01
ceph osd safe-to-destroy $(ceph osd ls-tree $HOST)
ceph orch host rm $HOST --offline --force
ceph osd crush rm $HOST
```

Service specifications that name the host must be edited before the removal. The full steps are in
[remove a host](../sop/removal/remove-host.md).

## Validation

```bash
ceph orch host ls
ceph osd tree
ceph pg stat
ceph osd dump | grep ^flags
```

The host's OSDs are `up`, or the host is gone from the tree. PGs are `active`, and recovery is progressing in `ceph -s`.

## Escalation

Escalate when PGs are inactive with only one host down. The CRUSH rule then probably uses `osd` as the failure domain,
or `min_size` equals `size`. See [pools and CRUSH](../storage/pools-and-crush.md).

## Official references

- [Host Management](https://docs.ceph.com/en/umbrella/cephadm/host-management/)
- [OSD service](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [Troubleshooting OSDs](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/)
