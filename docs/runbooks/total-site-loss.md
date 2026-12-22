---
title: "Total site loss: recovery order"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (monitor backups: Umbrella 21.2.x only)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Total site loss: recovery order

> **STOP — CONFIRM**
>
> Promoting a second site, rebuilding monitor stores and re-creating PGs change which data is authoritative. Do not
> run any of them until every line is true and the incident commander has agreed:
>
> - [ ] The site is confirmed lost, not partitioned. A partition that heals restores the original cluster without a
>       promotion.
> - [ ] The surviving copies are listed with their last-sync times, and the RPO and RTO for each service are written down.
> - [ ] The owner of each service accepts the data that will be lost between the last copy and the failure.
> - [ ] Promotion of a second site is done once, in one direction, with the old site demoted or fenced.
> - [ ] Every destructive step in [mon store recovery](mon-store-recovery.md), [inactive PGs](inactive-pgs.md) and
>       [unfound objects](unfound-objects.md) has its own gate, and is run only through that page.

> **CRITICAL** — a total site loss is an incident with data-loss exposure. Two clusters that both accept writes after a
> promotion diverge, and merging them is manual and slow.

## Impact and data-loss risk

All monitors, OSDs and managers at the site are gone or unreachable. No client I/O is served from the site. The data
is still on disks elsewhere only if a second copy exists: a mirror, a multisite zone, a backup or an offsite snapshot.
Without one, the data is lost and recovery means re-creating it from application sources.

## Decision tree

```mermaid
flowchart TD
  A[Site unreachable] --> B{Partition or real loss}
  B -- partition --> C[Wait for the link. No promotion]
  B -- real loss --> D{Second copy exists}
  D -- no --> E[Restore from offsite backup into a new cluster]
  D -- yes --> F{Monitors can be rebuilt at the old site}
  F -- no --> G[Build a new cluster at the recovery site]
  G --> H[Promote the copies in dependency order]
  F -- yes --> I[Recover the old site]
  H --> J[Re-enable services in order]
  E --> J
  I --> J
  J --> K[Validation and postmortem]
```

## Diagnosis

Establish the facts before you act. Record the time, the sites that are reachable and the last successful sync of each
copy:

```bash
ceph -s                                  # from any surviving admin host, if one answers
ceph orch host ls
rbd mirror pool status POOL_NAME         # on the surviving site
radosgw-admin sync status                # on the surviving zone
ceph fs snapshot mirror daemon status    # on the surviving CephFS site
```

Save the output of each command in the incident record. Do not run a command on the lost site.

## Remediation

### Step 1 — Freeze and assign

Assign an incident commander and an owner per service. Stop automated jobs that write to the surviving copies (backups,
snapshot schedules) until the recovery plan is agreed.

### Step 2 — Restore power, network and time

Hosts at the recovery site need power, network, DNS and time synchronisation before Ceph can form a quorum. See the
[network troubleshooting](../networking/network-troubleshooting.md) page and [clock skew](clock-skew.md).

### Step 3 — Monitors and quorum

If the monitor hosts are back, follow [mon quorum loss](mon-quorum-loss.md). If not, the monitor store has to come from
a backup or be rebuilt:

- Umbrella 21.2.x: restore each monitor from its own monitor backup ([mon store recovery](mon-store-recovery.md), R1).
- Any release: rebuild the store from OSD copies if the OSDs survived ([mon store recovery](mon-store-recovery.md), R2).
- A new cluster built at the recovery site starts with new monitors. Its maps are not the old cluster's maps.

### Step 4 — Managers and hosts

Start managers and confirm the orchestrator sees every host. Re-add hosts with the installation SOPs
([add hosts and services](../sop/installation/add-hosts-and-services.md)) if cephadm has lost them.

### Step 5 — OSDs

Activate the OSDs on each recovered host. For cephadm hosts that were reinstalled:

```bash
ceph cephadm osd activate ceph-osd-01
```

Check `ceph osd tree`. Every OSD that holds data should be `up`. OSDs that cannot be activated stay `down`; see
[OSD down](osd-down.md).

### Step 6 — Placement groups

Work through the PG state in this order:

1. Inactive PGs: [inactive PGs](inactive-pgs.md). Start the OSDs they wait for before any destructive option.
2. Degraded PGs: [degraded recovery](degraded-recovery.md). Let recovery run.
3. Unfound objects: [unfound objects](unfound-objects.md). Only after the gate there.

### Step 7 — Data services

Bring services back in dependency order, and check each before the next:

1. RBD images: check each image opens and reads. Restore from the mirror or the export-diff chain if an image is not
   consistent ([DR planning](disaster-recovery-planning.md)).
2. CephFS: bring the MDS ranks up and check the filesystem as in [CephFS and MDS issues](cephfs-mds-issues.md).
3. RGW: start the gateways and check the zone as in [RGW issues](rgw-issues.md).
4. Clients: reconnect, check authentication ([auth failure](auth-failure.md)), and run a test write on each service.

### Step 8 — Promotion (incident commander decision)

If a second site must serve traffic while the first is down, promote it once. Use the promotion commands on the
[RBD mirroring](../storage/rbd/mirroring.md) and [multisite](../storage/rgw/multisite.md) pages, in one direction only.
Record the promoted site and the time. When the first site returns, demote it before any reverse replication starts.

## Validation

```bash
ceph -s                                  # quorum, managers, OSDs and PGs
ceph health detail                       # no new codes beyond those in the incident
ceph osd tree                            # data OSDs up
ceph pg stat                             # active+clean count rising to the total
```

Each service owner runs a read and a write test, and records the result. The recovery is complete only when each
service owner confirms it.

## Escalation

- Any gate in the STOP block cannot be met.
- The recovery needs a promotion, a monitor rebuild or a PG re-creation that the owners have not agreed.
- Recovery is taking longer than the RTO for any service.

Escalate to the executive owner. Plan the postmortem using the [postmortem template](../../templates/postmortem.md) and
the [incident report template](../../templates/incident-report.md).

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/>
- <https://docs.ceph.com/en/umbrella/cephfs/disaster-recovery/>
- <https://docs.ceph.com/en/umbrella/radosgw/multisite/>
- <https://docs.ceph.com/en/umbrella/cephadm/operations/>
