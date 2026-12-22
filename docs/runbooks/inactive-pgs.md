---
title: "Inactive PGs (PG_AVAILABILITY, peering, stale)"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Inactive PGs (PG_AVAILABILITY, peering, stale)

> **STOP — CONFIRM**
>
> The last two remediation steps are destructive. Do not run `ceph osd lost` or `ceph osd force-create-pg` until every
> line is true and a second operator has agreed:
>
> - [ ] Every OSD that the PG's `peering_blocked_by` or `down_osds_we_would_probe` lists has been tried: started on its
>       host, its log read, its device checked.
> - [ ] The OSD's host is reachable and its disk is confirmed gone (for `osd lost`), or the PG is confirmed to have no
>       data worth keeping (for `force-create-pg`).
> - [ ] The owners of the pools using the PG have accepted that writes or objects may be lost.
> - [ ] A copy of `ceph tell <pgid> query` output and `ceph osd tree` is saved for the post-incident review.

> **CRITICAL** — an inactive PG blocks every client I/O to its objects. The fix is almost always to bring an OSD back.
> Marking an OSD lost or re-creating a PG can make data loss permanent.

## Impact and data-loss risk

`PG_AVAILABILITY` means that one or more PGs cannot serve reads or writes. Clients using those objects block: RBD images
hang, CephFS directories stall, RGW requests time out. The PG is still holding data; in most cases it is waiting for an
OSD that is down or for peering to finish.

Two actions can lose data permanently:

- `ceph osd lost <id>` tells the cluster the OSD will never return. Writes that existed only on that OSD are lost.
- `ceph osd force-create-pg <pgid>` creates an empty PG. Every object that the PG held is gone.

## Decision tree

```mermaid
flowchart TD
  A[PG_AVAILABILITY or inactive PG] --> B[Query the PG]
  B --> C{peering_blocked_by lists a down OSD}
  C -- yes --> D[Start the OSD and check its host]
  D --> E{OSD comes up}
  E -- yes --> V[Validation]
  E -- no --> F{Disk is readable}
  F -- yes --> G[Read the OSD log and fix the fault]
  G --> V
  F -- no --> H[Disk gone: confirm no other copy]
  H --> I{Other copy exists on another OSD}
  I -- yes --> J[Wait for peering or mark the lost OSD only after review]
  I -- no --> K[Data loss accepted by owners: osd lost]
  C -- no --> L{State is stale}
  L -- yes --> M[Primary OSD is down. Start it or find the last acting set]
  L -- no --> N[Peering stuck. Check clock and network]
  K --> V
  J --> V
  N --> V
```

## Diagnosis

```bash
PGID=2.4
ceph health detail
ceph pg dump_stuck inactive
ceph pg dump_stuck stale
ceph tell $PGID query
ceph osd tree down
```

In `ceph tell $PGID query`, look at the `recovery_state` section:

- `peering_blocked_by` lists OSDs whose absence blocks peering, with a `comment` that says what unblocks them.
- `down_osds_we_would_probe` lists the down OSDs that the PG needs to check.
- `blocked` gives the reason in words.

Illustrative output (abridged):

```json
{
  "state": "down+peering",
  "recovery_state": [
    {
      "name": "Started/Primary/Peering",
      "blocked": "peering is blocked due to down osds",
      "down_osds_we_would_probe": [1],
      "peering_blocked_by": [
        {"osd": 1, "current_lost_at": 0, "comment": "starting or marking this osd lost may let us proceed"}
      ]
    }
  ]
}
```

If the state is `stale`, the primary OSD stopped reporting. Find the last acting set in `ceph health detail` and check
those OSDs first.

Check the OSDs named in the output:

```bash
OSD_ID=1
ceph osd find osd.$OSD_ID
ceph orch ps --daemon-type osd | grep "osd.$OSD_ID "
cephadm logs --name osd.$OSD_ID
dmesg -T | tail -n 100
```

## Remediation

### R1 — Bring the blocking OSD back (non-destructive)

```bash
ceph orch daemon start osd.$OSD_ID
```

Package-based: `systemctl start ceph-osd@$OSD_ID`.

If the daemon does not start, read its log. Typical causes are a missing device, a bad superblock or a key problem. Fix
the cause; do not wipe.

### R2 — Put the PG on a path to peering without destruction

If the OSD cannot be started and its disk is readable, copy the PG to a healthy OSD only with the storage owner's approval
(`ceph-objectstore-tool` export and import). This is advanced. The operations and their effects are in the
`ceph-objectstore-tool` man page; `export-remove` and `remove` delete the PG copy from the source OSD. Do not run it from
this runbook without review.

### R3 — The OSD is gone: `osd lost` (destructive)

Use only when the gate above is complete and the disk is confirmed gone. `ceph osd lost` says the cluster cannot count on
the OSD's copies, and recovery continues with whatever remains.

```bash
OSD_ID=1
ceph osd lost $OSD_ID --yes-i-really-mean-it
ceph tell $PGID query
```

Consequence: writes that were only on this OSD are lost. Objects can show as `unfound` next; continue in
[unfound objects](unfound-objects.md).

### R4 — The PG has no data worth keeping: `force-create-pg` (destructive)

Use only when R1 to R3 are not possible, the pool owners agree that the PG's content is not needed, and the pool will be
restored from backup or re-populated.

```bash
ceph osd force-create-pg $PGID
```

Consequence: the PG is created empty. Every object in it is lost. Clients that expected those objects receive "not
found", not stale data.

## Validation

```bash
ceph tell $PGID query | grep '"state"'        # active+... (not down, stale or peering)
ceph pg dump_stuck inactive                 # no PG listed
ceph health detail | grep PG_AVAILABILITY   # no output
ceph -s                                     # active+clean once recovery ends
```

Writes to the affected pool should succeed from a test client. Use a throwaway object, not production data.

## Escalation

Escalate immediately to the storage owner and the incident commander when:

- any PG stays inactive past the threshold the owner agreed, with clients blocked,
- R3 or R4 is considered,
- the blocking OSD's disk is in doubt, or more than one OSD in the same failure domain is down.

Follow the [incident and postmortem templates](../../templates/incident-report.md) once clients are restored.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-pg/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/pg-states/>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-osd/>
