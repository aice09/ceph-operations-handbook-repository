---
title: "RBD trash, export, import and export-diff"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# RBD trash, export, import and export-diff

> **CRITICAL** — `rbd trash purge` and `rbd trash rm` delete image data permanently. `rbd rm` skips the trash. An
> `rbd import` onto an existing image name writes over it. Confirm the image ID and pool before each delete.

## Applicable versions

All three series. `rbd export` and `rbd import` accept `--export-format 1 or 2`; `export-diff` and `import-diff` exist
in the 21.2.2 `rbd` man page.

## Trash: deferred delete

`rbd trash mv` moves an image to the trash without deleting its data. Use it when you are not yet sure an image is
needed. An image can be moved to the trash even with snapshots or clones; it cannot be removed from the trash while those
still exist.

```bash
POOL=rbd-fast
IMAGE=vol-old01
rbd trash mv $POOL/$IMAGE --expires-at "2027-01-15 00:00"
rbd trash ls $POOL
IMAGE_ID=2bf4474b0dc51
rbd trash restore $POOL/$IMAGE_ID
```

`--expires-at` sets when the image may be purged. A purge before that time needs `--force`.

Illustrative output:

```text
ID            NAME       SOURCE  DELETED_AT           STATUS
2bf4474b0dc51 vol-old01  USER    Wed Dec 23 09:00:00  expired at Thu Jan 15 00:00:00 2027
```

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] `rbd trash ls $POOL` shows the image ID you intend to delete, and the expiry time has passed.
> - [ ] The owner has confirmed the data is not needed, and any backup or export in the change request has been checked.
> - [ ] No client is still mapped or attached (`rbd status` shows no watchers).
> - [ ] The pool name in the variable is the one you mean.

```bash
IMAGE_ID=2bf4474b0dc51
rbd trash rm $POOL/$IMAGE_ID            # one image
rbd trash purge $POOL                  # every expired image in the pool
```

Before the deferment time has passed, `rbd trash rm` without `--force` stops with:

Lab output (19.2.3):

```text
Deferment time has not expired, please use --force if you really want to remove the image
```

## Export and import

`rbd export` writes an image or snapshot to a file. A snapshot export is a consistent point-in-time copy. Export to a
file on a filesystem with enough space, because the file holds the full image size of allocated data.

```bash
SNAP=before-upgrade
rbd export $POOL/$IMAGE@$SNAP /backup/$IMAGE@$SNAP.img
```

Import creates a new image. Give the target name explicitly, and never import into a name that exists:

```bash
rbd import --export-format 2 /backup/$IMAGE@$SNAP.img $POOL/$IMAGE-restored
rbd info $POOL/$IMAGE-restored
```

> **Import target** — `rbd import` fails when the target image already exists. Do not add `--force` or delete the
> existing image to make it work; restore to a new name and swap the consumers over.

## Incremental backups with export-diff

`export-diff` writes only the blocks that changed between two snapshots. Apply the chain in order onto an image that
already has the first snapshot:

```bash
rbd export-diff --from-snap snap1 $POOL/$IMAGE@snap2 /backup/$IMAGE-snap1-to-snap2.diff
rbd import-diff /backup/$IMAGE-snap1-to-snap2.diff $POOL/$IMAGE-restored
```

Running `import-diff` again, when its end snapshot already exists, stops with:

Lab output (19.2.3):

```text
end snapshot 's2' already exists, aborting
```

`import-diff` expects the `--from-snap` snapshot to exist on the target. A chain with a missing link cannot be applied.
Keep the diffs and their order together, and test a restore on a scratch pool at least once.

`import-diff` creates the end snapshot on the target after it applies the data (`src/tools/rbd/action/Import.cc` in the
21.2.2 source). Check with `rbd snap ls` on a scratch image after the first import.

## Decision tree

```mermaid
flowchart TD
    A[Image no longer needed] --> B{Certain}
    B -->|No| C[rbd trash mv with expiry]
    B -->|Yes| D[Export a backup first]
    D --> E[Delete after STOP block]
    F[Need a copy or backup] --> G{Full copy or changes only}
    G -->|Full| H[export then import to new name]
    G -->|Changes| I[export-diff chain]
```

## Official references

- <https://docs.ceph.com/en/umbrella/rbd/rados-rbd-cmds/>
- <https://docs.ceph.com/en/umbrella/man/8/rbd/>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-live-migration/>
