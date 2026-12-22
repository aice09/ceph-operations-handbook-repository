---
title: "Encryption at rest: dm-crypt OSDs, RGW SSE, RBD client-side encryption"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 sources; some items are new in Umbrella or Tentacle as noted)"
deployment: "cephadm"
verified: "2026-12-23"
---

# Encryption at rest: dm-crypt OSDs, RGW SSE, RBD client-side encryption

> **CAUTION** — encryption keys decide whether the data can be read again. A lost LUKS passphrase or a lost KMS key
> makes the data permanently unreadable. Keep every key in a second place before you enable encryption, and test a
> restore. `rbd encryption format` makes existing data unreadable; it is CRITICAL in [danger commands](../cheatsheets/danger-commands.md).

Ceph offers three separate encryption layers. They do not depend on each other, and each has its own key path:

| Layer | Protects | Keys live in | Set up in |
|---|---|---|---|
| dm-crypt (LUKS) on OSD devices | Disks at rest, including the OSD's data and BlueStore label | Monitor config-key store, plus LUKS keyslots on the device | OSD spec or `ceph-volume --dmcrypt` |
| RGW server-side encryption (SSE-S3, SSE-KMS) | Object data in the RGW data pools | Vault, Barbican or KMIP (SSE-KMS); Vault (SSE-S3) | RGW configuration |
| RBD client-side encryption (LUKS) | One image's contents, as seen by the client | Passphrase file held by the client | `rbd encryption format` |

Encryption in transit is separate: [encryption in transit](encryption-in-transit.md).

## 1. dm-crypt OSDs

On cephadm, set `encrypted: true` in an OSD service spec. The upstream example deploys encrypted OSDs on all unused drives:

```yaml
service_type: osd
service_id: encrypted_hdd_osds
placement:
  host_pattern: 'ceph-osd-*'
spec:
  data_devices:
    rotational: 1
  encrypted: true
```

Apply with `ceph orch apply -i osd-spec.yaml`. Check the spec with `ceph orch ls osd --export` after applying.

