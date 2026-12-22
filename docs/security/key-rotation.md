---
title: "CephX key rotation: pending keys, auth rotate and upgrade rotation"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x (19.2.6+), Tentacle 20.2.x (20.2.4+), Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "any"
verified: "2026-12-23"
---

# CephX key rotation: pending keys, auth rotate and upgrade rotation

> **CAUTION** — rotating a key revokes the old one immediately with `ceph auth rotate`. A daemon or client that still
> holds the old key fails to authenticate. Stop the daemon first, or use a pending key so the old key keeps working
> until the new one is in place.

Rotation replaces an entity's secret. It does not change its caps. The full migration from the `aes` key type to
`aes256k` (CVE-2025-30156) is a separate CRITICAL procedure: [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md).
This page covers the commands and how cephadm uses them.

## Which command to use

```mermaid
flowchart TD
  A[Need a new key] --> B{Can the daemon or client be stopped now}
  B -- yes --> C[ceph auth rotate for that entity then update keyring and start]
  B -- no --> D[ceph auth get-or-create-pending then deploy the pending key then commit-pending]
  D --> E{Pending key accepted}
  E -- yes --> F[ceph auth commit-pending]
  E -- no --> G[ceph auth clear-pending and keep the old key]
  A --> H{Upgrading cephadm cluster}
  H -- yes --> I[cephadm rotates osd and mds keys that still use aes during the upgrade]
```

The decision tree is a summary. The SOPs make the gates explicit.

## Commands (from the 21.2.2 monitor table)

| Command | What it does | Class |
|---|---|---|
| `ceph auth rotate <entity> [--key-type=<type>]` | Generates a new key and makes it the only valid key at once. Returns the new key. | CAUTION |
| `ceph auth get-or-create-pending <entity>` | Creates a pending key, or returns the existing pending key. The active key is unchanged. Output is JSON with the pending key. | CAUTION |
| `ceph auth commit-pending <entity>` | Makes the pending key the active key. | CAUTION |
| `ceph auth clear-pending <entity>` | Discards the pending key. The active key is unchanged. | CAUTION |
| `ceph auth ls` / `ceph auth get <entity>` | Shows the current key and caps. | CAUTION (prints keys) |

`ceph auth rotate --key-type=aes256k` is the form used by the upstream migration page and by cephadm's upgrade code
(cephadm sets `aes256k` as its rotation cipher in `src/pybind/mgr/cephadm/utils.py`). Omit `--key-type` only when
`auth_preferred_cipher` is already set to `aes256k`, as the upstream CephX page notes.

> **`ceph auth rotate-pending` is not in any release yet.** The upstream `latest` documentation uses it in its CephX
> configuration page. It exists on the `main` branch only. It is absent from 19.2.8, 20.2.6 and 21.2.2 (checked in the
> command tables and the release docs). Use `get-or-create-pending`, `commit-pending` and `clear-pending` on the
> releases this handbook covers.

## Pattern A: stop, rotate, restart (simple, short outage for that entity)

Use this for a client you can stop, such as a backup job or a manually deployed gateway.

```bash
ENTITY=client.backup
ceph auth get "$ENTITY"                                    # record the caps
umask 077
ceph auth rotate "$ENTITY" > "/root/$ENTITY.new.keyring"   # the old key is invalid from here
# update every copy of the key: keyring file, secret store, backup job config
# then start the client and check it authenticates
```

A client that still holds the old key fails like this (lab run, 19.2.3):

```text
-1 monclient(hunting): handle_auth_bad_method server allowed_methods [2] but i only support [2,1]
failed to fetch mon config (--no-mon-config to skip)
```

Store the new keyring in the secret store used by the client. Do not leave a copy in shell history, a ticket or a
Kubernetes manifest. After the switch, read the client's own log for authentication errors and confirm it still works.

## Pattern B: pending key (no immediate cut-over)

Use this when the old key must keep working while the new one is deployed.

```bash
ENTITY=client.backup
ceph auth get-or-create-pending "$ENTITY" -f json > /root/pending-$ENTITY.json
# deploy the pending key to every copy of the keyring, verify each client authenticates with it
ceph auth commit-pending "$ENTITY"                         # only after every copy is updated
```

If the deployment fails part way, run `ceph auth clear-pending "$ENTITY"`. The active key is untouched.

Do not commit a pending key while any copy still uses the old one.

In a 19.2.3 lab run, `auth get` showed both keys after `get-or-create-pending` (the sed hides the key material):

```bash
ceph auth get client.app | sed -E 's/= [A-Za-z0-9+/]+=*$/= HIDDEN/'
```

Lab output (19.2.3), key material replaced

