---
title: "ceph command cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# ceph command cheatsheet

OSDs, flags, pools, PGs and manager modules. Status commands are in [Health and status](health-status.md).

## Maintenance flags

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph osd set noout` | Down OSDs are not marked out, so no data moves | CAUTION | mon rw | all | Redundancy is not restored while it is set. Clear it after the work |
| `ceph osd set-group noout HOST` | The same for one host, OSD or class | CAUTION | mon rw | all | Prefer this to the global flag |
| `ceph osd set norebalance` | No balancing moves | CAUTION | mon rw | all | Degraded PGs still recover |
| `ceph osd set nobackfill`, `norecover` | Stops data movement | CAUTION | mon rw | all | Data stays at risk |
| `ceph osd set noscrub`, `nodeep-scrub` | Stops scrubs | CAUTION | mon rw | all | Late scrubs hide bit rot |
| `ceph osd set pause` | **Stops all client I/O** | CRITICAL | mon rw | all | Only for a planned shutdown |

```bash
HOST=ceph-osd-01
ceph osd set-group noout "$HOST"
ceph osd dump | grep flags
ceph osd unset-group noout "$HOST"
```

Lab output (19.2.3), for the global flag

```text
noout is set
noout is unset
```

## May I stop this daemon?

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph osd ok-to-stop ID…` | Tests whether PGs stay active | SAFE | mgr r | all | Tests this moment only. Repeat it for each batch |
| `ceph osd safe-to-destroy ID…` | Tests whether data is stored elsewhere | SAFE | mgr r | all | Not the same question as `ok-to-stop` |
| `ceph osd ok-to-upgrade BUCKET VERSION` | Finds OSDs in a CRUSH bucket that can be upgraded together | SAFE | mgr r | 20.2.6, 21 | Not in 19.2.8 |
| `ceph mon ok-to-stop NAME` | Tests whether quorum survives | SAFE | mon r | all | |
| `ceph mds ok-to-stop NAME` | Tests whether a standby can take over | SAFE | mon r | all | |

```bash
ceph osd ok-to-stop 0
ceph osd ok-to-stop 0 1
ceph osd safe-to-destroy 0
ceph mon ok-to-stop lab1
```

Lab output (19.2.3), shortened

```text
{"ok_to_stop":true,"osds":[0],"num_ok_pgs":244,"num_not_ok_pgs":0,…}
{"ok_to_stop":false,"osds":[0,1],"num_ok_pgs":0,"num_not_ok_pgs":244,…}
Error EBUSY: OSD(s) 0 have 244 pgs currently mapped to them.
Error EBUSY: not enough monitors would be available () after stopping mons [lab1]
```

The command returns a non-zero exit code when the answer is no, so a script can use it directly.

## OSD state

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph osd tree down` | Down OSDs with their host | SAFE | mon r | all | |
| `ceph osd find ID` | Host and address of an OSD | SAFE | mon r | all | |
| `ceph osd metadata ID` | Devices, versions, network, kernel | SAFE | mon r | all | |
| `ceph osd out ID`, `in ID` | Moves data away, or back | CAUTION | mon rw | all | Starts recovery. Check the free space first |
| `ceph osd reweight ID 0.9` | Temporary correction, 0 to 1 | CAUTION | mon rw | all | Lost when the OSD goes out and in. Prefer the balancer |
| `ceph osd down ID` | Marks it down. A running OSD returns by itself | CAUTION | mon rw | all | Causes peering |
| `ceph osd destroy ID --yes-i-really-mean-it` | Removes the key, keeps the ID for a new disk | CRITICAL | mon rw, auth | all | The data on this OSD is not readable any more |
| `ceph osd purge ID --yes-i-really-mean-it` | Removes ID, key and CRUSH entry | CRITICAL | mon rw, auth | all | Starts more data movement than `destroy` |
| `ceph osd lost ID --yes-i-really-mean-it` | Declares that the copies are gone for good | CRITICAL | mon rw | all | **Loses the newest writes.** Only from a runbook, when the disk is proved dead |

```bash
OSD_ID=0
ceph osd find "$OSD_ID"
ceph osd metadata "$OSD_ID" | grep -E '"(hostname|devices|device_ids|ceph_version_short)"'
ceph osd tree
```

Lab output (19.2.3)

```text
ID  CLASS  WEIGHT   TYPE NAME      STATUS  REWEIGHT  PRI-AFF
-1         0.02939  root default
-3         0.02939      host vm
 0    hdd  0.00980          osd.0      up   1.00000  1.00000
 1    hdd  0.00980          osd.1      up   1.00000  1.00000
 2    hdd  0.00980          osd.2      up   1.00000  1.00000
