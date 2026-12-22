---
title: "Certificate renewal (cephadm certmgr, dashboard, RGW)"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Certificate renewal (cephadm certmgr, dashboard, RGW)

> **CAUTION** — a certificate that expires stops the service that uses it: the dashboard, the RGW HTTPS endpoint or an
> ingress. Clients that pin the old certificate fail even when the new one is valid. Renew before the threshold, install
> the new certificate with a service restart, and keep the old one until every client has accepted the new one.

## 1. Purpose

Check the certificates that cephadm manages, renew the self-signed ones, replace the user-provided ones before they expire,
and keep the record of which certificate each service uses.

## 2. Scope

This page covers:

- cephadm certificate management (`ceph orch certmgr`), with its automatic renewal of self-signed certificates;
- the dashboard certificate, set with `ceph dashboard` commands;
- the RGW HTTPS certificate, set in the service spec.

It does not cover the Kubernetes certificates of ceph-csi or COSI, or the client-side trust stores. Those belong to the
Kubernetes SOPs ([ceph-csi security](../../kubernetes/ceph-csi/security.md)).

## 3. Applicable versions

Verified against Umbrella 21.2.2: `src/pybind/mgr/orchestrator/module.py` (`orch certmgr` commands), `src/pybind/mgr/cephadm/module.py`
(`certificate_automated_rotation_enabled` default `True`, `certificate_check_period` default `1`, `certificate_duration_days`
default `3 * 365`, `certificate_renewal_threshold_days` default `30`), `doc/cephadm/certmgr.rst`, and
`src/cephadm/cephadm.py` (the dashboard `set-ssl-certificate` and `set-ssl-certificate-key` calls).

> **UNVERIFIED** — `certmgr` is checked against Umbrella 21.2.2 only. The Tentacle 20.2.x and Squid 19.2.x command set and
> defaults are not checked here. A `ceph orch certmgr entity ls` command appears in the handbook's command-prefix data for
> newer releases but not in the 21.2.2 source; do not use it until its release is confirmed.

Two documentation errors are recorded in section 15.

## 4. Deployment method

cephadm.

## 5. Prerequisites

- Expiry dates are known for every certificate: the listing in step 1 provides them.
- Each certificate's consumer and scope are known: global (mgmt gateway), per host (grafana), or per service (RGW).
- New certificates are issued by the CA the clients trust, with the full chain. The leaf certificate goes first.
- A key that matches the certificate is available, unencrypted, in PEM form. certmgr rejects encrypted keys.
- The service restart needed for the change is in the change record ([restart daemons](restart-daemons.md)).

## 6. Required privileges

`client.admin` in `cephadm shell`. Key material is read from files, not typed on the command line.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Certificate expires before renewal | Medium | Service unreachable | Watch the health warnings from the renewal threshold (default 30 days) |
| Wrong chain order | Medium | Clients reject the certificate | Leaf first, then intermediates; verify with openssl in step 2 |
| Key does not match certificate | Low | Service fails to start | Check the modulus or public key in step 2 |
| Automatic renewal disabled and forgotten | Low | Self-signed certificates expire | Check the rotation setting in section 8 |
| Pinned clients fail after replacement | Medium | Client outage | Notify clients; keep the old certificate for the window |

## 8. Pre-operation health checks

```bash
ceph orch certmgr cert ls --show-details
ceph orch certmgr cert ls --filter-by "status=expiring"
ceph orch certmgr cert check
ceph orch certmgr bindings ls
ceph config get mgr mgr/cephadm/certificate_automated_rotation_enabled
ceph config get mgr mgr/cephadm/certificate_renewal_threshold_days
```

`--filter-by` takes `status=` and `scope=` filters, as in `doc/cephadm/certmgr.rst`. Self-signed certificates are listed
only with `--include-cephadm-signed`.

## 9. Procedure

> **STOP — CONFIRM**
>
> Do not continue until every line is true and a second operator has agreed:
>
> - [ ] The certificate names and expiry dates are in the change record, from `ceph orch certmgr cert ls --show-details`.
> - [ ] The new certificate and key were checked with openssl (step 2) on the admin host, and the chain is complete.
> - [ ] The consumer service and its scope are confirmed from `ceph orch certmgr bindings ls`.
> - [ ] The old certificate was saved to a file (step 3) so that it can be put back.
> - [ ] Clients that pin the certificate were told of the change window.
> - [ ] The service restart is in the change record.

### Step 1 — Self-signed certificates: let cephadm renew them

Self-signed certificates signed by the cephadm root CA are renewed automatically when automatic rotation is enabled,
which is the default. Check that it is on:

```bash
ceph config get mgr mgr/cephadm/certificate_automated_rotation_enabled
```

If it reads `false`, cephadm checks expiry but does not renew; it raises a health warning instead. Renew by hand only
after the owner agrees, by reissuing the certificate for the consumer as in step 4.

### Step 2 — User-provided certificate: check it locally

