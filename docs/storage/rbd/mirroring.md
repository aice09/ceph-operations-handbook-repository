---
title: "RBD mirroring"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm; daemon placement differs for package-based"
verified: "2026-12-22"
---

# RBD mirroring

Mirroring copies images to another cluster for disaster recovery. It is asynchronous: after a disaster you lose the changes that were not copied yet.

> **UNVERIFIED** — the lab has one cluster and no `rbd-mirror` daemon. Mode, token, schedule, promote and demote commands were run. Replication between clusters, `resync` and failover were not. Test them between two non-production clusters before you depend on them.

## Choose a mode

| | Snapshot | Journal |
|---|---|---|
| Data loss (RPO) | Last completed mirror snapshot, so minutes to hours | Seconds |
| Write cost | Only while a snapshot is copied | Every write goes to the journal first: up to twice the latency |
| Works with krbd clients | Yes | No (krbd does not support journaling) |
| Use for | Most cases | Images with a very low RPO |

`pool` mode mirrors all images that have the journaling feature. `image` mode mirrors only the images you enable. Use `image` mode.

## Requirements

- The pool has the **same name** on both clusters.
- `rbd-mirror` runs on the cluster that receives data. For both directions, run it on both.
- The daemon reaches the monitors and **all OSDs** of both clusters.
- The link carries the peak change rate, not the average.

## Set it up

1. On both clusters, deploy the daemon:

   ```bash
   ceph orch apply rbd-mirror --placement=2
   ceph orch ps --daemon-type rbd-mirror
   ```

2. On site A, enable the pool and make a token:

   ```bash
   umask 077
   rbd mirror pool enable --site-name site-a rbd-prod image
   rbd mirror pool peer bootstrap create --site-name site-a rbd-prod > peer.token
   ```

   **The token is a secret.** It holds a CephX key that can read and write every RBD pool. Copy it over an encrypted channel and delete it after use.

3. On site B, enable the pool and import the token:

   ```bash
   rbd mirror pool enable --site-name site-b rbd-prod image
   rbd mirror pool peer bootstrap import --site-name site-b --direction rx-tx rbd-prod peer.token
   shred -u peer.token
   ```

   Use `--direction rx-only` if data never flows back. For failback you need `rx-tx`.

4. On site A, enable images and set a schedule:

   ```bash
   rbd mirror image enable rbd-prod/vm-01 snapshot
   rbd mirror snapshot schedule add --pool rbd-prod 1h
   rbd mirror snapshot schedule add --pool rbd-prod --image vm-01 15m
   rbd mirror snapshot schedule ls --pool rbd-prod --recursive
   rbd mirror snapshot schedule status
   ```

5. Check from both sides:

   ```bash
   rbd mirror pool status rbd-prod --verbose
   rbd mirror image status rbd-prod/vm-01
   ```

   A healthy replica shows `up+replaying` on the receiving side. Without a daemon the lab showed:

   ```text
   Lab output (19.2.3)
   health: WARNING
   daemon health: UNKNOWN
   image health: WARNING
     state:       down+unknown
   ```

The snapshot schedule must run at a longer interval than one copy takes. An image keeps at most 5 mirror snapshots.

Mirroring of namespaces to another namespace name, and the `init-only` pool mode, are in Tentacle and Umbrella. The Squid documentation does not have them.

## Planned failover

1. Stop the clients on site A and unmap the image.
2. On site A, demote the image. The demote takes a last mirror snapshot.

   ```bash
   rbd mirror image demote rbd-prod/vm-01
   ```

3. On site B, wait until `rbd mirror image status` shows that the last snapshot arrived, then promote:

   ```bash
   rbd mirror image status rbd-prod/vm-01
   rbd mirror image promote rbd-prod/vm-01
   ```

4. Start the clients on site B. Failback is the same procedure in the other direction.

A demoted image is read-only. In the lab, a write failed with `(30) Read-only file system`. For all images of a pool: `rbd mirror pool demote rbd-prod` and `rbd mirror pool promote rbd-prod`.

## Failover after a disaster

> **STOP — CONFIRM**
> A forced promotion makes two primary images. All changes on site A that were not copied will be discarded later. Confirm that site A is really down, that its clients cannot come back and write, and that the service owner accepts the data loss since the last copied snapshot.

```bash
rbd mirror image status rbd-prod/vm-01
rbd mirror image promote --force rbd-prod/vm-01
```

When site A returns, its image is in split-brain. Before you discard its data, export it if anyone could need the last changes. Then, on site A:

```bash
rbd mirror image demote rbd-prod/vm-01
rbd mirror image resync rbd-prod/vm-01
```

`resync` deletes the local copy and transfers the whole image again. Run it only on the stale side. If you run it on the good side, you lose the good data.

## Turn mirroring off

```bash
rbd mirror snapshot schedule rm --pool rbd-prod --image vm-01 15m
rbd mirror image disable rbd-prod/vm-01
rbd mirror pool disable rbd-prod
```

Disable every image first. The documentation says that `pool disable` also disables the images, but 19.2.3 refused while a journal-mode image was enabled. After you disable an image on the primary, expect the `rbd-mirror` daemon to delete the copy on the other site (not tested here). To keep that copy, promote it there first.

## Common errors

| Error (19.2.3) | Cause |
|---|---|
| `cannot import token for local cluster` | You imported the token on the cluster that made it |
| `no mirror tx peers configured for the pool` | `rbd mirror image snapshot` before a peer exists |
| `image is already primary` | Promote on the wrong side |

## Official references

- [RBD mirroring](https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/)
- [cephadm rbd-mirror service](https://docs.ceph.com/en/umbrella/cephadm/services/)
