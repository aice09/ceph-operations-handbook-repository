---
title: "ceph-csi volume encryption and KMS"
doc_type: guide
classification: CAUTION
applies_to: "ceph-csi v3.18.2; Kubernetes v1.34-1.36; Linux kernel 7.0 or backport for aes256k CephX keys"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi volume encryption and KMS

> **CAUTION** — a passphrase that is lost makes the volume unreadable. Store every KMS credential and passphrase
> where you can recover it, and test a restore before you rely on encrypted volumes. Do not change `encrypted` on an
> existing StorageClass.

ceph-csi encrypts RBD volumes with LUKS2 (through `cryptsetup`) and CephFS volumes with fscrypt. The passphrase for each
volume comes from a KMS. The KMS is chosen by `encryptionKMSID` in the StorageClass, which names an entry in the
`ceph-csi-encryption-kms-config` ConfigMap. The design proposal for encrypted PVCs is the source for the flow.

## How it works (RBD)

1. `CreateVolume` tags the image as needing encryption (`encrypted: "true"`).
2. On the first `NodeStageVolume`, the node plugin formats the device with LUKS, using a passphrase from the KMS.
3. On each later stage, it opens the device as `/dev/mapper/luks-<volume_id>` and mounts or maps that device.
4. Unstage closes the mapping (`LuksClose`) before the image is unmapped.

The chain is `RBD image -> dm-crypt (LUKS2) -> filesystem`. Encryption is in the host, so the Ceph cluster never sees
plaintext.

## StorageClass parameters

| Parameter | Values | Notes |
|---|---|---|
| `encrypted` | `"true"` or `"false"` | String, quoted. Do not change on an existing class. |
| `encryptionType` | `block` (default) or `file` | `file` uses ext4 fscrypt and needs kernel support. `block` and `file` are exclusive. |
| `encryptionKMSID` | a key in `ceph-csi-encryption-kms-config` | Required when a KMS holds the passphrase. |
| `encryptionCipher` | `aes-xts-plain64` (default), `serpent-xts-plain64`, `aes-xts-random`, `serpent-xts-random` | cryptsetup cipher names. |
| `encryptionKeySize` | string, for example `"256"` (default; 512 with xts) | Quoted string. |
| `encryptionSectorSize` | 512 or 4096 (power of two) | Block encryption only. |
| `integrityMode` | `hmac-sha256` or `hmac-sha512` | The chart comment says this prevents resizing the image. Decide before you create volumes. |

The complete example is [`encrypted-storageclass.yaml`](../../../examples/kubernetes/ceph-csi/rbd/encrypted-storageclass.yaml).

## KMS options in the upstream examples

The `examples/kms/vault/kms-config.yaml` file in the v3.18.2 tree shows these `encryptionKMSType` values. Each entry
below is a key you can set in `ceph-csi-encryption-kms-config`:

| Type | What it does | Design source |
|---|---|---|
| `metadata` | Stores the passphrase in a Kubernetes Secret named by `secretName` (and `secretNamespace`). | Example entries `secrets-metadata-test`, `user-secrets-metadata-test` |
| `vault` | HashiCorp Vault, Kubernetes auth (`vaultAuthPath`, `vaultRole`), KV v2 (`vaultBackend`), passphrase path (`vaultPassphraseRoot`, `vaultPassphrasePath`). | `encrypted-pvc.md` and the Vault examples |
| `vaulttokens` | Vault with a token per tenant, read from a Secret named `tenantTokenName`. | `encryption-with-vault-tokens.md` |
| `vaulttenantsa` | Vault with a per-tenant ServiceAccount (`tenantSAName`). | `encryption-with-vault-sa.md` |
| `ibmkeyprotect` | IBM Key Protect (`keyProtectRegionKey`, `keyProtectServiceInstanceID`). | `encryption-with-keyprotect.md` |
| `aws-sts-metadata` | Example entry `aws-sts-metadata-test` with `secretName`. UNVERIFIED beyond the example: the sources do not describe its behaviour. | `examples/kms/vault/kms-config.yaml` |
| `kmip`, `azure-kv` | KMIP and Azure Key Vault (`KMS_PROVIDER` style entries). | `encryption-with-gklm.md`, `encryption-with-azure-keyvault.md` |

Where a KMS takes a credential from a Secret, the Secret is in the driver namespace, and the plugin reads it. Keep the
Secret's RBAC tight ([security.md](security.md#1-secrets)).

### Example: Secret-backed passphrase (`metadata`)

[`kms/encryption-kms-config.yaml`](../../../examples/kubernetes/ceph-csi/kms/encryption-kms-config.yaml) defines one
entry. Create the passphrase Secret in the driver namespace with a random value you generate yourself, and keep a copy
in your password manager. Anyone who can read this Secret can open the volumes, so restrict it with RBAC.

The chart's Secret template (`charts/ceph-csi-rbd/templates/secret.yaml`) renders an `encryptionPassphrase` key from
`secret.encryptionPassphrase`. UNVERIFIED: how that key interacts with `encryptionKMSID`; the sources do not say which
one wins when both are set. Do not put passphrases there; use a KMS entry.

### Where the KMS config is read

- The chart renders `encryptionKMSConfig` into `ceph-csi-encryption-kms-config` and mounts it at
  `/etc/ceph-csi-encryption-kms-config/config.json` in both plugin pods.
- An alternative `csi-kms-connection-details` ConfigMap is used when the main ConfigMap is not mapped
  (`examples/kms/vault/csi-kms-connection-details.yaml`).

## CephFS (fscrypt)

CephFS encryption needs fscrypt support in the Linux kernel and in Ceph (CephFS deploy doc). Key management follows the
fscrypt userspace tool. KMS types that store the key directly (Vault) or give access to the passphrase (Kubernetes
Secret) work. The same KMS configuration can be shared with RBD.

## Key rotation

The design proposal `rbd-pv-key-rotation.md` adds rotation of the KEK for RBD PVs by adding a new LUKS key slot
(`LuksAddKey`) and removing the old one. It is a proposal. UNVERIFIED: whether the v3.18.2 driver ships the rotation
RPC and the csi-addons `EncryptionKeyRotationJob` that Rook's CSI page links (csi-addons v0.15.1). Check the release
notes and a test PVC before you plan around it. The proposal also excludes RWX and fscrypt volumes.

## Validation

- A test PVC with `encryptionKMSID` set mounts, and `lsblk` on the node shows `luks-<volume_id>` above the `rbd` device
  (the design doc's example output).
- Writing and reading a file works after a pod restart.
- Restore the test volume from a snapshot and open it with the KMS passphrase.

## Rollback

UNVERIFIED: the sources do not describe removing encryption from an existing volume in place. To go back to plaintext, create a new
unencrypted StorageClass, copy the data to a new PVC from the application side, and delete the encrypted PVC when the
copy is verified ([removal.md](removal.md)).

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/design/proposals/encrypted-pvc.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/design/proposals/rbd-pv-key-rotation.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/examples/kms/vault/kms-config.yaml>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/rbd/deploy.md>
