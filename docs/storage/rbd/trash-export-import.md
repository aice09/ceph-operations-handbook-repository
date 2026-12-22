---
title: "RBD trash, export and import"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RBD trash, export and import

## Trash

Move images to the trash instead of deleting them. A mistake can then be undone.

```bash
rbd status rbd-prod/vm-01
rbd trash mv rbd-prod/vm-01 --expires-at "7 days"
rbd trash ls -l rbd-prod
```

The image keeps its data and its space. Restore it by ID:

```bash
IMAGE_ID=$(rbd trash ls rbd-prod | awk '$2 == "vm-01" {print $1}')
rbd trash restore --pool rbd-prod --image-id "$IMAGE_ID"
```

The date is a protection, not an automatic delete. An early removal is refused:

```text
Lab output (19.2.3)
Deferment time has not expired, please use --force if you really want to remove the image
```

### Empty the trash

> **STOP — CONFIRM**
> `trash purge` and `trash rm` delete images for good. List the trash first and check every entry with its owner. RBD has no recovery after this.

```bash
rbd trash ls -l rbd-prod
rbd trash purge rbd-prod
```

`purge` removes only images whose date has passed. A schedule does it for you:

```bash
rbd trash purge schedule add --pool rbd-prod 1d 03:00:00
rbd trash purge schedule ls --pool rbd-prod
```

An image cannot go to the trash while it has mirroring enabled. An image whose clones are linked can go there, but it cannot be purged until the clones are flattened.

For an image that was already deleted, see [accidental data deletion](../../runbooks/accidental-data-deletion.md).

## Export and import

```bash
rbd snap create rbd-prod/vm-01@backup-1
rbd export rbd-prod/vm-01@backup-1 vm-01.raw
rbd import --dest-pool rbd-prod vm-01.raw vm-01-restored
```

Always export a snapshot. An export of a live image is not consistent.

The raw file is sparse. `--export-format 2` keeps snapshots, features and metadata, and must also be given to `import`:

```bash
rbd export --export-format 2 rbd-prod/vm-01 vm-01.rbd2
rbd import --export-format 2 vm-01.rbd2 rbd-prod/vm-01-copy
```

To copy between clusters without a local file:

```bash
rbd export rbd-prod/vm-01@backup-1 - | ssh backup.example.com rbd import - rbd-backup/vm-01
```

## Incremental backup

1. Take a full diff up to the first snapshot. Later, export only the changes.

   ```bash
   rbd snap create rbd-prod/vm-01@s1
   rbd export-diff rbd-prod/vm-01@s1 vm-01.full
   rbd snap create rbd-prod/vm-01@s2
   rbd export-diff --from-snap s1 rbd-prod/vm-01@s2 vm-01.s1-s2
   ```

2. Restore in order, into an empty image. Each import also creates the snapshot.

   ```bash
   rbd create --size 100G rbd-prod/vm-01-restored
   rbd import-diff vm-01.full rbd-prod/vm-01-restored
   rbd import-diff vm-01.s1-s2 rbd-prod/vm-01-restored
   ```

3. Compare the two copies:

   ```bash
   rbd export rbd-prod/vm-01@s2 - | sha256sum
   rbd export rbd-prod/vm-01-restored@s2 - | sha256sum
   ```

The checksums were identical in the lab. A diff that was already applied is refused, so a repeated job does no harm:

```text
Lab output (19.2.3)
end snapshot 's2' already exists, aborting
```

`rbd merge-diff vm-01.full vm-01.s1-s2 vm-01.merged` joins two files into one, which shortens the chain. Keep the newest common snapshot on the source. Without it, the next backup must be full.

An image is **not** backed up until a restore was tested. The export of an [encrypted image](encryption.md) stays encrypted.

## Official references

- [rbd(8)](https://docs.ceph.com/en/umbrella/man/8/rbd/)
- [Basic block device commands](https://docs.ceph.com/en/umbrella/rbd/rados-rbd-cmds/)
