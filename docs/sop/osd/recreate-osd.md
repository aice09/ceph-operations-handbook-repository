---
title: "Recreate an OSD"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Recreate an OSD

> **CRITICAL** — `ceph osd destroy` removes the OSD's cephx key and makes its data unreadable. Re-creating on a device
> that still holds good data throws that data away. Activate existing OSDs instead, whenever the data is intact.

## 1. Purpose

Bring an OSD back under its existing ID after its device was destroyed or replaced, or after the host operating system was
reinstalled and the OSD data must be re-attached.

## 2. Scope

Covers two cases: (a) a destroyed OSD ID needs a new device (manual path), and (b) an OSD host was reinstalled and the
OSD data is still on disk (activate). A failed disk that you are swapping is in
[replace a failed disk](replace-failed-disk.md), which covers the usual case. Removing an OSD for good is in
[remove an OSD](../removal/remove-osd.md).

## 3. Applicable versions

Squid 19.2.x, Tentacle 20.2.x and Umbrella 21.2.x. `ceph cephadm osd activate <host>` is documented in the cephadm OSD
service page; `ceph-volume lvm activate --all` is in the ceph-volume activate page.

## 4. Deployment method

cephadm for activation of an existing host (`ceph cephadm osd activate`), and the orchestrator for new OSDs. Package-based
clusters use `ceph-volume lvm activate` and `ceph-volume lvm create --osd-id`.

## 5. Prerequisites

- The OSD ID shows `destroyed` in `ceph osd tree` (case a), or the old OSD data is on disks that you can read (case b).
- Case a: the cluster is healthy enough that the destroyed OSD has no PG that depends on it alone.
- Case b: the host runs the same major release of `ceph-volume` or `cephadm` as the cluster.

## 6. Required privileges

`client.admin` from `cephadm shell`. Root on the OSD host for `ceph-volume`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Destroying an OSD whose data is still good | Medium | Avoidable backfill and possible PG loss | Decide the case first (section 2); activate when the data is intact |
| Zapping a device that holds another OSD | Low | Data loss on a live OSD | Use `ceph-volume lvm list` on the host before zap |
| Re-created OSD gets a new ID | Medium | CRUSH and config mismatch | Pass `--osd-id` on the manual path; check the spec on the orchestrator path |
| Key mismatch after destroy | Low | OSD does not start | Create with `ceph-volume`; do not copy keyrings by hand |

## 8. Pre-operation health checks

```bash
OSD_ID=12
ceph osd tree | grep -w "osd.$OSD_ID"
ceph osd safe-to-destroy $OSD_ID
ceph -s
ceph orch host ls
```

`ceph osd safe-to-destroy` is the gate for case a. It must succeed before you destroy anything.

## 9. Procedure

### Case a — Destroyed ID, new device

#### Step 1 — Confirm the ID is destroyed and safe

```bash
OSD_ID=12
ceph osd tree | grep -w "osd.$OSD_ID"      # status should read destroyed
ceph osd safe-to-destroy $OSD_ID
```

Illustrative output:

```text
ID  CLASS  WEIGHT  TYPE NAME       STATUS     REWEIGHT  PRI-AFF
12    hdd        0  osd.12        destroyed         0  1.00000
```

#### Step 2 — Create the OSD on the new device with the same ID

Orchestrator path: put the device in an OSD service spec, or let an existing spec match it. The orchestrator reuses the
destroyed ID. Preview first:

```bash
ceph orch apply -i /root/osd-spec.yml --dry-run
ceph orch apply -i /root/osd-spec.yml
```

Manual path (run on the host): zap the **new** device only, then create with the old ID. Zap is destructive for the device
it targets.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `ceph osd safe-to-destroy $OSD_ID` succeeded for this OSD.
> - [ ] The device is confirmed by serial number, and `ceph-volume lvm list` shows no live OSD on it.
> - [ ] Data-loss consequence accepted: zap erases everything on this device.

```bash
DEV=/dev/sdb
ceph-volume lvm zap $DEV
ceph-volume lvm create --bluestore --data $DEV --osd-id $OSD_ID
```

### Case b — Host reinstalled, data still on disk

Do **not** destroy or zap. Activate the existing OSDs.

cephadm host (run from a host with the admin keyring; see the cephadm operations page for SSH key setup):

```bash
ceph cephadm osd activate ceph-osd-01
```

This scans the disks on the host for existing OSDs and deploys missing daemons. Package-based host, on the host itself:

```bash
ceph-volume lvm activate --all
```

Illustrative output of `ceph osd tree` after activation:

```text
ID  CLASS  WEIGHT    TYPE NAME          STATUS  REWEIGHT  PRI-AFF
-3          10.91250      host ceph-osd-01
 4    hdd   10.91250          osd.4         up   1.00000  1.00000
 5    hdd   10.91250          osd.5         up   1.00000  1.00000
```

## 10. Expected output

The OSD returns to `up` and `in`, with its original ID and CRUSH position. For case a, backfill of the new OSD follows.

## 11. Validation

```bash
ceph osd tree | grep -w "osd.$OSD_ID"        # up, in
ceph orch ps --daemon-type osd | grep "osd.$OSD_ID"
ceph -s
```

For case b, check that every activated OSD is `up` before you close the change, because a missed device stays offline
until someone activates it.

## 12. Rollback

- Case a before zap: nothing has changed. Stop.
- Case a after zap and create: the data on the new device is the new OSD's. Roll back with
  [remove an OSD](../removal/remove-osd.md), which drains it first.
- Case b: activation can be undone by stopping the daemon (`ceph orch daemon stop osd.$OSD_ID`). The data is intact.

## 13. Escalation

The OSD stays `down` after activation, `ceph-volume` reports a missing key, or the destroyed ID is reused by another
device. Go to [OSD down](../../runbooks/osd-down.md), and stop before zapping anything else.

## 14. Post-operation checks

- `ceph osd metadata $OSD_ID` shows the expected device and `bluestore` object store.
- Record the change, the serial number of the new device and whether case a or case b was used.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/services/osd/>
- <https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/>
- <https://docs.ceph.com/en/umbrella/ceph-volume/lvm/activate/>
- <https://docs.ceph.com/en/umbrella/ceph-volume/lvm/zap/>