```bash
CERT=/root/new/rgw-cert-chain.pem
KEY=/root/new/rgw-key.pem
openssl x509 -noout -subject -enddate -in "$CERT"
openssl x509 -noout -pubkey -in "$CERT" | sha256sum
openssl pkey -pubout -in "$KEY" | sha256sum
```

The last two sums must be equal: they are the public keys of the certificate and the private key. The first
certificate in `$CERT` must be the leaf.

### Step 3 — Save the current certificate

```bash
CERT_NAME=rgw_ssl_cert
SERVICE=rgw.myrgw
ceph orch certmgr cert get "$CERT_NAME" --service_name "$SERVICE" > "/root/backup-${CERT_NAME}-$(date +%Y%m%d).pem"
```

If the command reports a missing certificate, the service uses an inline certificate in its spec. Export the spec instead:
`ceph orch ls "$SERVICE" --export > "/root/spec-${SERVICE}.yaml"`.

### Step 4 — Install the new certificate

For RGW with a reference certificate:

```bash
CERT_NAME=rgw_ssl_cert
SERVICE=rgw.myrgw
CERT=/root/new/rgw-cert-chain.pem
ceph orch certmgr cert set "$CERT_NAME" --service_name "$SERVICE" -i "$CERT"
```

To set the certificate and its key together, which is the usual form for a service:

```bash
SERVICE=rgw.myrgw
CERT=/root/new/rgw-cert-chain.pem
KEY=/root/new/rgw-key.pem
ceph orch certmgr cert-key set rgw --service_name "$SERVICE" -i /root/new/rgw-cert-and-key.pem
```

`cert-key set` expects one file with exactly one unencrypted private key and at least one certificate, as stated in
`doc/cephadm/certmgr.rst`. Build that file from `$CERT` and `$KEY` with `cat` and check it with the step 2 commands.

For the dashboard, the commands are the ones in `doc/mgr/dashboard.rst`:

```bash
DASH_CERT=/root/new/dashboard.crt
DASH_KEY=/root/new/dashboard.key
ceph dashboard set-ssl-certificate -i "$DASH_CERT"
ceph dashboard set-ssl-certificate-key -i "$DASH_KEY"
```

> **UNVERIFIED** — the dashboard commands are checked in the documentation and in `src/cephadm/cephadm.py`, not in the
> dashboard module source, which is not in the checked tree.

To have cephadm issue a new self-signed certificate for the dashboard instead:

```bash
ceph orch certmgr generate-certificates dashboard
```

### Step 5 — Restart the consumer

```bash
SERVICE=rgw.myrgw
ceph orch redeploy "$SERVICE"
```

When the certificate and key are set from the CLI, cephadm reconfigures the service's daemons with them. Use `redeploy` only as a fallback if the endpoint still serves the old certificate after the reconfigure. `redeploy` restarts every daemon of the service, so redeploy one daemon at a time if the service has several and clients cannot tolerate a full restart.

### Step 6 — Reload certmgr if the store and the daemons disagree

```bash
ceph orch certmgr reload
```

## 10. Expected output

```text
Illustrative output of ceph orch certmgr cert check
rgw_ssl_cert  scope=service  service=rgw.myrgw  status=valid  expires=2027-03-14T00:00:00Z
```

```text
Illustrative output of openssl pkey -pubout and certificate public key check
(two equal sha256 sums)
```

## 11. Validation

```bash
ceph orch certmgr cert check
ceph orch certmgr cert ls --filter-by "status=expired"
ceph health detail | grep -i cert
openssl s_client -connect rgw.example.com:443 -servername rgw.example.com </dev/null 2>/dev/null | openssl x509 -noout -enddate
```

The new expiry date shows through the endpoint. No `CEPHADM_CERT_ERROR` remains in `ceph health detail`.

## 12. Rollback

- **Before step 5:** `ceph orch certmgr cert set "$CERT_NAME" --service_name "$SERVICE" -i /root/backup-<name>-<date>.pem`
  puts the old certificate back. Then redeploy.
- **After step 5:** the same, followed by `ceph orch redeploy`. Check the endpoint with the validation command.
- A certificate removed with `cert rm` cannot be recovered from the store; keep the file from step 3.

## 13. Escalation

- A certificate shows `CEPHADM_CERT_ERROR`: see the health check text and section 8; do not remove the certificate first.
- Clients fail after the change: put the old certificate back (rollback) and check the chain the clients trust.
- The dashboard stops answering: check the daemon logs, and use the rollback commands for the dashboard certificate.

## 14. Post-operation checks

- Record the new expiry date in the certificate inventory and set a reminder for the renewal threshold.
- Confirm `mgr/cephadm/certificate_check_period` is not `0`, which disables the check.
- Run [cluster-health.sh](../../../scripts/cluster-health.sh).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/certmgr/>
- <https://docs.ceph.com/en/umbrella/mgr/dashboard/>
- <https://docs.ceph.com/en/umbrella/radosgw/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/rgw/>

Documentation errors found in the 21.2.2 sources, for the upstream team:

- The same page lists the entities section with `ceph orch certmgr bindings ls`, although the heading says "Listing
  Entities". This handbook uses `bindings ls`, which exists in the source.
