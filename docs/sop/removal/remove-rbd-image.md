---
title: "Remove an RBD image"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Remove an RBD image

> **CRITICAL** — `rbd rm` deletes every data block of the image at once. Its only safety net is the refusal when the
> image still has snapshots. Moving the image to the trash with `rbd trash mv` is the recoverable path and should be
> used unless the data must be gone now.

## 1. Purpose

Retire a block device image, or move it to the trash so that it can still be restored for a while.

## 2. Scope

This page covers a single image: its snapshots, clones and the image itself. It does not cover:

- removing a whole pool: [remove a pool](remove-pool.md);
- Kubernetes PersistentVolumes backed by RBD: those are removed through the CSI driver. See
  [ceph-csi removal](../../kubernetes/ceph-csi/removal.md). Deleting the image under a live PV breaks the workload.
- images in a mirrored pool: a deletion on the primary is replicated to the secondary. Check [mirroring](../../storage/rbd/mirroring.md).

## 3. Applicable versions

Verified against Umbrella 21.2.2 documentation: `doc/man/8/rbd.rst` (`rm`, `snap ls`, `snap purge`, `snap unprotect`,
`children`, `status`, `trash mv` with `--expires-at`, `trash ls`, `trash restore`, `trash rm` with `--force`, `device unmap`)
and `doc/rbd/rados-rbd-cmds.rst`.

> **UNVERIFIED** — the `rbd` CLI is checked against the documentation, not against the `src/tools/rbd` source, which is
> not in the checked tree. Confirm the commands with `rbd help <command>` on the target release.

## 4. Deployment method

Any. Run `rbd` from a host with the client keyring for the pool.

## 5. Prerequisites

- The image name is read from `rbd ls` and its status is read with `rbd status` (watchers and clients).
- No client has the image mapped or open. `rbd status` lists the watchers; a mapped kernel device shows on the client.
- The image has no clones (`rbd children`). A clone depends on its parent snapshot.
- The owner of the image confirmed the deletion, or a backup exists and was restored in a test.

## 6. Required privileges

A client key with `rwx` on the pool, for example the one the workload uses for administration. Do not use `client.admin` for
routine image operations.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A client still uses the image | Medium | I/O errors or corruption on the client | Check watchers; unmap on every host |
| A clone depends on a snapshot | Medium | Clone breaks | Check `rbd children` for every snapshot |
| Wrong image name | Medium | Loss of an unrelated image | Copy the name from `rbd ls`; read the status before the command |
| `rbd rm` used where trash would do | Medium | Permanent loss | Use `rbd trash mv` unless the data must be deleted now |
| Image is a CSI volume | Low | Application outage | Remove through Kubernetes only |

## 8. Pre-operation health checks

```bash
POOL=rbd-images
IMAGE=old-volume
rbd ls "$POOL"
rbd status "$POOL/$IMAGE"
rbd snap ls "$POOL/$IMAGE"
for SNAP in $(rbd snap ls "$POOL/$IMAGE" --format json | jq -r '.[].name'); do
  rbd children "$POOL/$IMAGE@$SNAP"
done
rbd info "$POOL/$IMAGE"
```

`rbd status` must show no watchers. The loop prints nothing when no snapshot has a clone. Errors are not hidden: a command
that fails stops the check.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The pool and image names were read from `rbd ls` and typed by the operator who runs the command.
> - [ ] `rbd status` shows no watchers, and every host that mapped the image has unmapped it.
> - [ ] `rbd children` shows no clone for any snapshot, or the clones are removed or flattened by their owner first.
> - [ ] The image owner approved the removal in writing, and the choice of trash or direct removal is recorded.
> - [ ] A backup is confirmed and restorable, if the data is not reproducible.
> - [ ] For a mirrored pool, the primary and secondary owners agreed to the deletion.
> - [ ] The image is not a Kubernetes PersistentVolume.
> - [ ] The rollback is understood: a trashed image can be restored until its deferment time; a removed one cannot.

### Step 1 — Unmap on every host

