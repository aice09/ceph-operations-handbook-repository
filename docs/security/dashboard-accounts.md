---
title: "Dashboard accounts, roles and login policy"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Dashboard accounts, roles and login policy

These accounts exist only in the dashboard and its REST API. They have no CephX key. For setup of the dashboard itself, see [Dashboard](../monitoring/dashboard.md).

All commands need a CephX entity with `mgr 'allow *'`, normally `client.admin`. Passwords are read from a file, never from the command line. Do not leave that file on the host.

## Create an account

```bash
umask 077
DASH_USER=alice
PWFILE=$(mktemp)
read -rs -p 'Password: ' PW; printf '%s' "$PW" > "$PWFILE"; unset PW
ceph dashboard ac-user-create "$DASH_USER" -i "$PWFILE" read-only --pwd_update_required
rm -f "$PWFILE"
```

With `--pwd_update_required` the person must choose a new password at the first login.

Lab output (19.2.3), when the password breaks the policy

```text
Error EINVAL: Password is too weak.
```

The successful command prints the account as JSON, **including the bcrypt hash**. Do not paste it.

## Change, disable and delete

| Task | Command | Impact |
|---|---|---|
| List accounts | `ceph dashboard ac-user-show` | SAFE |
| Show one, with roles and `enabled` | `ceph dashboard ac-user-show alice` | SAFE. Prints the hash |
| Set roles (replaces all) | `ceph dashboard ac-user-set-roles alice read-only pool-manager` | CAUTION |
| Add or remove a role | `ceph dashboard ac-user-add-roles alice pool-manager`, `ac-user-del-roles` | CAUTION |
| New password | `ceph dashboard ac-user-set-password alice -i FILE` | CAUTION |
| Disable at once | `ceph dashboard ac-user-disable alice` | CAUTION |
| Enable, also after a lockout | `ceph dashboard ac-user-enable alice` | CAUTION |
| Delete | `ceph dashboard ac-user-delete alice` | CAUTION |

When a person leaves, disable first, then delete after your audit period.

## Roles

| Built-in role | Can do |
|---|---|
| `administrator` | Everything |
| `read-only` | Read all scopes except `dashboard-settings` and `config-opt` |
| `block-manager` | RBD images, mirroring, iSCSI |
| `rgw-manager` | RGW |
| `cluster-manager` | Hosts, OSDs, monitors, managers, configuration |
| `pool-manager` | Pools |
| `cephfs-manager` | CephFS |
| `ganesha-manager` | NFS |
| `smb-manager` | SMB. Only in 20.2 and later |

`read-only` includes the `user` scope, so a read-only account can list the other accounts. Use a custom role for people outside the team.

### Custom role

A role is a list of scopes with permissions (`read`, `create`, `update`, `delete`):

```bash
ceph dashboard ac-role-create pool-viewer 'Pools and images, read only'
ceph dashboard ac-role-add-scope-perms pool-viewer pool read
ceph dashboard ac-role-add-scope-perms pool-viewer rbd-image read
ceph dashboard ac-user-set-roles alice pool-viewer
ceph dashboard ac-role-show pool-viewer
```

In the lab, an account with this role got HTTP 200 from `/api/pool` and HTTP 403 from `/api/osd`.

## Password policy

| Setting | Default (19.2.3) | Set with |
|---|---|---|
| Policy enabled | true | `ceph dashboard set-pwd-policy-enabled` |
| Check the length | true | `set-pwd-policy-check-length-enabled` |
| Minimum length | 8 | `set-pwd-policy-min-length` |
| Refuse the old password | true | `set-pwd-policy-check-oldpwd-enabled` |
| Refuse the user name | false | `set-pwd-policy-check-username-enabled` |
| Refuse listed words | false | `set-pwd-policy-check-exclusion-list-enabled` |
| Check complexity | false | `set-pwd-policy-check-complexity-enabled` |
| Minimum complexity score | 10 | `set-pwd-policy-min-complexity` |
| Refuse sequences, repeated characters | false | `set-pwd-policy-check-sequential-chars-enabled`, `…-repetitive-chars-enabled` |
| Password expiry in days | 0 (never) | `ceph dashboard set-user-pwd-expiration-span` |

A stricter baseline:

```bash
ceph dashboard set-pwd-policy-min-length 14
ceph dashboard set-pwd-policy-check-username-enabled true
ceph dashboard set-pwd-policy-check-exclusion-list-enabled true
```

The policy applies to new passwords only. `--force-password` skips it.

## Lockout

After 10 failed logins the account is disabled:

```bash
ceph dashboard get-account-lockout-attempts
ceph dashboard set-account-lockout-attempts 5
ceph dashboard ac-user-enable alice
```

A locked account gives the same `invalid_credentials` answer as a wrong password, even with the correct one. Check `"enabled": false` in `ac-user-show` before you reset a password. Lockout also lets anybody who can reach the login page disable a known account, so keep the dashboard on the management network and have two administrator accounts. The value `0` turns lockout off. Do not use it.

If every administrator is locked out, use the CLI on a host with the admin keyring: `ac-user-enable`, then `ac-user-set-password`.

## Sessions and audit

| Setting | Default | Recommendation |
|---|---|---|
| Token lifetime: `ceph dashboard set-jwt-token-ttl` | 28800 s (8 h) | 3600 for administrators in shared rooms |
| Audit log of API calls: `ceph dashboard set-audit-api-enabled` | false | `true` |
| Request content in the audit log: `ceph dashboard set-audit-api-log-payload` | true | Leave it on, but restrict access to the log |

```bash
ceph dashboard set-audit-api-enabled true
ceph log last 20 info audit
```

## Single sign-on

| Protocol | Releases | Notes |
|---|---|---|
| SAML 2.0: `ceph dashboard sso setup saml2` | All three | Needs `python3-saml` in the manager image. The account must exist in the dashboard with the same name |
| OAuth 2.0: `ceph dashboard sso enable oauth2` | 20.2 and later | Works only behind the cephadm services `mgmt-gateway` and `oauth2-proxy`. If the proxy service fails, SSO is disabled |

Keep one local administrator account for the day the identity provider is down. `ceph dashboard sso disable` returns to local logins.

> **UNVERIFIED** — SSO was not run in the lab, because it needs an identity provider. Test it with a second administrator session open.

## Sources

- <https://docs.ceph.com/en/umbrella/mgr/dashboard/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/oauth2-proxy/>
