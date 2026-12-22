---
title: "Authentication failure"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Authentication failure

## Impact and data-loss risk

Clients or daemons cannot log in. Running sessions often continue until their tickets expire or the daemon restarts, so a deleted key may
stay unnoticed for days. No data is lost.

## Decision tree

```mermaid
flowchart TD
  A[Authentication error] --> B{Who is rejected?}
  B -- everybody, admin too --> C{After an upgrade or a cipher change?}
  C -- yes --> D[Emergency ciphers]
  C -- no --> E[Monitor store or mon key: mon-quorum-loss]
  B -- one daemon --> F{Key in ceph auth ls?}
  F -- no --> G[Add it again from the local keyring]
  F -- yes --> H[Keys differ: compare and replace]
  B -- one client --> I{Error text}
  I -- handle_auth_bad_method --> J[Unknown user, wrong key or key type]
  I -- Operation not permitted --> K[Caps too narrow]
  I -- cannot find keyring --> L[Path or file permissions]
```

## Diagnosis

```bash
ceph auth ls | grep -E "^(client|osd|mds|mgr)"
ceph health detail | grep AUTH
chronyc tracking
ls -l /etc/ceph/*.keyring
```

The client sees the same text for an unknown user and a wrong key. The log of the leading monitor tells them apart:

`Lab output (19.2.3)`

```text
# client side, both cases
monclient(hunting): handle_auth_bad_method server allowed_methods [2] but i only support [2,1]
[errno 13] RADOS permission denied (error connecting to the cluster)

# monitor log, user does not exist
cephx server client.rgw.lab: couldn't find entity name: client.rgw.lab
# monitor log, wrong key
cephx server client.ro:  unexpected key: req.key=... expected_key=...
```

The monitor log contains key digests, not keys. `ceph auth get`, and also `ceph auth caps`, print the key itself: do not paste their
output into tickets.

| Client message | Meaning |
|---|---|
| `(1) Operation not permitted` | Logged in, but the caps do not allow this pool or command |
| No message, the command hangs | The user has no OSD caps at all. In the lab `rados put` and `rados ls` hung with `mon 'allow r'` only |
| `auth: unable to find a keyring on ...` | File missing or unreadable for this user |
| `(13) Permission denied` | Wrong key or unknown user |

## Remediation

### A daemon lost its key

Symptom in the lab: `ceph auth rm osd.2` had no visible effect until the OSD restarted. Then it exited with
`failed to fetch mon config`. The daemon still has its keyring, so register it again:

```bash
OSD_ID=2
KEYRING=/var/lib/ceph/osd/ceph-$OSD_ID/keyring
ceph auth add osd.$OSD_ID mon 'allow profile osd' mgr 'allow profile osd' osd 'allow *' -i $KEYRING
```

Then start it. In a cephadm cluster the file is `/var/lib/ceph/FSID/osd.2/keyring`; for other daemon types
`ceph orch daemon redeploy NAME` writes a new keyring.

### Caps are too narrow

`ceph auth caps` **replaces** all caps. Read the current ones first and write the complete new set:

```bash
ceph auth ls | grep -A6 "^client.app$" | grep caps
ceph auth caps client.app mon 'profile rbd' osd 'profile rbd pool=rbd' mgr 'profile rbd pool=rbd' > /dev/null
```

`ceph auth import -i FILE` also replaces them, and it fails with `auth import: no caps supplied` if the file has none.

### Wrong key on the client

Write a new keyring to a protected file and copy it over a secure channel:

```bash
umask 077
ceph auth get client.app -o /root/ceph.client.app.keyring
```

### After a cephx key migration

Releases with the fix for CVE-2025-30156 introduce `aes256k` keys, and Umbrella uses them by default. If old ciphers are disabled too early,
clients with `aes` keys are locked out; kernel clients need Linux 7.0 or a backport. Bring back access first, then finish the
migration: [cephx key migration](../sop/upgrades/cephx-key-migration.md).

If even `client.admin` is locked out, set `mon_auth_emergency_allowed_ciphers` in the **local** `ceph.conf` of the monitors and restart
them. The cluster then shows `AUTH_EMERGENCY_CIPHERS_SET`. Remove it as soon as the keys are fixed.

> **UNVERIFIED** — the emergency option is documented in 19.2.8, 20.2.6 and 21.2.2, but the lab runs 19.2.3, which predates it.

### Admin key lost

Any monitor host can read the authentication database with the `mon.` key:

```bash
MON=ceph-mon-01
cephadm shell --name mon.$MON -- ceph -n mon. -k /var/lib/ceph/mon/ceph-$MON/keyring \
  auth get client.admin -o /tmp/ceph.client.admin.keyring
```

This worked in the lab. If the entity was deleted, create it the same way with
`auth get-or-create client.admin mon 'allow *' osd 'allow *' mds 'allow *' mgr 'allow *'`. It also shows why access to a monitor host
equals full access to the cluster.

## Validation

```bash
ceph -s
ceph -n client.app --keyring /etc/ceph/ceph.client.app.keyring osd pool ls
ceph orch ps | grep -v running
```

## Escalation

Escalate to security if keys were removed or changed and nobody knows by whom. Search the audit log for `auth rm`, `auth caps` and
`auth import`, and [rotate the keys](../security/key-rotation.md).

## Official references

- [User Management](https://docs.ceph.com/en/umbrella/rados/operations/user-management/)
- [CephX Config Reference](https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/)
- [Troubleshooting Monitors](https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/)
