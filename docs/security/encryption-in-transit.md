---
title: "Encryption in transit: msgr2 secure mode, RGW TLS, dashboard TLS"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Encryption in transit: msgr2 secure mode, RGW TLS, dashboard TLS

> **CAUTION** — restricting connection modes or changing TLS certificates can disconnect clients and daemons at once.
> Change one plane at a time, keep the old setting ready to restore, and check every client type before the change.

Three planes carry data or credentials over the network. Each has its own setting:

| Plane | Protocol | Setting |
|---|---|---|
| Ceph daemons and clients (RADOS) | msgr2 with CephX | `ms_*_mode` options |
| S3 and Swift HTTP | TLS on the RGW frontend | `rgw_frontends` `ssl_*` options or the cephadm RGW spec |
| Dashboard and Prometheus-facing HTTP | TLS on the mgr | `ceph dashboard set-ssl-certificate` and friends |

Network placement (which network carries which traffic) is in [network design](../networking/network-design.md) and
[msgr2 and encryption](../networking/msgr2-and-encryption.md). This page covers the security settings.

## 1. msgr2 connection modes

msgr2 is the current messenger protocol. `ms_bind_msgr2` defaults to `true`. The monitors listen on port 3300 for msgr2
(`ceph mon enable-msgr2` enables the protocol on that port).

Two modes exist: `crc` (checksums only, no encryption) and `secure` (AES-GCM encryption and integrity, from Nautilus).
The options take a list in order of preference.

| Option | Default in 21.2.2 | Applies to |
|---|---|---|
| `ms_client_mode` | `crc secure` | Clients connecting to the cluster |
| `ms_cluster_mode` | `crc secure` | Traffic between Ceph daemons (intra-cluster) |
| `ms_service_mode` | `crc secure` | Permitted modes for connections to daemons |
| `ms_mon_client_mode` | `secure crc` | Clients connecting to monitors |
| `ms_mon_cluster_mode` | `secure crc` | Monitor-to-monitor and monitor-to-daemon traffic |
| `ms_mon_service_mode` | `secure crc` | Permitted modes for connections to monitors |
| `ms_compress_secure` | `false` | Compression in secure mode |

Read the defaults carefully. In the default lists for daemons and clients, `crc` comes first, so a peer that supports both
uses `crc` unless the list is changed. Monitor defaults put `secure` first. The option text says "modes listed first are
preferred".

To require encryption between daemons and clients, list only `secure`:

```bash
ceph config set global ms_cluster_mode secure
ceph config set global ms_service_mode secure
ceph config set global ms_client_mode secure
```

Before you do this:

- Every client must support msgr2 secure mode. Kernel clients, older `librados` bindings and third-party tools can be
  left out. Check their versions in the [compatibility matrix](../releases/release-support-matrix.md) and the CSI notes.
- Existing sessions are not expected to switch mode until they reconnect. **UNVERIFIED** — how open connections are
  treated when the option changes. Check the monitor and
  messenger source (not in this snapshot) or test on a non-production cluster.
- Keep the `crc secure` default on clusters that still have clients that cannot negotiate secure mode.

`ms_mon_*` defaults already prefer `secure`. Restricting them to `secure` only is stricter; test it with every
monitor-facing client.

Check what a daemon is using:

```bash
ceph config show osd.12 ms_cluster_mode
ceph config get mon ms_mon_client_mode
```

## 2. RGW TLS

RGW serves HTTPS on the beast frontend. The options are documented on the [frontends page](https://docs.ceph.com/en/umbrella/radosgw/frontends/):

- `port` and `ssl_port` set the listeners. The default frontend is `beast port=7480`.
- `ssl_certificate` and `ssl_private_key` point at PEM files. If `ssl_private_key` is omitted, the certificate file must
  contain the key too.

For cephadm, use the RGW service spec. `ssl: true` enables TLS. The certificate can be inline (`ssl_cert`, `ssl_key`)
or managed by the certificate manager (`certificate_source`). The upstream example for inline PEM:

```yaml
service_type: rgw
service_id: photos
spec:
  ssl: true
  certificate_source: inline
  ssl_cert: |
    -----BEGIN CERTIFICATE-----
    REPLACE_WITH_LEAF_CERTIFICATE_PEM
    -----END CERTIFICATE-----
  ssl_key: |
    REPLACE_WITH_PRIVATE_KEY_PEM_CONTENT
```

Keep real keys out of Git. Use the certificate manager where possible (see
[certificate renewal](../sop/lifecycle/certificate-renewal.md) and `ceph orch certmgr cert ls`).

The older `rgw_frontend_ssl_certificate` field is **deprecated**: it still works but needs a combined PEM bundle that
includes the unencrypted private key. Migrate to `ssl_cert` and `ssl_key`.

If a load balancer terminates TLS in front of RGW, set `rgw_trust_forwarded_https` so RGW accepts server-side
encryption headers that arrived over HTTPS through the proxy. Leave it false otherwise. See
[encryption at rest](encryption-at-rest.md).

## 3. Dashboard TLS

The dashboard runs in the `mgr` and serves HTTPS. Set a certificate and key with:

```bash
ceph dashboard set-ssl-certificate -i dashboard.crt
ceph dashboard set-ssl-certificate-key -i dashboard.key
```

Per-host certificates use a name argument (`ceph dashboard set-ssl-certificate <name> -i <file>`). The port is
`mgr/dashboard/ssl_server_port`. Disabling TLS is `ceph config set mgr mgr/dashboard/ssl false`; do not do that on a
network that carries credentials. Upstream: [dashboard](https://docs.ceph.com/en/umbrella/mgr/dashboard/).

Certificate files come from a PKI. Read them from disk, never type them into a shell command. Use `-i` with a
mode-600 file and delete the file when done.

## 4. Certificate lifetime

Certificates expire silently until a client refuses them. The shipped alerts `CephCertificateWarning` and
`CephCertificateError` fire on the cephadm health checks `CEPHADM_CERT_WARNING` and `CEPHADM_CERT_ERROR`; see [alerts](../monitoring/alerts.md).
Renewal steps are in [certificate renewal](../sop/lifecycle/certificate-renewal.md).

## 5. What is not encrypted

- msgr1 (legacy) traffic carries no encryption. `ms_bind_msgr2` defaults to true. Whether msgr1 can be fully turned off is not covered on this page.
- Metrics endpoints (prometheus module, ceph-exporter) use HTTP unless you put TLS in front of them. Restrict them to the
  monitoring network instead; see [hardening](hardening.md).
- Admin socket commands on a host use local Unix sockets, not the network.

## Verification

```bash
ceph config dump | grep -E 'ms_(cluster|service|client)_mode|ms_mon_'
ceph config get mgr mgr/dashboard/ssl
ceph orch ls rgw --export
```

After a mode change, check `ceph health detail` and each client's own log for connection failures.

## Related

- [Encryption at rest](encryption-at-rest.md), [hardening](hardening.md), [CephX users and caps](cephx-users-and-caps.md).
- [msgr2 and encryption](../networking/msgr2-and-encryption.md), [ports and firewall](../networking/ports-and-firewall.md).
- Upstream: [msgr2](https://docs.ceph.com/en/umbrella/rados/configuration/msgr2/), [RGW frontends](https://docs.ceph.com/en/umbrella/radosgw/frontends/).
