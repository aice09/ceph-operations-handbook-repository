---
title: "Remove an MDS"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Remove an MDS

> **CAUTION** — reduces the number of MDS daemons. Removing an active one causes a short metadata stall; removing too many takes CephFS offline.

## 1. Purpose

Remove a metadata server while its file system stays served.

## 2. Scope

MDS daemons only. Deleting the file system is in [remove-cephfs](remove-cephfs.md). Removing an MDS never deletes file
data: all metadata lives in the metadata pool.

## 3. Applicable versions

All. `ceph mds fail` takes an optional `--yes-i-really-mean-it` flag (`src/mon/MonCommands.h`). Do not pass it to get past
a health warning; a replay after a large-cache warning can take very long.

> **UNVERIFIED** — some guidance says the flag is required while `MDS_TRIM` or `MDS_CACHE_OVERSIZED` is raised. Those
> health names were not found in the 21.2.2 MDS source. Check `ceph health detail` on the cluster first.

## 4. Deployment method

Path A for cephadm, Path B for package-based clusters.

## 5. Prerequisites

MDS daemons needed = `max_mds` + `standby_count_wanted`, per file system. Standbys can be shared unless `mds_join_fs`
ties them.

## 6. Required privileges

`client.admin`; root on the host for Path B.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| No MDS for a rank | Low with `ok-to-stop` | CephFS I/O hangs | Reduce `max_mds` first or keep a standby |
| Slow journal replay on failover | Medium with big caches | Metadata stall for seconds to minutes | Fail over in a quiet period; check `MDS_TRIM` |
| Lost standby | Medium | `MDS_INSUFFICIENT_STANDBY`, next failure is an outage | Keep one standby per file system |

## 8. Pre-operation health checks

Run the [pre-maintenance check](../../../scripts/pre-maintenance-check.sh) first, and record the MDS names and `max_mds` before you start.

```bash
FS=cephfs
MDS=cephfs.ceph-mon-03.abcdef
ceph fs status "$FS"
ceph fs get "$FS" | grep -E 'max_mds|standby_count_wanted'
ceph mds ok-to-stop "$MDS"
ceph health detail | grep -E 'MDS|FS_' || echo "no MDS warnings"
```

## 9. Procedure

### Step 1 — Shrink the active ranks, if you remove more than spare standbys

```bash
FS=cephfs
ceph fs set "$FS" max_mds 1
ceph fs status "$FS"
```

Extra ranks go through `stopping` and hand their metadata to rank 0. Wait until only the wanted ranks are listed.

### Step 2 — Fail over, if the daemon is active

```bash
MDS=cephfs.ceph-mon-03.abcdef
ceph mds fail "$MDS"
```

### Step 3 — Remove

Path A, cephadm. Change the placement of the service:

```bash
FS=cephfs
ceph orch ls mds --export > mds-spec-before.yaml
ceph orch apply mds "$FS" --placement="ceph-mon-01,ceph-mon-02"
```

Path B, package-based, on the MDS host:

```bash
systemctl disable --now "ceph-mds@$(hostname -s)"
```

Then from an admin host:

```bash
MDS=ceph-mon-03
ceph auth rm "mds.$MDS"
```

Remove `/var/lib/ceph/mds/ceph-NAME` on the old host. It holds only a keyring.

## 10. Expected output

Lab output (19.2.3), one active MDS (`b`) and one standby (`a`):

```text
$ ceph mds ok-to-stop a
should be safe to stop [a]
$ ceph mds ok-to-stop a b
Error EBUSY: insufficent standby MDS daemons to stop active gids 4184 and/or standby gids 4131
$ ceph mds fail lab:0
failed mds gid 4184
$ ceph fs status lab
RANK  STATE   MDS     ACTIVITY     DNS    INOS   DIRS   CAPS
 0    active   a   Reqs:    0 /s    10     13     12      0
```

`ok-to-stop` may pass for the last standby. It checks availability now, not tolerance for the next failure.

## 11. Validation

```bash
FS=cephfs
ceph fs status "$FS"
ceph health detail
ceph orch ps --daemon-type mds
```

All ranks are `active`, there is a standby, and a test client can create, list and delete a file.

## 12. Rollback

Re-apply the saved spec, or start the daemon again (Path B: restore its key first). Set `max_mds` back to the old value.

## 13. Escalation

A rank that stays in `replay`, `resolve` or `rejoin`, or any `damaged` rank: stop and go to
[CephFS and MDS issues](../../runbooks/cephfs-mds-issues.md). Do not restart the MDS repeatedly.

## 14. Post-operation checks

Check client sessions (`ceph tell mds.cephfs:0 session ls`) and MDS cache use on the remaining daemons.

## 15. Official references

- [Deploying metadata servers](https://docs.ceph.com/en/umbrella/cephfs/add-remove-mds/)
- [Multiple active MDS daemons](https://docs.ceph.com/en/umbrella/cephfs/multimds/)
- [CephFS administration](https://docs.ceph.com/en/umbrella/cephfs/administration/)
- [cephadm MDS service](https://docs.ceph.com/en/umbrella/cephadm/services/mds/)
