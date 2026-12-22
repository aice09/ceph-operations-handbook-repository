---
title: "CephX key migration to aes256k"
doc_type: sop
classification: CRITICAL
applies_to: "Squid 19.2.6+, Tentacle 20.2.4+, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephX key migration to aes256k

> **CRITICAL** — a mistake locks daemons, clients or administrators out of the cluster. No data is destroyed, but the
> outage can be total. Work slowly and keep a second admin key.

## 1. Purpose

Finish the fix for CVE-2025-30156. Upgrading adds the new key type `aes256k`; you are only protected once the old `aes`
keys are replaced and no longer accepted.

## 2. Scope

Daemon, admin and client keys, and the monitor cipher settings. Routine rotation is in
[key rotation](../../security/key-rotation.md); Kubernetes secrets in
[CSI security](../../kubernetes/ceph-csi/security.md).

> **`ceph auth rotate-pending` is not in any release.** The `latest` documentation uses it in this procedure, but as of
> 2026-12-22 the command exists only on the `main` branch, not in 19.2.8, 20.2.6 or 21.2.2. The steps below use commands
> that exist in those releases.

## 3. Applicable versions

19.2.6+, 20.2.4+, 21.2.x. **Every** daemon must already run a fixed version. If you are on 19.2.6+ and plan to move to
Tentacle, go to 20.2.4 or later only.

## 4. Deployment method

| Work | cephadm | Packages |
|---|---|---|
| Allow both key types | Automatic during upgrade | Usually automatic; verify |
| Rotate mon, mgr, OSD, MDS keys | Automatic during upgrade | **Manual** |
| Set `auth_service_cipher` | Automatic at the end of the upgrade | **Manual** |
| Rotate client keys, `client.admin` included | **Manual** | **Manual** |
| Stop accepting `aes` | **Manual** | **Manual** |

## 5. Prerequisites

