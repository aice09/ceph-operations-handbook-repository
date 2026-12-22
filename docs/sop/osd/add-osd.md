---
title: "Add an OSD"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm; package-based (ceph-volume)"
verified: "2026-12-22"
---

# Add an OSD

> **CAUTION** — new capacity makes CRUSH move data. Clients can notice backfill traffic.

## 1. Purpose

Add disks to an existing cluster without surprising the clients or the orchestrator.

## 2. Scope

New OSDs on hosts that already belong to the cluster. New hosts: add them first
([deploy services](../installation/deploy-services.md)). Replacing a dead disk: [replace a disk](replace-disk.md).

## 3. Applicable versions

19.2, 20.2, 21.2.

## 4. Deployment method

cephadm service specs, with `ceph-volume` for package-based hosts.

## 5. Prerequisites

- The device is empty: no partitions, LVM or file system, not mounted, at least 5 GB.
- Same class and similar size as its peers. A much larger disk attracts proportionally more PGs and I/O.
- Capacity is spread over failure domains. One big host among small ones cannot be used fully.

## 6. Required privileges

`client.admin`; root on the host for `ceph-volume`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Spec consumes disks meant for something else | Medium | Data on them is lost | Dry run; filter by model or size, not `all: true` |
| Large rebalance under load | High | Latency | `norebalance` during setup, one host at a time |
| Wrong device class | Low | Data lands on the wrong tier | Check `ceph osd tree` before unsetting flags |

## 8. Pre-operation health checks

```bash
ceph -s
ceph osd df tree
ceph osd dump | grep -E "^flags|full_ratio"
ceph orch device ls --refresh
ceph orch ls osd
```

PGs should be `active+clean`, unless you are adding space because the cluster is full; then see
[full cluster](../../runbooks/full-cluster.md).

## 9. Procedure

### Step 1 — Hold rebalancing

```bash
ceph osd set norebalance
```

`norebalance` stops movement of misplaced data but still lets degraded PGs recover, unlike `nobackfill`.

### Step 2 — Preview the spec

```bash
cat > osd-hdd.yaml <<'YAML'
service_type: osd
service_id: hdd-nvme-db
placement:
  label: osd
spec:
  data_devices:
    rotational: 1
  db_devices:
    rotational: 0
YAML
ceph orch apply -i osd-hdd.yaml --dry-run
```

The first dry run can answer that the preview is not ready. Repeat after a minute. Check every host and device listed.

### Step 3 — Create the OSDs

```bash
ceph orch apply -i osd-hdd.yaml
ceph orch ps --daemon-type osd --refresh
```

For a single disk without a spec:

```bash
HOST=ceph-osd-04
DEV=/dev/sdc
ceph orch daemon add osd $HOST:$DEV
```

Package-based: `ceph-volume lvm create --data /dev/sdc` on the host.

### Step 4 — Release rebalancing

```bash
ceph osd tree
ceph osd unset norebalance
```

## 10. Expected output

`ceph osd tree` lists the new OSDs `up` with a CRUSH weight equal to their size in TiB. After the flag is unset,
`ceph -s` shows misplaced objects falling to zero. Misplaced data keeps full redundancy; degraded data does not.

## 11. Validation

```bash
ceph pg stat
ceph osd df tree
ceph balancer status
ceph config dump | grep osd_mclock_max_capacity_iops
```

At first start each OSD measures its IOPS for mClock and rejects implausible results, keeping the default:

`Lab output (19.2.3)`

```text
OSD bench result of 21055.999357 IOPS is not within the threshold limit range of 50.000000 IOPS and 500.000000 IOPS
for osd.0. IOPS capacity is unchanged
```

If you see this on real disks, set the value by hand: [recovery tuning](recovery-backfill-tuning.md).

## 12. Rollback

Before `norebalance` is lifted, remove the new OSDs with [remove an OSD](../removal/remove-osd.md). Later the same page
applies, but data must drain first. Set the service `unmanaged: true` first, or the disks come straight back.

## 13. Escalation

Escalate when PGs stay `peering` or `activating` after the add. That often means the PG-per-OSD limit was hit or that a
new host cannot reach the cluster network; see [stuck PGs](../../runbooks/stuck-pgs.md).

## 14. Post-operation checks

Update the capacity plan and nearfull forecast. Check `ceph osd pool autoscale-status`: more OSDs can raise `pg_num`.

## 15. Official references

- [List Devices](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [Adding/Removing OSDs](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/)
- [Balancer Module](https://docs.ceph.com/en/umbrella/rados/operations/balancer/)
