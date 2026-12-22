---
title: "MDS maintenance"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# MDS maintenance

> **CAUTION** — fails CephFS metadata over to a standby. Clients see a pause of seconds, or longer with a large cache.

## 1. Purpose

Restart MDS daemons, or take a file system offline on purpose, with the shortest possible metadata stall.

## 2. Scope

Healthy MDSs. A failed or damaged MDS: [MDS failure](../../runbooks/mds-failure.md). Upgrades with several active ranks:
[package-based upgrade](../upgrades/package-based-upgrade.md); cephadm handles the ranks itself.

## 3. Applicable versions

All. `ceph mds fail` and `ceph fs fail` ask for `--yes-i-really-mean-it` when the MDS has `MDS_TRIM` or
`MDS_CACHE_OVERSIZED`. Treat that as a stop sign: replay will take long. Reduce the load and let it trim first.

## 4. Deployment method

Orchestrator commands for cephadm; the package-based unit is `ceph-mds@HOST`.

## 5. Prerequisites

At least one standby that is allowed to serve this file system. For fast failover, a standby-replay daemon.

## 6. Required privileges

`client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Long replay | Medium with many open files | Metadata operations hang | Quiet period; check journal warnings |
| No standby takes over | Low | CephFS is offline | `ceph mds ok-to-stop`; check `mds_join_fs` |
| Old clients do not reconnect | Low | They are evicted and blocklisted; a remount is needed | Watch the session count before and after |

## 8. Pre-operation health checks

Pass every line of the [maintenance gate](README.md#maintenance-gate). `HEALTH_OK` alone is not enough.

```bash
FS=cephfs
MDS=cephfs.ceph-mon-01.abcdef
ceph fs status "$FS"
ceph mds ok-to-stop "$MDS"
ceph health detail | grep -E 'MDS|FS_' || echo "no MDS warnings"
ceph tell "mds.$FS:0" session ls | grep -c '"entity"'
```

## 9. Procedure

### Restart all MDS daemons, one by one

1. Standbys first:

   ```bash
   STANDBY=cephfs.ceph-mon-02.ghijkl
   ceph orch daemon restart "mds.$STANDBY"
   ```

2. Then each active rank. The failed daemon restarts itself and returns as a standby:

   ```bash
   FS=cephfs
   ceph mds ok-to-stop cephfs.ceph-mon-01.abcdef
   ceph mds fail "$FS:0"
   ceph fs status "$FS"
   ```

3. Wait until the rank is `active` and a standby is listed before you touch the next rank.

### Take one file system offline on purpose

```bash
FS=cephfs
ceph fs set "$FS" down true
ceph fs status "$FS"
```

This flushes the journal and stops all ranks. Unmount clients first, otherwise they hang. Bring it back:

```bash
FS=cephfs
ceph fs set "$FS" down false
ceph fs status "$FS"
```

`max_mds` returns to its former value. Wait until the ranks are really gone before you reverse the command.

| Command | Journal | Speed | Use for |
|---|---|---|---|
| `ceph fs set FS down true` | Flushed | Seconds to minutes | Planned work |
| `ceph fs fail FS` | Replayed at the next start | At once | Emergencies, deletion. Undo with `ceph fs set FS joinable true` |

## 10. Expected output

Lab output (19.2.3). The standby `a` takes rank 0, and `b` becomes standby:

```text
$ ceph mds fail lab:0
failed mds gid 4184
$ ceph fs status lab
RANK  STATE   MDS     ACTIVITY     DNS    INOS   DIRS   CAPS
 0    active   a   Reqs:    0 /s    10     13     12      0
STANDBY MDS
     b
```

`down true` goes through `stopping`. An empty test file system took about 20 seconds:

```text
RANK   STATE    MDS  ACTIVITY   DNS    INOS   DIRS   CAPS
 0    stopping   a               10     13     12      0
```

While a file system is `down`, `ceph health` does **not** complain. In the lab only the `noout` warning was shown. With
`fs fail` it is `HEALTH_ERR` (`MDS_ALL_DOWN`).

## 11. Validation

```bash
FS=cephfs
ceph fs status "$FS"
ceph tell "mds.$FS:0" session ls | grep -c '"entity"'
ceph health detail
ceph osd blocklist ls
```

The session count matches the count before the work, and a client can create and delete a file.

## 12. Rollback

`ceph fs set FS down false` or `ceph fs set FS joinable true`. A failover needs no rollback.

## 13. Escalation

A rank in `replay`, `resolve`, `reconnect` or `rejoin` for many minutes, or `damaged`: go to
[MDS failure](../../runbooks/mds-failure.md). Do not restart it again; each restart begins the replay from the start.

## 14. Post-operation checks

Look for `MDS_CLIENT_LATE_RELEASE`, `MDS_SLOW_METADATA_IO` and hung mounts during the next hour.

## 15. Official references

- [CephFS administration](https://docs.ceph.com/en/umbrella/cephfs/administration/)
- [Standby daemons](https://docs.ceph.com/en/umbrella/cephfs/standby/)
- [CephFS health messages](https://docs.ceph.com/en/umbrella/cephfs/health-messages/)
- [Client eviction](https://docs.ceph.com/en/umbrella/cephfs/eviction/)
