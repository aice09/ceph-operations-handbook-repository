# Maintenance plan: TITLE

| Field | Value |
|---|---|
| Change request | CHG-YYYY-NNN |
| Cluster, FSID | |
| Window | |
| Operator / second operator | |
| Communication channel | |

## Scope

Hosts, daemons, OSD IDs and failure domains touched, in order.

| Order | Host / failure domain | Daemons | OSD IDs |
|---|---|---|---|
| 1 | | | |

## Before the window

- [ ] Change request approved
- [ ] Users notified (time sent):
- [ ] Packages / images / firmware staged on every host
- [ ] `ceph config dump`, `ceph osd dump`, `ceph orch ls --export` saved

## Per failure domain (repeat)

- [ ] `scripts/pre-maintenance-check.sh --host HOST` returns GO
- [ ] Flags set, scoped as narrowly as possible (record exactly which):
- [ ] Work done:
- [ ] Daemons back, `scripts/post-maintenance-check.sh --wait 1800` returns 0
- [ ] Time taken, anything unexpected:

Stop and escalate if PGs go inactive, a monitor leaves quorum, or recovery has not finished within the agreed time.

## After the window

- [ ] All flags cleared (`ceph osd dump | grep flags`, `ceph health detail` for `OSD_FLAGS`)
- [ ] `scripts/cluster-health.sh` shows no new warnings
- [ ] Client checks done by application owners
- [ ] Change request closed with the evidence attached