```

> **STOP — CONFIRM**
> Run `destroy` or `purge` only after `ceph osd safe-to-destroy` said yes for the same ID. With cephadm, use `ceph orch osd rm`. See [Replace a disk](../sop/osd/replace-disk.md).

```bash
OSD_ID=12
ceph osd safe-to-destroy "$OSD_ID" && ceph osd destroy "$OSD_ID" --yes-i-really-mean-it
```

## Pools

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph osd pool ls detail` | Size, PGs, rule, flags | SAFE | mon r | all | |
| `ceph osd pool create NAME` | New replicated pool | CAUTION | mon rw | all | Set the application right after |
| `ceph osd pool application enable POOL APP` | `rbd`, `cephfs`, `rgw` or your own | CAUTION | mon rw | all | Without it: `POOL_APP_NOT_ENABLED` |
| `ceph osd pool get POOL all` | All settings | SAFE | mon r | all | |
| `ceph osd pool set POOL size 3` | Number of copies | CAUTION | mon rw | all | A lower number deletes copies |
| `ceph osd pool set POOL min_size 2` | Copies needed for I/O | CAUTION | mon rw | all | **Never 1.** One more failure then loses writes |
| `ceph osd pool autoscale-status` | Current and planned PG count | SAFE | mgr r | all | |
| `ceph osd pool set-quota POOL max_bytes N` | Limit. 0 removes it | CAUTION | mon rw | all | Writes fail at the limit |
| `ceph osd pool rename A B` | New name | CAUTION | mon rw | all | Client keys that name the pool stop working |
| `ceph osd pool availability-status` | Availability score by pool | SAFE | mon r | 20+ | |
| `ceph osd pool delete P P --yes-i-really-really-mean-it` | Deletes all data of the pool | CRITICAL | mon rw | all | No undo. Needs `mon_allow_pool_delete=true` |

```bash
POOL=vms
ceph osd pool create "$POOL"
ceph osd pool application enable "$POOL" rbd
ceph osd pool get "$POOL" all
ceph osd pool autoscale-status
```

Lab output (19.2.3), first lines of `get all`

```text
size: 3
min_size: 2
pg_num: 32
pgp_num: 32
crush_rule: replicated_rule
```

If a new pool would give the OSDs too many PGs, the monitor refuses it:

Lab output (19.2.3)

```text
Error ERANGE:  pg_num 32 size 3 for this pool would result in 276 cumulative PGs per OSD (828 total PG replicas on 3 'in' root OSDs by crush rule) which exceeds the mon_max_pg_per_osd value of 250
```

The limit is 500 by default in Umbrella.

## Placement groups

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph osd map POOL OBJECT` | PG and OSDs of an object | SAFE | mon r | all | Works for objects that do not exist |
| `ceph pg ls-by-osd ID`, `ls-by-pool POOL` | PGs of an OSD or pool | SAFE | mgr r | all | |
| `ceph pg deep-scrub PGID` | Compares all copies now | CAUTION | mgr rw | all | Adds load. Queued, not immediate |
| `ceph pg repair PGID` | Repairs an inconsistent PG | CRITICAL | mgr rw | all | Read `rados list-inconsistent-obj` first |
| `ceph pg repeer PGID` | Restarts peering | CAUTION | mon rw | all | Short interruption of this PG |
| `ceph pg force-recovery PGID` | Recovers it first | CAUTION | mgr rw | all | `ceph pg cancel-force-recovery` undoes it |
| `ceph pg PGID mark_unfound_lost revert` | Gives up on unfound objects | CRITICAL | osd rwx | all | Returns to an older version or forgets the object. Data loss |

```bash
ceph osd map raw o1
ceph pg ls-by-pool vms | head -5
```

Lab output (19.2.3)

```text
osdmap e121 pool 'raw' (8) object 'o1' -> pg 8.cf0d001e (8.1e) -> up ([1,0,2], p1) acting ([1,0,2], p1)
```

## Managers, balancer and blocklist

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph mgr module ls` | Modules and their state | SAFE | mon r | all | |
| `ceph mgr module enable NAME` | Starts a module | CAUTION | mon rw | all | |
| `ceph mgr fail` | Moves to a standby | CAUTION | mon rw | all | Dashboard and orchestrator pause for seconds. Client I/O continues |
| `ceph balancer status` | Mode and last result | SAFE | mgr r | all | |
| `ceph balancer off` | Stops automatic balancing | CAUTION | mgr rw | all | Turn it on again |
| `ceph osd blocklist ls` | Fenced clients | SAFE | mon r | all | |
| `ceph osd blocklist rm ADDRESS` | Lets a client return | CRITICAL | mon rw | all | Can corrupt an image if the old client still holds writes |

```bash
ceph mgr module ls | head -20
ceph balancer status
```

Lab output (19.2.3)

```json
{
    "active": true,
    "last_optimize_duration": "0:00:00.001455",
    "last_optimize_started": "Tue Dec 22 18:08:19 2026",
    "mode": "upmap",
    "no_optimization_needed": true,
    "optimize_result": "Unable to find further optimization, or pool(s) pg_num is decreasing, or distribution is already perfect",
    "plans": []
}
```

## Related pages

- [Pools](../storage/rados/pools.md), [Placement groups](../storage/rados/placement-groups.md)
- [OSD down runbook](../runbooks/osd-down.md)
- <https://docs.ceph.com/en/umbrella/man/8/ceph/>
- <https://docs.ceph.com/en/umbrella/rados/operations/control/>