```bash
POOL=rbd-images
IMAGE=old-volume
rbd device list
rbd device unmap "$POOL/$IMAGE"
```

Run the unmap on each host that shows the image in `rbd device list`. Do not unmap a device a workload is still writing to.

### Step 2 — Remove snapshots (needed only for the direct and the trash-removal paths)

`rbd trash mv` accepts an image that has snapshots or clones. `rbd rm` and `rbd trash rm` do not. So this step is
skipped for step 3a, and run before step 3b or before step 4.

```bash
POOL=rbd-images
IMAGE=old-volume
SNAP=snap1
rbd snap ls "$POOL/$IMAGE"
rbd snap unprotect "$POOL/$IMAGE@$SNAP"
rbd snap purge "$POOL/$IMAGE"
```

`snap purge` removes all unprotected snapshots. A protected snapshot must be unprotected first, one at a time, after its
clients are confirmed gone. Repeat `snap unprotect` with the name of each protected snapshot from `rbd snap ls`, then run
`snap purge`.

### Step 3a — Recoverable: move the image to the trash

```bash
POOL=rbd-images
IMAGE=old-volume
rbd trash mv "$POOL/$IMAGE" --expires-at "2027-01-22T00:00:00"
rbd trash ls "$POOL"
```

`trash mv` does not delete data. The image gets a deferment time (`--expires-at`), after which `trash purge` may remove it.
The date shown is an example: pick the retention period the owner signed off.

### Step 3b — Permanent: remove the image directly

Only when the owner has asked for immediate deletion and a backup is confirmed:

```bash
POOL=rbd-images
IMAGE=old-volume
rbd rm "$POOL/$IMAGE"
```

The command fails if the image has snapshots, and nothing is deleted in that case. Go back to step 2.

### Step 4 — Trash removal (after the deferment time)

```bash
POOL=rbd-images
IMAGE_ID=0123456789ab
rbd trash rm "$POOL/$IMAGE_ID"
```

The image ID comes from `rbd trash ls`. `trash rm` refuses an image that still has snapshots or is in use by clones.
`--force` removes an image before its deferment time; do not use it without the owner's approval.

## 10. Expected output

```text
Illustrative output of rbd trash ls rbd-images
ID            NAME        SOURCE  DELETED_AT                  STATUS
0123456789ab  old-volume  USER    Wed Dec 23 10:20:00 2026    expired at Thu Jan 22 00:00:00 2027
```

```text
Illustrative output of rbd rm with a snapshot still present
rbd: image has snapshots - not removing
Removing image: 0% complete...failed.
```

The second output is shaped after the `rbd` command's message for an image with snapshots. The exact text varies by
release.

## 11. Validation

```bash
rbd ls "$POOL"                        # the image is absent
rbd trash ls "$POOL"                  # present only if step 3a was used
ceph -s
```

For the trash path, the image is listed in `rbd trash ls` with its deferment time. For the direct path, the image is
absent from `rbd ls`. `ceph -s` shows no unexpected warning.

## 12. Rollback

- **After step 3a:** `rbd trash restore "$POOL/$IMAGE_ID"` restores the image under its name, if the deferment time has not
  passed or the trash entry still exists.
- **After step 3b or step 4:** no rollback. Restore from backup into a new image.
- **After step 1 (unmap):** map the device again on the host that needs it, with the same client key.

## 13. Escalation

- A client reports I/O errors after unmap: re-map and stop; check the workload owner.
- A snapshot cannot be unprotected because a clone exists: stop, and get the clone owner's decision.
- An image is needed for an incident restore: do not trash or delete it; open the incident.

## 14. Post-operation checks

- Remove the image from the inventory and from client configuration.
- Confirm the pool's capacity went down with [capacity-report.sh](../../../scripts/capacity-report.sh).
- Schedule the `trash purge` for the expired image only when the deferment time has passed and the owner agreed.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rbd/rados-rbd-cmds/#removing-a-block-device-image>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-snapshot/>
- <https://docs.ceph.com/en/umbrella/man/8/rbd/>