- [Upgrade](README.md) complete: `ceph versions` shows one version.
- An inventory of every client key and where it is stored: hosts, hypervisors, Kubernetes Secrets, backup tools.
- For every kernel client, the kernel version. `aes256k` needs
  [Linux 7.0 or a backport](../../releases/release-support-matrix.md#kernel-clients) and `ceph-common` 19.2.6+/20.2.4+.
- Root shell on a monitor host, for the emergency path.

## 6. Required privileges

`client.admin`; root on monitor and client hosts.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| `client.admin` lost | Low | No administration | Backup admin key, step 4 |
| Kernel client cannot use the new key | High on older distributions | Mounts and maps fail at the next reconnect | Leave that client on `aes`; do not do step 7 yet |
| OSD key changed in the keyring only | Medium (packages) | OSD fails after the next reboot | Update the BlueStore label too, step 2 |
| `aes` disabled too early | Medium | Remaining `aes` users locked out | Gate before step 7 |

## 8. Pre-operation health checks

```bash
ceph versions
ceph health detail | grep -A20 AUTH_
ceph mon dump | grep auth_
```

The auth lines of `ceph mon dump` should show `auth_allowed_ciphers` containing both `aes` and `aes256k`.

## 9. Procedure

### Step 1 — Allow both types

```bash
ceph mon set auth_allowed_ciphers aes,aes256k           # only if the check above did not show both
```

### Step 2 — Daemon keys (package-based only)

On cephadm, the upgrade rotates these keys; skip to step 3. If `AUTH_INSECURE_SERVICE_KEY_TYPE` is still raised
afterwards, do not use `ceph orch daemon rotate-key`: 21.2.2 rejects it
([why](../../security/key-rotation.md#orchestrator-rotate-key-not-available-in-2122)). Read the `cephadm` log
(`ceph log last 100 debug cephadm`) for the failed rotation and escalate before rotating cephadm-managed keys by hand.

Monitors share one key. Rotate it with the full quorum present, keep the file safe, then restart monitors one by one:

```bash
umask 077
ceph quorum_status -f json | jq -c '.quorum_names'       # all of them
ceph auth rotate --key-type=aes256k mon. > mon.keyring
sudo systemctl restart ceph-mon@ceph-mon-01              # one at a time, wait for quorum
```

A monitor that was out of quorum needs that key copied into its own keyring file by hand.

Then each mgr, MDS and OSD, one at a time. For an OSD check `ceph osd ok-to-stop` first:

```bash
TYPE=osd; ID=12; DATA=/var/lib/ceph/$TYPE/ceph-$ID
ceph osd ok-to-stop $ID
sudo systemctl stop ceph-$TYPE@$ID
ceph osd down $ID                                        # OSD only
ceph auth rotate --key-type=aes256k $TYPE.$ID > new.keyring
sudo ceph-authtool --import-keyring new.keyring $DATA/keyring
```

`ceph auth rotate` retires the old key at once, which is why the daemon is stopped first.

For OSDs made by ceph-volume, also update the label. Activation at boot rewrites the keyring **from the label**, so a
stale label breaks the OSD at the next reboot, weeks later:

```bash
DEV=$(sudo ceph-volume lvm list $ID --format json | jq -r '.[][] | select(.type=="block") | .lv_path')
sudo ceph-bluestore-tool --dev $DEV set-label-key --key osd_key \
  -v "$(ceph-authtool new.keyring -n osd.$ID --print-key)"
sudo ceph-bluestore-tool --dev $DEV show-label | grep osd_key    # must be the key itself, not a file path
```

For an encrypted OSD (`ceph.encrypted=1`) use `/dev/mapper/` plus the block entry's `lv_uuid` instead of `lv_path`.
The value passed to `-v` must be the key: the 21.2.2 documentation passes the keyring path here, which writes a broken
label (corrected on `main`).

```bash
sudo systemctl start ceph-$TYPE@$ID
shred -u new.keyring
```

### Step 3 — Service tickets

```bash
ceph health detail | grep AUTH_INSECURE_SERVICE_KEY_TYPE || echo "daemon keys done"
ceph mon set auth_service_cipher aes256k                 # only when the line above says done
```

`AUTH_INSECURE_ROTATING_SERVICE_KEY_TYPE` clears by itself within a few hours as old service keys expire. Do not wipe
them early with `ceph auth wipe-rotating-service-keys` unless you have a reason to hurry.

### Step 4 — A second way in, before touching client.admin

```bash
umask 077
ceph auth get-or-create client.admin-backup mon 'allow *' > client.admin-backup.keyring
ceph -n client.admin-backup -k ./client.admin-backup.keyring auth ls > /dev/null && echo backup works
```

### Step 5 — Rotate client.admin

> **STOP — CONFIRM**
>
> - [ ] The backup key was just tested and is stored on a second host.
> - [ ] You have the list of hosts and tools that use `client.admin`.
> - [ ] A second operator is watching.

Make new keys `aes256k` by default, then create a *pending* key. Both keys work until the new one is first used, so copy
the new key everywhere **before** using it anywhere:

```bash
umask 077
ceph mon set auth_preferred_cipher aes256k
ENTITY=client.admin
NEW=$(ceph auth get-or-create-pending $ENTITY --format json | jq -r '.[0].pending_key')
ceph-authtool -C ./new.keyring -n $ENTITY --add-key "$NEW"
```

Import `new.keyring` on each host, then commit from one of them:

```bash
sudo ceph-authtool --import-keyring ./new.keyring /etc/ceph/ceph.client.admin.keyring
ceph fsid                                                # first use commits the new key
ceph auth commit-pending client.admin                    # explicit, harmless if already done
```

`auth_preferred_cipher` also applies to keys created from now on. For a client that cannot use `aes256k`, create the key
with `--key-type aes`.

### Step 6 — Other client keys

```bash
ceph health detail | grep 'entity client\.'
```

| Client | Method |
|---|---|
| One host, can use `aes256k` | Pending key, as in step 5 |
| Many hosts with one key | The first host to use the pending key locks the others out at their next login. Create a **second user** with the same caps, move hosts one by one, then remove the old user |
| Kernel too old | Keep `aes`. Mute: `ceph health mute AUTH_INSECURE_CLIENT_KEY_TYPE 8w` and plan the kernel update |

An established session survives a key change; the failure appears at the next reconnect. So remount or reconnect each
client now and prove that it works.

### Step 7 — Stop accepting aes

> **STOP — CONFIRM**
>
> - [ ] `AUTH_INSECURE_CLIENT_KEY_TYPE` and `AUTH_INSECURE_SERVICE_KEY_TYPE` are clear, **not muted**.
> - [ ] `client.admin` works with its new key on two hosts.
> - [ ] Every client was reconnected after its key changed.
> - [ ] You can edit `ceph.conf` on a monitor host.

```bash
ceph health detail --format json | jq '.checks | keys'
ceph mon set auth_allowed_ciphers aes256k
ceph auth rm client.admin-backup
```

## 10. Expected output

Lab output (19.2.3), pending-key behaviour. After the new key is used once, the old key is refused:

```text
old ok
new ok
old denied
new ok
```

## 11. Validation

```bash
ceph mon dump | grep auth_            # allowed, preferred and service cipher all aes256k
ceph health detail | grep AUTH_ || echo "no auth warnings"
ceph orch ps | grep -v running        # cephadm
```

Reboot one OSD host in a maintenance window: this is the only real test of the BlueStore labels.

## 12. Rollback

- Pending key not used yet: `ceph auth clear-pending ENTITY`.
- Old key values cannot be brought back with `rotate`; distribute the new key instead.
- `aes` disabled too early but admin still works: `ceph mon set auth_allowed_ciphers aes,aes256k`.
- **Admin locked out:** on every monitor host add this to the local `ceph.conf`, restart the monitors, repair the setting,
  then remove it. The cluster raises `AUTH_EMERGENCY_CIPHERS_SET` while it is present.

```ini
[mon]
mon_auth_emergency_allowed_ciphers = aes,aes256k
```

## 13. Escalation

Monitors lose quorum, or several daemons fail with authentication errors: stop rotating and follow
[auth failure](../../runbooks/auth-failure.md).

## 14. Post-operation checks

- CVE-2026-50152 exposed monitor config-key secrets to any `mon allow r` user. On cephadm, also rotate the cluster SSH
  key; consider LUKS and dashboard secrets.
- Destroy all temporary keyring files. Update the key inventory.

## 15. Official references

- <https://docs.ceph.com/en/latest/security/CVE-2025-30156/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://github.com/ceph/ceph/blob/v21.2.2/src/mon/MonCommands.h>
