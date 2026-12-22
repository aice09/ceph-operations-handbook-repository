---
title: "Remove an RBD pool"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Remove an RBD pool

> **CRITICAL** — permanently deletes every image, snapshot and trash entry in a pool.

## 1. Purpose

Delete an RBD pool after proving that nothing uses it.

## 2. Scope

Whole pools. The gates in this page apply to every pool type. For single images use the RBD trash:
[trash, export and import](../../storage/rbd/trash-export-import.md).

## 3. Applicable versions

All.

## 4. Deployment method

Any.

## 5. Prerequisites

- Images that are still needed are migrated or exported, and the copy has been read back.
- Consumers are identified: libvirt, OpenStack Cinder/Glance/Nova, Proxmox, Kubernetes StorageClasses, iSCSI and NVMe-oF gateways.

## 6. Required privileges

`client.admin`.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| An image is still in use | Medium | Guest I/O errors and corruption inside guests | Check watchers on every image |
| Clones in other pools depend on a parent here | Medium | Clones become unreadable | List children of every snapshot; flatten |
| Pool is the data pool of images in another pool | Medium | Those images lose their data | Check `data_pool` in `rbd info` of every image |
| Deletion gate left open | Medium | The next typo deletes a pool | Close it in the same step |

Ceph protects you from none of the first three. In the lab, a pool with a protected snapshot and a live clone was
deleted without a word.

## 8. Pre-operation health checks

Pass the [pre-removal gate](README.md#pre-removal-gate) first.

```bash
POOL=vms-old
ceph osd pool ls detail | grep "'$POOL'"
ceph osd pool application get "$POOL"
rbd ls -l "$POOL"
rbd namespace ls "$POOL"
rbd trash ls --all "$POOL"
rbd mirror pool info "$POOL"
ceph osd pool stats "$POOL"
```

Watchers and children for every image:

```bash
POOL=vms-old
for IMG in $(rbd ls "$POOL"); do
  echo "== $IMG"
  rbd status "$POOL/$IMG"
  rbd children --all "$POOL/$IMG"
done
```

`rbd ls` shows only the default namespace; repeat with `--namespace` for the others. `Watchers: none` is a snapshot in
time: a stopped VM has no watcher but still needs its disk.

## 9. Procedure

### Step 1 — Migrate and disconnect

Move or export images, flatten clones that live in other pools, delete the StorageClasses, remove the pool from
OpenStack or libvirt, and disable mirroring.

### Step 2 — Waiting time

Rename the pool. Unknown consumers fail visibly, and renaming back restores them:

```bash
POOL=vms-old
ceph osd pool rename "$POOL" "$POOL-to-delete"
```

Know what this does to a forgotten client. If its CephX caps name the pool (`pool=vms-old`, `profile rbd pool=vms-old`),
it loses access **at once, also for open images**: in the lab the next write failed with `RADOS permission error`. A
client with unrestricted caps keeps its open images working, so check `ceph osd pool stats` as well. Rename only in a
window in which such an error is acceptable. Wait for the agreed time.

### Step 3 — Delete

<a id="the-three-gates"></a>
There are three gates: `mon_allow_pool_delete`, the pool's `nodelete` flag, and the name given twice with the long flag.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The name and pool ID match the change record.
> - [ ] No image has a watcher, and `ceph osd pool stats` shows no client I/O.
> - [ ] No clone in another pool has a parent here, and no other image uses this pool as `data_pool`.
> - [ ] A restore was tested, or the data owner signed for the loss.

```bash
POOL=vms-old-to-delete
ceph osd pool get "$POOL" nodelete
ceph osd pool set "$POOL" nodelete false
ceph config set mon mon_allow_pool_delete true
ceph osd pool rm "$POOL" "$POOL" --yes-i-really-really-mean-it
ceph config rm mon mon_allow_pool_delete
```

If deletion is still refused although `ceph config get mon mon_allow_pool_delete` says `true`, a MON has the option in
its local `ceph.conf`, which wins over the configuration database. `ceph config show` reports the value really in use:

```bash
ceph config show mon.ceph-mon-01 mon_allow_pool_delete
```

Remove the line from that file and restart that MON.

### Step 4 — Clean up

```bash
ceph auth rm client.vms-old
ceph osd crush rule ls
ceph osd erasure-code-profile ls
```

## 10. Expected output

Lab output (19.2.3), one refusal per gate, then success:

```text
$ ceph osd pool rm rbdpool
Error EPERM: WARNING: this will *PERMANENTLY DESTROY* all data stored in pool rbdpool.  If you are *ABSOLUTELY CERTAIN* that is what you want, pass the pool name *twice*, followed by --yes-i-really-really-mean-it.
$ ceph osd pool rm rbdpool rbdpool --yes-i-really-really-mean-it
Error EPERM: pool deletion is disabled; you must first set the mon_allow_pool_delete config option to true before you can destroy a pool
$ ceph osd pool rm rbdpool rbdpool --yes-i-really-really-mean-it
Error EPERM: pool deletion is disabled; you must unset nodelete flag for the pool first
$ ceph osd pool rm rbdpool rbdpool --yes-i-really-really-mean-it
pool 'rbdpool' removed
```

## 11. Validation

```bash
ceph osd pool ls
ceph config show mon.ceph-mon-01 mon_allow_pool_delete
ceph df
ceph pg stat
```

## 12. Rollback

Before step 3: rename the pool back. After step 3 there is none; restore from backup or a mirror. If it was the wrong
pool, go to [accidental pool deletion](../../runbooks/accidental-pool-deletion.md) **at once**.

## 13. Escalation

A watcher that you cannot identify is a reason to stop. `rbd status` prints its address; find the host first.

## 14. Post-operation checks

- The gate reads `false` on every MON.
- Set `nodelete` on the pools that must never be deleted: `ceph osd pool set POOL nodelete true`.
- Capacity returns gradually, as OSDs remove the PGs in the background.

## 15. Official references

- [Pools: deleting a pool](https://docs.ceph.com/en/umbrella/rados/operations/pools/)
- [RBD snapshots and cloning](https://docs.ceph.com/en/umbrella/rbd/rbd-snapshot/)
- [rbd(8)](https://docs.ceph.com/en/umbrella/man/8/rbd/)