- **TPM2 unlock (Squid and later).** The upstream OSD page says Squid onward supports TPM2 token enrollment for LUKS2
  devices, set with a `tpm2` attribute in the spec. Read the full example in the
  [cephadm OSD service page](https://docs.ceph.com/en/umbrella/cephadm/services/osd/) before using it; a TPM
  failure or a moved disk can prevent unlock.
- **ceph-volume.** The LVM tooling exposes the same encryption with `--dmcrypt`
  ([ceph-volume encryption](https://docs.ceph.com/en/umbrella/ceph-volume/lvm/encryption/)). Use `LUKS2` where the
  distribution supports it. The docs say LUKS1 remains supported.
- **Key storage.** Each OSD's LUKS passphrase is stored in the monitor config-key store. The CVE-2026-50152 advisory lists
  "OSD LUKS passphrases" among the secrets that were readable with `mon allow r` on unpatched releases. Upgrade to a fixed
  release and restrict `mon allow r`; see [audit and CVE tracking](audit-and-cve-tracking.md).
- **Existing OSDs.** **UNVERIFIED** — whether an existing unencrypted OSD can be converted in place. The sources here do
  not describe a conversion. Plan encryption for new OSDs and replace hardware with the [OSD replacement SOP](../sop/osd/replace-failed-disk.md).

Backups of the LUKS header and key material are part of the disk-replacement procedure. Losing them means losing the
OSD's data even though the disk is intact.

## 2. RGW server-side encryption

Requests carrying encryption headers must use HTTPS. `rgw_crypt_require_ssl` defaults to `true`. If a proxy terminates
TLS, the upstream note says `rgw_trust_forwarded_https` must be enabled before forwarded requests count as secure.

### SSE-S3 (keys in Vault)

- `rgw_crypt_sse_s3_backend` accepts one value: `vault` (the default).
- `rgw_crypt_sse_s3_vault_secret_engine` defaults to `transit`.
- Keys are created and deleted by RGW and held in Vault. Set up Vault first with the [Vault guide](https://docs.ceph.com/en/umbrella/radosgw/vault/).

### SSE-KMS (Barbican, Vault or KMIP)

- `rgw_crypt_s3_kms_backend` accepts `barbican` (default), `vault`, `kmip` and `testing`. The `testing` value is for
  development only.
- For Barbican, `rgw_keystone_barbican_user` names the Keystone user RGW uses to read secrets (option exists in 21.2.2).
- Guides: [Barbican](https://docs.ceph.com/en/umbrella/radosgw/barbican/), [Vault](https://docs.ceph.com/en/umbrella/radosgw/vault/),
  [KMIP](https://docs.ceph.com/en/umbrella/radosgw/kmip/).

Keys must be 256-bit and base64 encoded. Clients choose the mode per request or per bucket with the S3 encryption headers
or the bucket-encryption API.

### Algorithm (Umbrella)

The 21.2.2 encryption page says RGW supports AES-256-CBC (the default, for compatibility) and AES-256-GCM (recommended for
new deployments), set with `rgw crypt sse algorithm`. The section is marked `versionadded:: Umbrella`. The
Tentacle 20.2.5 release notes also list "Added AES-256-GCM support for server-side encryption". **UNVERIFIED** —
the Tentacle version is stated in the release notes but not in the encryption page; check the Tentacle source before
you claim GCM is available there.

Keep CBC until every RGW instance runs a version that reads GCM. Changing the setting affects only new objects; old
objects decrypt with the algorithm they were written with.

### Testing-only default key

`rgw_crypt_default_encryption_key` (written as `rgw crypt default encryption key` in `ceph.conf`) forces encryption for
every object. The upstream page marks it for testing only. Do not use it in production.

## 3. RBD client-side encryption

`rbd encryption format` writes a LUKS header to an image. The client then encrypts and decrypts I/O. The cluster
stores ciphertext only.

| Item | Value (rbd man page) |
|---|---|
| Formats | `luks1`, `luks2` |
| Cipher | `--cipher-alg aes-128` or `aes-256` (default `aes-256`) |
| Passphrase | read from a file, for example `/root/rbd-prod.pass` (mode 0600) |

```bash
IMG=rbd-prod/vm-disk-01
umask 077
openssl rand -base64 48 > /root/rbd-prod-vm-disk-01.pass      # store a copy off this host too
# Only on an image with no data you need: formatting makes existing data unreadable.
rbd encryption format "$IMG" luks2 /root/rbd-prod-vm-disk-01.pass
```

The `rbd encryption format` line is CRITICAL. Run it only on an empty image, after a backup, and with the passphrase
stored in two places. Map the image with the same passphrase on each client. The
[RBD encryption guide](https://docs.ceph.com/en/umbrella/rbd/rbd-encryption/) has the mapping steps.

Client-side encryption and dm-crypt on the OSD can be combined. The client layer protects data from the cluster
operators; the OSD layer protects the disks.

## 4. CephFS fscrypt

The upstream CephFS documentation has an [fscrypt page](https://docs.ceph.com/en/umbrella/cephfs/fscrypt/) for
per-directory encryption of names and contents. This handbook has not verified its release status or its client
support; check that page before using it.

## Keys and backups

| Key | Where to keep a second copy | Lost means |
|---|---|---|
| LUKS passphrase or header of an OSD | Offline, with the OSD inventory | The OSD's data cannot be decrypted |
| Vault or Barbican keys for SSE | In the KMS's own backup | Objects encrypted with the key are unreadable |
| RBD passphrase file | Offline, next to the image's backup | The image cannot be mapped or read |

Test a restore for each layer. A restore that never ran is not a backup.

## Related

- [Encryption in transit](encryption-in-transit.md), [hardening](hardening.md), [key rotation](key-rotation.md).
- [RGW identity and policies](rgw-identity-and-policies.md), [RBD cheatsheet](../cheatsheets/rbd.md).
- [OSD replacement](../sop/osd/replace-failed-disk.md), [device health](../sop/osd/device-health.md).