```text
[client.app]
	key = REPLACE_WITH_KEY
	pending key = REPLACE_WITH_KEY
	caps mon = "allow r"
	caps osd = "allow rw pool=raw namespace=app1"
```

The same lab run showed that the monitors accept both keys until a client authenticates with the pending one. Then they
commit it, and the old key stops working, within seconds of the first use. So deploy the pending key to every copy of the
keyring before any client restarts. Only 19.2.3 was tested this way; **UNVERIFIED** for 21.2.2, whose docs in this snapshot
do not state the window. Test it on a non-production entity first.

## Daemon keys during upgrades (cephadm)

cephadm rotates keys for daemons that report an insecure key type during an upgrade.

1. The upgrade code (`src/pybind/mgr/cephadm/upgrade.py`) reads the cluster health warning `entity <name> using insecure key type`.
2. For OSD and MDS daemons named in that warning, cephadm calls `auth rotate` with `aes256k`.
3. It then redeploys the daemon with the new keyring.
4. If rotation fails, cephadm marks the upgrade failed with `UPGRADE_KEY_ROTATION` (warning).

The upgrade stops at that point. Read the upgrade health checks and follow the
[upgrade failure recovery](../sop/upgrades/upgrade-failure-recovery.md) page; do not force the upgrade on.

## Orchestrator rotate-key: not available in 21.2.2

The cephadm operations page documents `ceph orch daemon rotate-key <name>`. In the 21.2.2 source tree:

- The orchestrator `orch daemon` command takes only `start`, `stop`, `restart` and `reconfig` (the `DaemonAction` enum in
  `src/pybind/mgr/orchestrator/module.py`).
- The cephadm module raises `key rotation by orchestrator not supported in this release` for the rotate-key action.

A command-line call therefore fails. This is **not** a documentation typo to ignore: the cephadm code still has a
pending-key rotation routine (`_rotate_daemon_key`) that runs `auth get-or-create-pending`, deploys the keyring and
then calls `ceph tell <daemon> rotate-key` for MDS, OSD and mgr daemons. In 21.2.2 only the upgrade code calls it
(`key_rotate` in `src/pybind/mgr/cephadm/upgrade.py`): daemon keys are rotated during an upgrade, not on demand.

**UNVERIFIED** — whether `ceph orch daemon rotate-key` works on Squid 19.2.x or Tentacle 20.2.x. The 21.2.2 source disables
it. Check the Squid and Tentacle release notes and source before relying on it.

## Daemon-side rotation

For daemons that accept a new key over the admin interface, cephadm sends the new key with `ceph tell`:

- MDS: `ceph tell mds.<name> rotate-key -i -` (the key is read from stdin).
- Mgr (active mgr): `ceph tell mgr.<name> rotate-key -i -`.
- OSD: `ceph tell osd.<id> rotate-stored-key -i -` (updates the stored key), then `rotate-key` once that succeeds.

If the daemon cannot take the key, cephadm restarts it (the code falls back to a daemon restart).

## Monitor key

The monitors share the `mon.` key. Rotate it with the full quorum present, keep the resulting keyring, and restart
monitors one at a time. A monitor that was out of quorum needs that keyring copied by hand. The step-by-step
procedure is in the [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md) and the
[CephX configuration page](https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/).

## cephadm SSH key

The cephadm SSH key is separate from CephX. It is stored in the config-key store and is the key that reaches every
host. Manage it with:

| Command | What it does | Class |
|---|---|---|
| `ceph cephadm get-pub-key` | Prints the public key to install on hosts. | SAFE |
| `ceph cephadm generate-key` | Generates a new SSH key pair. | CAUTION |
| `ceph cephadm clear-key` | Removes the private key; cephadm loses host access. | CRITICAL (see [danger commands](../cheatsheets/danger-commands.md)) |

CVE-2026-50152 made this key readable by any CephX entity with `mon allow r` on unpatched releases. After rotating
it, check that every host accepts the new public key before the old one is removed.

## Routine rotation

The upstream docs do not set a rotation interval. Set one in the organisation's policy. A reasonable starting point is
rotation after any staff change, after any suspected exposure, and on a fixed schedule for long-lived service keys.
This recommendation is the handbook's, not the upstream's.

## Validation after rotation

```bash
ceph auth get "$ENTITY"                 # caps unchanged, key changed
ceph health detail | grep -i auth       # no AUTH_ warnings
ceph log last 20 info audit             # auth commands recorded
```

Then confirm the client or daemon works, not just that the command returned 0.

## Related

- [CephX users and caps](cephx-users-and-caps.md), [hardening](hardening.md), [audit and CVE tracking](audit-and-cve-tracking.md).
- [Upgrade decision matrix](../sop/upgrades/decision-matrix.md) and [CephX key migration SOP](../sop/upgrades/cephx-key-migration.md).
