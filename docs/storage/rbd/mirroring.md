---
title: "RBD mirroring: journal-based and snapshot-based"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (snapshot-based mode needs Octopus or later)"
deployment: "cephadm"
verified: "2026-12-23"
---

# RBD mirroring: journal-based and snapshot-based

> **CRITICAL** — promoting a secondary image while the primary is still running causes split-brain. `promote --force`
> and `demote` change which side accepts writes. Only promote after the primary is confirmed unavailable, and only with
> the owner's approval.

## Two modes

| Mode | How it replicates | Requirements | Tradeoffs |
|---|---|---|---|
| `journal` (default) | Replays an image journal on the peer. Crash-consistent at every write. | `journaling` feature (needs `exclusive-lock`). Jewel or later. | Doubles write I/O on the primary. Lag depends on journal size. |
| `snapshot` | Sends mirror-snapshot deltas on a schedule or on demand. | Octopus or later. No journaling needed. | Replicates only what the snapshots contain. Recovery point equals the last mirror snapshot. |

Upstream notes that the `rbd-mirror` daemon runs on the target cluster for one-way replication, and on both clusters for
two-way. Each `rbd-mirror` instance must reach both clusters' monitors and OSDs.

## Enable pool mirroring

```bash
POOL=rbd-fast
rbd mirror pool enable $POOL image        # per-image choice; or: pool (all images with journaling)
rbd mirror pool info $POOL
```

Bootstrap a peer with a token. The token is a secret; keep it out of shell history and shared channels:

```bash
# on the site that exports the token
rbd mirror pool peer bootstrap create --site-name site-a $POOL > /root/rbd-token-$POOL
chmod 600 /root/rbd-token-$POOL
# on the site that imports it
rbd mirror pool peer bootstrap import --site-name site-b --direction rx-tx $POOL /root/rbd-token-$POOL
rm -f /root/rbd-token-$POOL
```

`--direction rx-only` is for one-way replication. The token file is deleted after import.

> **UNVERIFIED** — whether `rbd mirror pool peer bootstrap create` writes the token to stdout or needs an explicit output
> path in 21.2.2. The page in the source says "the output ... will be a token"; check `rbd mirror pool peer bootstrap create --help`
> on the test site before scripting it.

## Enable an image explicitly

In `image` mode, each image is enabled separately:

```bash
rbd mirror image enable $POOL/vol-app01 snapshot
rbd mirror image enable $POOL/vol-db01 journal
rbd mirror image status $POOL/vol-db01
```

For journal mode the feature is added automatically when the mode is `image`. In `pool` mode the image must already have
`journaling`.

## Snapshot schedules

```bash
rbd mirror snapshot schedule add --pool $POOL 1h
rbd mirror snapshot schedule status --pool $POOL
rbd mirror snapshot schedule list --pool $POOL
```

Up to 5 mirror snapshots are kept per image by default (`rbd_mirroring_max_mirroring_snapshots`). The oldest is pruned
when the limit is reached.

## Status

```bash
rbd mirror pool status $POOL --verbose
rbd mirror image status $POOL/vol-app01
```

Illustrative output:

```text
vol-app01:
  global_id:   6f1c2a9e-0000-4e11-9c2a-1b7d00000001
  state:       up+replaying
  description: replaying, {"bytes_per_second":0.0,"entries_behind_primary":0}
  last_update: 2026-12-23 10:14:02
```

`up+replaying` on the secondary means it is healthy. `up+stopped` or a growing `entries_behind_primary` needs
investigation before any failover.

Without a running `rbd-mirror` daemon, the same commands report a warning. Captured output from a lab with no daemon:

Lab output (19.2.3):

```text
health: WARNING
daemon health: UNKNOWN
image health: WARNING
  state:       down+unknown
```

## Failover and failback (planned)

Planned failover is a sequence, not a single command:

1. Stop the consumers on the primary and wait until the secondary reports zero entries behind.
2. Demote the primary image (`rbd mirror image demote`).
3. Promote the secondary (`rbd mirror image promote`).
4. Start consumers on the secondary.

```bash
rbd mirror image demote $POOL/vol-app01                # on the primary site
rbd mirror image promote $POOL/vol-app01               # on the secondary site
```

Unplanned failover uses `promote --force` on the surviving site. The former primary must be resynced before it
rejoins. Resync discards the local copy of the image and copies the current primary's contents.

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The primary site is confirmed unavailable, not just slow, and no client on it is still writing.
> - [ ] The owner has accepted the recovery point (the last replayed or mirror-snapshot state).
> - [ ] For resync, the local copy is not the only copy of the data.

```bash
rbd mirror image promote --force $POOL/vol-app01       # on the surviving site, only after the STOP block
rbd mirror image resync $POOL/vol-app01                # on the site that lost the primary role
```

## Decision tree

```mermaid
flowchart TD
    A[Mirror an image] --> B{Need write-level recovery point}
    B -->|Yes| C[Journal mode, journaling feature]
    B -->|No| D[Snapshot mode with a schedule]
    C --> E[Check image status up+replaying]
    D --> E
    E --> F{Primary lost}
    F -->|No| G[Planned demote and promote]
    F -->|Yes| H[Owner approval, promote --force, resync later]
```

## Official references

- <https://docs.ceph.com/en/umbrella/rbd/rbd-mirroring/>
- <https://docs.ceph.com/en/umbrella/man/8/rbd/>
- <https://docs.ceph.com/en/umbrella/rbd/rbd-live-migration/>
