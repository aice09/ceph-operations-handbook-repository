---
title: "Authentication and permission troubleshooting"
doc_type: reference
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 docs; messages observed on 19.2.3)"
deployment: "any"
verified: "2026-12-23"
---

# Authentication and permission troubleshooting

> **SAFE** — every command on this page reads state. The debug change in the last section is CAUTION while it runs.

This page translates an error message into its cause. For a cluster-wide authentication outage, use the
[authentication failure runbook](../runbooks/auth-failure.md). For the caps and key model, see
[CephX users and caps](cephx-users-and-caps.md).

## First decision

```mermaid
flowchart TD
    a["Client reports an error"] --> b{"Can it reach the monitors?"}
    b -->|"Timeout, no auth message"| net["Network or mon_host. Not a key problem"]
    b -->|"handle_auth_bad_method"| c{"only support list"}
    c -->|"2 and 1"| wrong["Key wrong, entity deleted, or no mon capability"]
    c -->|"1 only"| none["No keyring file found or not readable"]
    b -->|"Connects, then EACCES or EPERM"| caps["Key is good. Capability is missing"]
    b -->|"Connects, then hangs"| hang["No OSD capability for the pool, or PGs are inactive"]
```

## CephX messages

The messages below were observed in a 19.2.3 lab run. The cause and fix columns come from the upstream docs and the
command tables.

| Message | Cause | Check | Fix |
|---|---|---|---|
| `handle_auth_bad_method server allowed_methods [2] but i only support [2,1]` and `[errno 13] RADOS permission denied` | The keyring was found but the monitor rejects it: old key, deleted entity, wrong name, or the entity has no `mon` capability | `ceph auth get client.X` as admin. Compare the key in the client's file (see below) | Distribute the current keyring, or add `mon 'allow r'` |
| `unable to find a keyring on …`, `disabling cephx`, `but i only support [1]` | No keyring file, or the process cannot read it | `ls -l /etc/ceph`, run as the same user as the application | Install the file, set owner and mode |
| `Error EACCES: access denied` | The `mon` or `mgr` capability does not allow this command | `ceph auth get client.X` | Add the needed capability |
| `(1) Operation not permitted` from `rbd` or `rados` | The `osd` capability does not match the pool or namespace | Compare `pool=` and `namespace=` with the request | Correct the capability. Restate all of them |
| `rados ls` or `ceph -s` hangs with no message | No `osd` capability at all: the client retries. Also seen with inactive PGs | `ceph health detail`, then the capability | Add the capability, or repair the PGs |
| `Error EINVAL: key for client.X exists but cap mon does not match` | `get-or-create` with other capabilities than the stored ones | `ceph auth get client.X` | `ceph auth caps`, with all capabilities |
| `Error ENOENT: failed to find client.X in keyring` | The entity does not exist | `ceph auth ls` | Create it, or `ceph auth import` a saved copy |
| CephFS: mount works, write gives `Operation not permitted` | The OSD capability does not cover the write, while the MDS capability says `rw`. Typical after a second `fs authorize` for the same client | `ceph auth get client.X` | See [CephX users](cephx-users-and-caps.md#cephfs-client-for-one-directory) |
| CephFS: write gives `Permission denied` | The MDS capability does not cover the path, or POSIX permissions | MDS `path=` and `ls -ln` | Correct the path or the file mode |

The number in the first message is the authentication method: `2` is CephX, `1` is none.

## Test one client without touching the application

```bash
CLIENT_ID=vmhost
KEYRING=/etc/ceph/ceph.client.vmhost.keyring
timeout 15 ceph health --id "$CLIENT_ID" --keyring "$KEYRING"
timeout 15 rbd ls vms --id "$CLIENT_ID" --keyring "$KEYRING"
ls -l "$KEYRING"
```

Use `--id vmhost` or `--name client.vmhost`. `--id client.vmhost` looks for `client.client.vmhost`.

Compare keys without printing them. Both sums must match:

```bash
CLIENT_ID=vmhost
KEYRING=/etc/ceph/ceph.client.vmhost.keyring
ceph auth print-key "client.$CLIENT_ID" | sha256sum
ceph-authtool "$KEYRING" -n "client.$CLIENT_ID" -p | tr -d '\n' | sha256sum
```

Different sums mean that the client has an old key. The `-p` (print key) option is documented in the `ceph-authtool` man
page of the 21.2.2 source tree.

## Problems that look like a wrong key

| Symptom | Real cause | Check |
|---|---|---|
| Fails on one host only | Clock skew. Tickets are valid for a limited time | `chronyc tracking`, `ceph time-sync-status` |
| Worked for an hour after a change, then failed | Tickets last `auth_service_ticket_ttl`, which defaults to one hour. The change you made earlier is the cause | `ceph config get mon auth_service_ticket_ttl` |
| Kernel mount fails after the migration to `aes256k`, user-space tools work | The kernel may not know the new key type. **UNVERIFIED** for your kernel: check `uname -r` and `dmesg` | See [CephX key migration](../sop/upgrades/cephx-key-migration.md) |
| Fails since a node was fenced | The client address is on the blocklist | `ceph osd blocklist ls` |
| An OSD does not start after its disk was moved or its key rotated | The key in the OSD directory differs from the monitor's | `ceph auth get osd.N`, `cephadm logs --name osd.N` |
| Old clients fail after hardening | They do not reclaim their global ID securely. The warning is `AUTH_INSECURE_GLOBAL_ID_RECLAIM` | `ceph health detail`. See [health checks](https://docs.ceph.com/en/umbrella/rados/operations/health-checks/) |

## Dashboard and RGW

| Message | Cause | Check or fix |
|---|---|---|
| Dashboard login fails with `invalid_credentials` | Wrong password **or** locked account. The answer is the same | `ceph dashboard ac-user-show NAME`, look at `enabled`. Then `ceph dashboard ac-user-enable NAME`. See [dashboard accounts](dashboard-accounts.md) |
| Dashboard shows an error on RGW pages only | The dashboard's RGW user has a wrong key | `ceph dashboard set-rgw-credentials` |
| S3 `403 AccessDenied` | The request was refused by a policy, ACL or ownership rule | Check the bucket policy. See [RGW identity and policies](rgw-identity-and-policies.md) |
| S3 `403 UserSuspended` | The user is suspended | `radosgw-admin user enable --uid=NAME` after the owner confirms |
| S3 `403 RequestTimeTooSkewed` | The client clock is too far from the gateway clock | `chronyc tracking` on the client |

> **UNVERIFIED** — S3 `403 InvalidAccessKeyId` and `SignatureDoesNotMatch`. They are common S3 errors, but they do not
> appear in the 21.2.2 RGW error table. Test a request against one gateway directly to see what your release returns.

## More detail from the client

```bash
ceph -s --id vmhost --debug-auth 20 --debug-monc 20 2>&1 | grep -iE 'auth|key' | tail -20
```

On the monitor side, raise the level for a short time and put it back. This is CAUTION: the debug output fills the log
quickly.

```bash
ceph tell mon.ceph-mon-01 config set debug_auth 20/20
sleep 30
ceph tell mon.ceph-mon-01 config set debug_auth 1/5
```

Debug logs can contain key material. Do not attach them to public tickets.

## Related

- [Authentication failure runbook](../runbooks/auth-failure.md) for a cluster-wide outage.
- [CephX users and caps](cephx-users-and-caps.md), [key rotation](key-rotation.md).
- [Config and auth cheatsheet](../cheatsheets/config-and-auth.md).

## Sources

- <https://docs.ceph.com/en/umbrella/rados/operations/user-management/>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/log-and-debug/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/cephfs/client-auth/>
