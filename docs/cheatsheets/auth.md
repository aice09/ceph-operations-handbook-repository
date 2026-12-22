---
title: "Authentication cheatsheet"
doc_type: reference
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Authentication cheatsheet

CephX only. The concepts and worked examples are in [CephX users](../security/cephx-users.md). Dashboard and S3 accounts are separate systems: see [Identities](../security/identities.md).

All commands below need `mon 'allow *'` or `mon 'profile role-definer'`. The reading commands need `mon 'allow rx'` on `auth`.

## Look

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph auth ls` | All entities with keys and capabilities | SAFE | admin | all | Prints **all** keys |
| `ceph auth get ENTITY` | One entity as keyring | SAFE | admin | all | Prints the key |
| `ceph auth print-key ENTITY` | Only the key | SAFE | admin | all | For pipes into a secret store |
| `ceph auth export ENTITY -o FILE` | Keyring for backup | SAFE | admin | all | Set `umask 077` first |

```bash
ceph auth get client.app | sed -E 's/= [A-Za-z0-9+/]+=*$/= HIDDEN/'
```

Lab output (19.2.3)

```text
[client.app]
	key = HIDDEN
	caps mon = "allow r"
	caps osd = "allow rw pool=raw namespace=app1"
```

## Create and restrict

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph auth get-or-create ENTITY CAPS -o FILE` | Creates it, or returns the existing one | CAUTION | admin | all | Fails with `EINVAL` if the capabilities differ |
| `… --key-type aes256k` | Chooses the cipher | CAUTION | admin | 19.2.6, 20.2.4, 21 | Old clients cannot use the key |
| `ceph fs authorize FS ENTITY PATH rw` | CephFS client with all three capabilities | CAUTION | admin | all | Give all paths in one command. A second call can reduce the OSD capability |
| `ceph auth caps ENTITY CAPS` | **Replaces** all capabilities | CRITICAL | admin | all | Capabilities that you leave out are lost. Prints the key |

```bash
umask 077
ceph auth get-or-create client.vmhost mon 'profile rbd' osd 'profile rbd pool=vms' \
  mgr 'profile rbd pool=vms' -o /etc/ceph/ceph.client.vmhost.keyring
ceph auth caps client.vmhost mon 'profile rbd' osd 'profile rbd pool=vms, profile rbd pool=images' \
  mgr 'profile rbd pool=vms' > /dev/null
```

| Purpose | Capabilities |
|---|---|
| Read-only monitoring | `mon 'allow r' mgr 'allow r'` |
| RBD, one pool | `mon 'profile rbd' osd 'profile rbd pool=P' mgr 'profile rbd pool=P'` |
| RBD, one namespace | `mon 'profile rbd' osd 'profile rbd pool=P namespace=N' mgr 'profile rbd pool=P namespace=N'` |
| RBD, read only | `mon 'profile rbd' osd 'profile rbd-read-only pool=P'` |
| librados | `mon 'profile simple-rados-client' osd 'allow rw pool=P namespace=N'` |

## Rotate

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph auth rotate ENTITY` | New key at once | CRITICAL | admin | all | The old key is refused from now on |
| `ceph auth rotate ENTITY --key-type aes256k` | The same with the new cipher | CRITICAL | admin | 19.2.6, 20.2.4, 21 | Check client support |
| `ceph auth get-or-create-pending ENTITY` | Second key beside the first | CAUTION | admin | all | The first use of the new key ends the old one |
| `ceph auth commit-pending ENTITY` | Makes the pending key the only one | CRITICAL | admin | all | |
| `ceph auth clear-pending ENTITY` | Drops the pending key | CAUTION | admin | all | |

```bash
umask 077
ceph auth get-or-create-pending client.app -o /root/client.app.pending
ceph auth clear-pending client.app
```

Procedures: [Key rotation](../security/key-rotation.md). `ceph auth rotate-pending` is not in any release yet.

## Cipher policy

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph mon dump --format json` | Has `auth_allowed_ciphers` and the preferred cipher | SAFE | mon r | 19.2.6, 20.2.4, 21 | |
| `ceph mon set auth_preferred_cipher aes256k` | Cipher for new keys | CAUTION | admin | 19.2.6, 20.2.4, 21 | |
| `ceph mon set auth_service_cipher aes256k` | Cipher for service tickets | CRITICAL | admin | 19.2.6, 20.2.4, 21 | Only after all daemon keys are new |
| `ceph mon set auth_allowed_ciphers aes256k` | Refuses old keys | CRITICAL | admin | 19.2.6, 20.2.4, 21 | Locks out every client with an old key |

Follow [CephX key migration](../sop/upgrades/cephx-key-migration.md). Do not run these commands on their own.

## Delete and restore

> **STOP — CONFIRM**
> Save the entity first. Clients keep working until their ticket expires, so a missing error proves nothing.

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph auth rm ENTITY` | Deletes the entity | CRITICAL | admin | all | |
| `ceph auth import -i FILE` | Restores entities from a keyring | CAUTION | admin | all | Overwrites the entities that are in the file |

```bash
CLIENT=client.app
umask 077
ceph auth export "$CLIENT" -o "/root/$CLIENT.keyring"
ceph auth rm "$CLIENT"
ceph auth import -i "/root/$CLIENT.keyring"
```

## Distribute with cephadm

| Command | What it does | Impact | Privileges | Versions | Warnings |
|---|---|---|---|---|---|
| `ceph orch client-keyring ls` | Managed keyrings | SAFE | mgr r | all | |
| `ceph orch client-keyring set ENTITY PLACEMENT` | Writes and updates `/etc/ceph/ceph.ENTITY.keyring` | CAUTION | mgr rw | all | Overwrites an existing file |
| `ceph orch client-keyring rm ENTITY` | Stops it and deletes the files | CAUTION | mgr rw | all | Clients on these hosts lose their key |

```bash
ceph orch client-keyring set client.vmhost label:rbd-client --mode 640 --owner 107:107
```

## Errors

| Message | Meaning |
|---|---|
| `Error EACCES: access denied` | The key is good, the capability is missing |
| `… allowed_methods [2] but i only support [2,1]` | Wrong key, deleted entity or no `mon` capability |
| `… but i only support [1]` | No keyring found |

More: [Authentication troubleshooting](../security/auth-troubleshooting.md).

## Sources

- <https://docs.ceph.com/en/umbrella/rados/operations/user-management/>
