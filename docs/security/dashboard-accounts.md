---
title: "Dashboard accounts, roles and login policy"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 docs; lab output from 19.2.3)"
deployment: "any"
verified: "2026-12-23"
---

# Dashboard accounts, roles and login policy

Dashboard accounts exist only in the dashboard and its REST API. They have no CephX key, so removing one does not
touch any client. For setting up the dashboard itself, see the [dashboard page](../monitoring/dashboards.md).

> **CAUTION** — every command here changes dashboard accounts or the login policy. Reading an account with
> `ac-user-show` prints its password hash. Do not paste that output into a ticket.

Commands need a CephX entity with `mgr 'allow *'`, normally `client.admin`. Passwords are read from a file, never from the
command line. Remove the file after use. Upstream reference: [dashboard](https://docs.ceph.com/en/umbrella/mgr/dashboard/).

## Create an account

```bash
umask 077
DASH_USER=alice
PWFILE=$(mktemp)
read -rs -p 'Password: ' PW; printf '%s' "$PW" > "$PWFILE"; unset PW
ceph dashboard ac-user-create --pwd_update_required "$DASH_USER" -i "$PWFILE" read-only
rm -f "$PWFILE"
```

With `--pwd_update_required` the person must choose a new password at the first login. Add `--force-password` only with
a written reason: it skips the password policy.

Lab output (19.2.3), when the password breaks the policy

```text
Error EINVAL: Password is too weak.
```

The successful command prints the account as JSON, **including the bcrypt hash**. Do not paste it.

## Change, disable and delete

| Task | Command | Impact |
|---|---|---|
| List accounts | `ceph dashboard ac-user-show` | SAFE. Prints hashes |
| Show one, with roles and `enabled` | `ceph dashboard ac-user-show alice` | SAFE. Prints the hash |
| Set roles (replaces all) | `ceph dashboard ac-user-set-roles alice read-only pool-manager` | CAUTION |
| Add or remove a role | `ceph dashboard ac-user-add-roles alice pool-manager`, `ac-user-del-roles alice pool-manager` | CAUTION |
| New password | `ceph dashboard ac-user-set-password alice -i FILE` | CAUTION |
| Disable at once | `ceph dashboard ac-user-disable alice` | CAUTION |
| Enable, also after a lockout | `ceph dashboard ac-user-enable alice` | CAUTION |
| Delete | `ceph dashboard ac-user-delete alice` | CAUTION |

When a person leaves, disable the account first, then delete it after your audit period.

## Roles

Built-in roles, from the upstream role list:

| Built-in role | Can do |
|---|---|
| `administrator` | Full permissions for all security scopes. |
| `read-only` | Read permission for all security scopes except the settings scopes. |
| `block-manager` | Full permissions for the RBD image and mirroring scopes. |
| `pool-manager` | Full permissions for the pool scope. |

The upstream page lists more roles (for RGW, CephFS, NFS and the cluster). Check `ceph dashboard ac-role-show` for the
exact scopes on your release.

### Custom role

A role is a set of scopes with permissions (`read`, `create`, `update`, `delete`):

```bash
ceph dashboard ac-role-create pool-viewer 'Pools and images, read only'
ceph dashboard ac-role-add-scope-perms pool-viewer pool read
ceph dashboard ac-role-add-scope-perms pool-viewer rbd-image read
ceph dashboard ac-user-set-roles alice pool-viewer
ceph dashboard ac-role-show pool-viewer
```

In the lab, an account with this role got HTTP 200 from `/api/pool` and HTTP 403 from `/api/osd`. That observation has no
captured output in this handbook; repeat it on your release.

## Password policy

The policy checks new passwords. The upstream page lists the `set-pwd-policy-*` settings. Check the current values on your
release before you change them: the defaults are not stated in the 21.2.2 docs.

A stricter baseline:

```bash
ceph dashboard set-pwd-policy-min-length 14
ceph dashboard set-pwd-policy-check-username-enabled true
ceph dashboard set-pwd-policy-check-exclusion-list-enabled true
```

The policy applies to new passwords. `--force-password` skips it.

> **UNVERIFIED** — password expiry. The upstream page gives the expiry as a field of `ac-user-create`
> (`<pwd_expiration_date>`). No `set-user-pwd-expiration-span` command appears in the 21.2.2 docs. Check
> `ceph dashboard` help on your release before you plan expiry.

## Lockout

The upstream page says the dashboard locks an account after repeated failed logins, and that the number of attempts can be
read and set:

```bash
ceph dashboard get-account-lockout-attempts
ceph dashboard set-account-lockout-attempts 5
ceph dashboard ac-user-enable alice
```

Setting the value to `0` turns lockout off. The upstream page says that makes accounts easier to attack; do not use it.

> **UNVERIFIED** — the default number of attempts. The 21.2.2 docs do not state it. Read it with
> `get-account-lockout-attempts` on your cluster.

A locked account gives the same `invalid_credentials` answer as a wrong password, even with the correct one. Check
`"enabled": false` in `ac-user-show` before you reset a password. Keep two administrator accounts. If every administrator is
locked out, use the CLI on a host with the admin keyring: `ac-user-enable`, then `ac-user-set-password`.

## Sessions and audit

| Setting | Command | Recommendation |
|---|---|---|
| Audit log of API calls | `ceph dashboard set-audit-api-enabled true` | Turn it on. |
| Request payloads in the audit log | `ceph dashboard set-audit-api-log-payload` | Restrict who can read the log. |

```bash
ceph dashboard set-audit-api-enabled true
ceph log last 20 info audit
```

> **UNVERIFIED** — the token lifetime setting. No `set-jwt-token-ttl` command appears in the 21.2.2 docs. Look it up in
> the dashboard help on your release before you change it.

## Single sign-on

| Protocol | Command | Notes |
|---|---|---|
| SAML 2.0 | `ceph dashboard sso setup saml2 <base_url> <idp_metadata> …` | The account must already exist in the dashboard with the same name. Needs the SAML library in the manager image. |
| OAuth 2.0 | `ceph dashboard sso enable oauth2` | The upstream page ties it to the cephadm `mgmt-gateway` and `oauth2-proxy` services. |

Keep one local administrator account for the day the identity provider is down. `ceph dashboard sso disable` returns to
local logins.

> **UNVERIFIED** — SSO was not run in the lab, because it needs an identity provider. Test it with a second administrator
> session open.

## Related

- [Hardening](hardening.md) for the dashboard entries in the deployment checklist.
- [Authentication and permission troubleshooting](auth-troubleshooting.md) for dashboard login errors.
- [Dashboard](../monitoring/dashboards.md) for TLS and access.
