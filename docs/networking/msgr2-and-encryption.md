---
title: "Messenger v2 and connection modes"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Messenger v2 and connection modes

> **CAUTION** — the connection-mode options are read when a daemon starts. Changing them does not affect running daemons
> until they restart, and a mode that a client cannot speak will cut that client off.

## 1. Purpose

Explain the Ceph messenger protocols (msgr1 and msgr2), the two connection modes (`crc` and `secure`), the options that
control each, and how to check what a cluster negotiates. Encryption at rest and the CephX key format are in
[encryption in transit](../security/encryption-in-transit.md) and [CephX key migration](../sop/upgrades/cephx-key-migration.md).

## 2. Scope

Messenger bind options, connection-mode options for cluster, service, client and monitor connections, and how to read
the resulting addresses. Not covered: compression options, the RGW HTTPS endpoint (see [deploy RGW](../storage/rgw/deploy-rgw.md)),
and the dashboard certificate.

## 3. Applicable versions

Verified against the Umbrella 21.2.2 source (`src/common/options/global.yaml.in`, `src/common/options/mon.yaml.in`) and
documentation (`doc/rados/configuration/msgr2.rst`). Defaults below are the Umbrella values.

## 4. Deployment method

Any. The options are set with `ceph config set`, which stores them in the monitors' configuration database.

## 5. Prerequisites

- The cluster is healthy: see section 8.
- A list of clients and their Ceph versions, including kernel clients. Kernel clients need `ceph-common` 19.2.6+ or 20.2.4+ for
  `mount.ceph` and `rbd device map`, per the [release support matrix](../releases/release-support-matrix.md).
- A plan for when each daemon restarts, if a mode change is needed.

## 6. Required privileges

`client.admin` for `ceph config` commands.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Client supports only `crc` and the cluster allows only `secure` | Medium | That client cannot connect | Check the client list first; keep `crc` in the list while clients need it |
| Change applied but daemons not restarted | High | No effect, and a false sense of security | Restart the daemons, or check the address form after the restart |
| Mismatched modes between monitors and OSDs | Medium | Connections refused between those daemons | Set the same modes for the same class of traffic |
| Encryption cost on busy OSD hosts | Low | Higher CPU use | Measure before and after on one host |

## 8. Pre-operation health checks

```bash
ceph -s
ceph health detail
ceph config dump | grep -E 'ms_'
```

Check the client list before you change any mode.

## 9. Concepts

### Protocols and addresses

- **msgr2** is the second protocol. Monitors bind **3300** for msgr2 and **6789** for the legacy msgr1 protocol.
- **Address vectors** list both: a monitor map entry looks like `[v2:10.0.0.10:3300/0,v1:10.0.0.10:6789/0]`. Clients use v2 when possible and fall back to v1.
- Legacy clients see only the v1 address.

Bind options (defaults in the Umbrella source):

| Option | Default | Meaning |
|---|---|---|
| `ms_bind_msgr1` | true | Bind the v1 protocol address. |
| `ms_bind_msgr2` | true | Bind the v2 protocol address. |
| `ms_bind_ipv4` | true | Bind IPv4 addresses. |
| `ms_bind_ipv6` | false | Bind IPv6 addresses. Bootstrap sets it true for IPv6 networks. |

### Connection modes

Two modes exist in msgr2:

- **crc**: authentication at connect time (with CephX, mutual) and a crc32c integrity check. No encryption. An eavesdropper can read all traffic after authentication.
- **secure**: the same authentication, plus encryption of all traffic after it with AES-GCM and an integrity check.

Options and their defaults:

| Option | Default | Applies to |
|---|---|---|
| `ms_cluster_mode` | `crc secure` | Connections between Ceph daemons (intra-cluster). |
| `ms_service_mode` | `crc secure` | Connections to daemons, from clients and others. |
| `ms_client_mode` | `crc secure` | Connections from clients, in order of preference. |
| `ms_mon_cluster_mode` | `secure crc` | Monitor-to-monitor connections. |
| `ms_mon_service_mode` | `secure crc` | Connections to monitors. |
| `ms_mon_client_mode` | `secure crc` | Connections from clients to monitors, in order of preference. |

The options list the modes in order of preference. The first mode listed is preferred. A mode the other side does not
allow is refused. The option flags say `startup`, so a daemon reads them when it starts.

The monitor options are separate on purpose. Upstream says they let an administrator require more secure settings for
monitors than for the rest of the cluster.

## 10. Procedure

### Step 1 — Read the current settings

```bash
ceph config get mon ms_mon_client_mode
ceph config get osd ms_cluster_mode
ceph config get client ms_client_mode
```

`ceph config get` answers for one daemon type. Use `ceph config dump` to see all the settings in one list.

### Step 2 — Decide the target per traffic class

Write down the target for each option. The safe order is: keep `crc` in the list for any class with old clients; move
monitor client traffic to `secure crc` (already the default) when every client supports it.

### Step 3 — Set the option, scoped to the daemons it affects

```bash
ceph config set mon ms_mon_client_mode "secure crc"    # the default; shown for the syntax
```

Set the option on the scope that matches the traffic. Do not change `global` unless every daemon type and every client
class has been checked.

### Step 4 — Restart the affected daemons in a controlled order

The option takes effect at daemon start. Restart one daemon at a time, or one host at a time, with the procedures in
[restart daemons](../sop/lifecycle/restart-daemons.md) and [rolling reboot](../sop/lifecycle/rolling-reboot.md). Wait for
`active+clean` between steps for OSDs.

## 11. Expected output

Illustrative output of a read of a monitor client-mode option, values made up:

```text
Illustrative output
secure crc
```

Illustrative output of an address vector in `ceph mon dump`, values made up:

```text
Illustrative output
0: [v2:10.10.10.11:3300/0,v1:10.10.10.11:6789/0] mon.ceph-mon-01
```

## 12. Validation

```bash
ceph mon dump
ceph osd dump | grep '^osd\.' | head -3
ceph health detail
```

- Monitors list both a `v2:` and a `v1:` address, unless you disabled one of the bind options.
- After a restart, daemons rejoin and `ceph -s` shows no connection warning.
- A test client from each class connects and runs `ceph -s`.

## 13. Rollback

Set the option back to its previous value with `ceph config set` (or `ceph config rm` when it was not set before), and restart
the same daemons in the same order. Keep the `ceph config dump` output from before the change.

## 14. Escalation

- A client class is refused after a change: revert that option, then investigate the client version.
- Monitors refuse each other after a mode change: stop the change; follow [monitor quorum loss](../runbooks/mon-quorum-loss.md) if quorum is lost.
- A kernel client fails to mount after an upgrade with `aes256k` keys: see [CephX key migration](../sop/upgrades/cephx-key-migration.md) and the client version rules in the support matrix.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/rados/configuration/msgr2/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/network-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mon-config-ref/>
