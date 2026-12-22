---
title: "CephX key rotation and key types"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephX key rotation and key types

This page covers client keys. For daemon keys and the full `aes256k` migration, follow [CephX key migration](../sop/upgrades/cephx-key-migration.md). For S3 keys, see [RGW credentials](rgw-credentials.md#rotate-an-access-key).

## Choose a method

| Method | Old key | Use when | Releases |
|---|---|---|---|
| Pending key: `get-or-create-pending` | Valid until a client first uses the new key | Planned rotation, one client host or all hosts updated first | All three. Needs `min_mon_release` Quincy or later |
| `ceph auth rotate` | Invalid for new connections at once | The key leaked, or a short outage is acceptable | All three |
| New entity, then delete the old one | Valid until you delete it | Many client hosts that you cannot update together | All |
| `ceph auth rotate --key-type aes256k` | Invalid at once | Change the cipher type | 19.2.6, 20.2.4 or later, 21.2 |
| `ceph auth rotate-pending` | | **Not in any release yet.** It is only in the documentation of the development branch | None |

The third method is the only one with no deadline. Prefer it when more than a few hosts share a key.

`get-or-create-pending` has no `--key-type` option. The new key uses the type in `auth_preferred_cipher`.

## Planned rotation with a pending key

1. Save the current entry and create the pending key.

   ```bash
   CLIENT=client.app
   umask 077
   ceph auth get "$CLIENT" -o "/root/$CLIENT.before"
   ceph auth get-or-create-pending "$CLIENT" -o "/root/$CLIENT.pending"
   ceph auth get "$CLIENT" | sed -E 's/= [A-Za-z0-9+/]+=*$/= HIDDEN/'
   ```

   Lab output (19.2.3)

   ```text
   [client.app]
   	key = REPLACE_WITH_KEY
   	pending key = REPLACE_WITH_KEY
   	caps mon = "allow r"
   	caps osd = "allow rw pool=raw namespace=app1"
   ```

2. Build a keyring file in which `key` is the **pending** key, and copy it to **all** hosts that use the entity. Do not restart anything yet.

3. Restart or remount the clients.

   The monitors accept both keys until somebody authenticates with the pending one. Then they commit it, and the old key stops working. In the lab this happened within seconds of the first use. That is why step 2 must cover all hosts before step 3 starts.

4. Verify that only one key remains, and that the application works.

   ```bash
   CLIENT=client.app
   ceph auth get "$CLIENT" | grep -c 'key ='
   ```

   Expected: `1`.

To cancel before the first use, run `ceph auth clear-pending client.app`. To finish without waiting for a client, run `ceph auth commit-pending client.app`. After a commit, the way back is `ceph auth import -i` with the saved file.

## Immediate rotation

> **STOP — CONFIRM**
> New connections with the old key fail from this moment. Have access to every host that uses the entity. Do not do this to `client.admin` without a second administrator entity that you have tested.

```bash
CLIENT=client.app
umask 077
ceph auth get "$CLIENT" -o "/root/$CLIENT.before"
ceph auth rotate "$CLIENT" -o "/root/$CLIENT.keyring"
```

The capabilities do not change. What a client with the old key then reports:

Lab output (19.2.3)

```text
-1 monclient(hunting): handle_auth_bad_method server allowed_methods [2] but i only support [2,1]
failed to fetch mon config (--no-mon-config to skip)
```

If cephadm manages the keyring file (`ceph orch client-keyring ls` shows it), it writes the new key to the hosts by itself. The client process still has to be restarted or remounted.

Rotation does not end sessions that are already open. If the key leaked, also find and block the attacker's client: `ceph tell mon.ceph-mon-01 sessions` shows the addresses, and `ceph osd blocklist add ADDRESS` blocks one.

## Rotate by replacing the entity

```bash
umask 077
ceph auth get-or-create client.app-v2 \
  mon 'allow r' osd 'allow rw pool=raw namespace=app1' -o /root/client.app-v2.keyring
```

Move the hosts one at a time from `client.app` to `client.app-v2`. When `ceph tell mon.ceph-mon-01 sessions` on each monitor shows no `client.app`, delete the old entity as described in [CephX users](cephx-users.md#delete-a-user).

## What each client needs after a rotation

| Client | Action |
|---|---|
| Kernel RBD map | Unmount, `rbd unmap`, map again |
| QEMU with librbd | Update the libvirt secret. Live-migrate or restart the guest |
| Kernel CephFS mount | Update the secret file, unmount, mount again |
| Ceph CSI | Update the Kubernetes secrets, then handle existing mounts. See [Ceph CSI security](../kubernetes/ceph-csi/security.md) |
| librados application | Restart it |
| Daemons | Do not use this page. See [CephX key migration](../sop/upgrades/cephx-key-migration.md) |

## Move to aes256k

Older releases create `aes` keys, which are affected by CVE-2025-30156. From 19.2.6, 20.2.4 and 21.2.0 on, the cluster supports `aes256k`. The order matters, because a client that cannot use the new type loses access:

1. Upgrade the cluster. cephadm rotates the daemon keys during the upgrade when it is needed.
2. Check client support. A kernel client needs Linux 7.0 or later, or a distribution kernel with the backport. User-space clients need the fixed release.
3. Rotate or replace client keys with `--key-type aes256k`.
4. Only when no `aes` key is left, remove `aes` from `auth_allowed_ciphers`.

Do not run `ceph mon set auth_allowed_ciphers aes256k` early: every client with an old key is locked out. The full procedure, with checks and the emergency way back, is in [CephX key migration](../sop/upgrades/cephx-key-migration.md).

See which work is left:

```bash
ceph health detail | grep -A5 AUTH_INSECURE
```

| Health code | What it tells you |
|---|---|
| `AUTH_INSECURE_SERVICE_TICKETS` | `auth_service_cipher` still uses the old type |
| `AUTH_INSECURE_SERVICE_KEY_TYPE` | A daemon still has an old key |
| `AUTH_INSECURE_ROTATING_SERVICE_KEY_TYPE` | Rotating service keys of the old type have not expired yet |
| `AUTH_INSECURE_CLIENT_KEY_TYPE` | The listed clients still have old keys |
| `AUTH_INSECURE_KEYS_CREATABLE` | New keys can still be created with the old type |
| `AUTH_INSECURE_KEYS_ALLOWED` | The old type is still accepted |

## Commands that look right but are not

| Command | Reality |
|---|---|
| `ceph orch daemon rotate-key` | Documented, but refused by the cephadm module in 19.2.8, 20.2.6 and 21.2.2 (`key rotation by orchestrator not supported in this release`). cephadm rotates daemon keys during an upgrade instead |
| `ceph auth wipe-rotating-service-keys` | Exists from 19.2.6 and 20.2.4. It invalidates all service tickets, so all clients and daemons must authenticate again at the same moment. The documentation advises to let the keys expire |
| `ceph auth dump-keys` | Prints all secrets of the cluster |

## Sources

- <https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/operations/user-management/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
