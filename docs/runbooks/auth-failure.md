---
title: "Authentication failure (CephX, AUTH_BAD_CAPS, permission denied)"
doc_type: runbook
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Authentication failure (CephX, AUTH_BAD_CAPS, permission denied)

> **CAUTION** — changing capabilities or keys changes who can do what on the cluster. Widening caps to fix an error
> hides the real fault and widens the blast radius. Never fix a client error by giving it `client.admin` capabilities.

## Impact and data-loss risk

A client that cannot authenticate, or that has too few capabilities, gets `permission denied` or cannot mount, read or
write. Existing sessions can stay up while tickets are valid. The security risk is the usual one: broad caps given during
an incident often remain after it. Keys and caps are in [CephX users and caps](../security/cephx-users-and-caps.md).

## Decision tree

```mermaid
flowchart TD
  A[Client auth or permission error] --> B{Error names the cluster or daemon}
  B --> C[Check the keyring the client uses]
  C --> D{Key exists in the cluster}
  D -- no --> E[Key missing or removed. Restore it from the owner record]
  D -- yes --> F{Caps cover the operation}
  F -- no --> G[Fix the caps to the least privilege needed]
  F -- yes --> H{Clock skew or expired ticket}
  H -- yes --> I[Fix time sync. See clock skew]
  H -- no --> J[Key does not match the keyring on the client]
  G --> V[Validation]
  E --> V
  I --> V
  J --> V
```

## Diagnosis

```bash
ceph health detail | grep -E "AUTH_"
ceph auth ls
CLIENT=client.app-reader
ceph auth get $CLIENT
```

`ceph auth get` prints the key and caps. Do not paste the key into a ticket or a chat. Check only the caps line.

Check the client side. The keyring file path and name are in the client's configuration, not on the cluster:

```bash
ls -l /etc/ceph/ceph.client.app-reader.keyring
```

Compare the key on the client with the cluster: the two must be identical. Do not print the key on a shared terminal.

`Lab output (19.2.3)`: the client sees one message for an unknown user and for a wrong key. The leading monitor log tells them apart:

```text
# client side, both cases
monclient(hunting): handle_auth_bad_method server allowed_methods [2] but i only support [2,1]
[errno 13] RADOS permission denied (error connecting to the cluster)

# monitor log, user does not exist
cephx server client.rgw.lab: couldn't find entity name: client.rgw.lab
# monitor log, wrong key
cephx server client.ro:  unexpected key: req.key=... expected_key=...
```

Health codes related to auth (from the health-check reference) that you may see:

- `AUTH_BAD_CAPS`: a daemon or client has caps the cluster does not accept.
- `AUTH_INSECURE_*` codes: insecure global ID reclaim or key types are allowed. These are warnings about configuration,
  not client errors.

## Remediation

### R1 — Key missing

A deleted or renamed client cannot authenticate. Restore the key from the owner's record (the secret store), with the
same name and caps. Do not generate a new key for an existing client without the owner, because every other host using
the old key fails at the same time.

### R2 — Caps too narrow

Fix caps to the least privilege the client needs. For example, a read-only RBD client:

```bash
CLIENT=client.app-reader
ceph auth caps $CLIENT mon 'profile rbd' osd 'profile rbd-read-only pool=rbd-app'
ceph auth get $CLIENT
```

Use the profiles documented for each service (RBD, CephFS, RGW). For Kubernetes CSI, use the least-privilege caps from
the ceph-csi documentation; never `client.admin`.

> **UNVERIFIED** — the exact caps profiles in the 21.2.2 source tree for each client role. Confirm with the service's
> documentation at the release tag before you apply them.

### R3 — Key mismatch

If the key on the client differs from the cluster, the owner decides which one is correct. Replacing a key on a live
client breaks it until the new key is in place on every host that uses it. Coordinate the change; see
[key rotation](../security/key-rotation.md).

### R4 — Clock skew

If the error is `unable to authenticate` with a time-related message, check [clock skew](clock-skew.md) first.

### R5 — Insecure configuration warnings

`AUTH_INSECURE_*` codes come with a supported migration path. Work through them in a planned window; the cephx key
migration SOP describes the steps. Do not mute them to clear the health status.

## Validation

```bash
ceph health detail | grep AUTH_               # nothing for the fault you fixed
ceph auth get client.app-reader               # caps match the plan
```

From the client, run one operation that needs the caps (for example, `rbd ls` with the reader keyring), using a test
image or pool.

## Escalation

- A client needs caps the owner has not approved.
- A key appears in a log, a ticket or a shared place: rotate it under the key rotation SOP, and record the exposure.
- Authentication fails for every client at once: this is a monitor or time problem; see [mon quorum loss](mon-quorum-loss.md).

## Official references

- <https://docs.ceph.com/en/umbrella/rados/operations/user-management/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
- <https://docs.ceph.com/en/umbrella/rados/troubleshooting/troubleshooting-mon/>
