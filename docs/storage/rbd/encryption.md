---
title: "RBD image encryption (LUKS, librbd)"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (checked against 21.2.2 source)"
deployment: "any"
verified: "2026-12-23"
---

# RBD image encryption (LUKS, librbd)

RBD can encrypt one image with LUKS, handled by the librbd or rbd-nbd client. The cluster stores only ciphertext for that
image. This protects data from anyone who reads the cluster, but not from a client that has the passphrase. It is a
different layer from OSD encryption (dmcrypt), which protects lost or returned disks.

| Layer | Protects against | Set per |
|---|---|---|
| RBD LUKS (this page) | Reading image data through the cluster | Image, with a passphrase held by the client |
| OSD dmcrypt | Lost or returned disks | OSD |
| msgr2 `secure` mode | Reading network traffic | Connection; see [encryption in transit](../../security/encryption-in-transit.md) |

## What it does and does not allow

- **krbd does not support it.** The kernel client cannot load encryption. Use librbd (QEMU) or `rbd-nbd`. On a krbd
  host, use an external tool such as dm-crypt on the mapped device; the upstream page names dm-crypt as one such tool.
- An image with the journaling feature cannot be formatted. Journal-based mirroring is therefore not available for an
  encrypted image.
- Only AES-128 and AES-256 in `xts-plain64` mode are supported. AES-256 is the default.
- The LUKS header takes space at the start of the image. It is usually up to 16 MiB, depending on the installed
  `libcryptsetup`. The effective size is smaller than the raw size; see the resize step below.
- Data written to the image before it was formatted may become unreadable. It may still use space.
- **A lost passphrase means lost data.** RBD does not store it, and there is no recovery path. Keep it in your secret
  manager before the first write.
- Clones of an encrypted image are always encrypted. A clone can use its own format and passphrase.

## Encrypt a new image

> **STOP — CONFIRM**
> `rbd encryption format` makes the existing data on the image unreadable. Run it only on a new, empty image.
>
> - [ ] The image is new, or its data is backed up and the owner has accepted that the old data is lost.
> - [ ] The image does not have the journaling feature (`rbd info` shows the features).
> - [ ] The passphrase file is written to your secret manager and is readable only by the operator (`umask 077`).
> - [ ] A second operator has confirmed the image name and pool.

The format step writes a LUKS header and one key slot. The passphrase is read from the file. In recent releases a
trailing newline in the file is part of the passphrase, so write the file without one:

```bash
POOL=rbd-prod
IMAGE=vm-02
PASS_FILE=vm-02.pass
umask 077
openssl rand -hex 32 | tr -d '\n' > "$PASS_FILE"
rbd create --size 100G "$POOL/$IMAGE"
rbd encryption format "$POOL/$IMAGE" luks2 "$PASS_FILE"
rbd resize --size 100G --encryption-passphrase-file "$PASS_FILE" "$POOL/$IMAGE"
```

The `rbd resize` grows the image so that the usable size matches the value you asked for; the header takes its share of
the raw size. The upstream example for a 50 GiB effective size uses the same pattern.

`rbd encryption format` takes `luks1` or `luks2`. Use `--cipher-alg aes-128` only if you need it; the default is
`aes-256`. Re-formatting to plaintext is not supported, so a formatted image stays encrypted.

## Use the image

Map the image with `rbd-nbd`, passing the passphrase file. The encryption load happens during the map:

```bash
rbd device map -t nbd -o encryption-passphrase-file="$PASS_FILE" "$POOL/$IMAGE"
```

QEMU can also load a LUKS-formatted RBD image through its own librbd support. The upstream page lists QEMU among the external tools that can use it; the libvirt setup is not covered here.

> **UNVERIFIED** — the map and QEMU steps were not run for this page. Check them on a scratch image: `rbd device list`
> shows the mapped device, and `blkid` on it shows a file system and not `crypto_LUKS` once the passphrase is loaded.

Before you create a file system on a mapped device, check it with `blkid`. A device that shows `crypto_LUKS` has no
passphrase loaded. Making a file system on it overwrites the header and the data.

### Wrong passphrase

If the passphrase does not unlock the header, the encryption load fails. Captured output with a wrong passphrase file
(the command that printed it is not recorded; the 21.2.2 source prints the same message in `rbd resize` and `rbd flatten`):

Lab output (19.2.3):

```text
rbd: encryption load failed: (1) Operation not permitted
```

## Clones

A clone of an encrypted image is encrypted with the same format and passphrase unless you format the clone itself.
When you format a clone, the passphrase order at map time follows the image hierarchy: the clone first, then each
formatted parent.

```bash
rbd snap create "$POOL/$IMAGE@golden"
rbd snap protect "$POOL/$IMAGE@golden"
rbd clone "$POOL/$IMAGE@golden" "$POOL/$IMAGE-clone"
rbd encryption format "$POOL/$IMAGE-clone" luks2 clone.pass
rbd device map -t nbd -o encryption-passphrase-file=clone.pass,encryption-passphrase-file="$PASS_FILE" "$POOL/$IMAGE-clone"
```

> **Note** — if a formatted clone is flattened without loading its encryption, parent data may become unreadable in the
> clone. Flatten with the passphrase options (`rbd flatten --encryption-format luks2 --encryption-passphrase-file ...`)
> and test on a copy first; see [snapshots and clones](snapshots-and-clones.md).

## Change the passphrase

RBD does not add, remove or change LUKS passphrases. The upstream page says that compatible tools such as `cryptsetup`
can work on the raw data instead.

> **UNVERIFIED** — this method was not tested for this handbook. Before you use it, test the full procedure on a scratch
> image with a known passphrase and a backup of the header. Confirm that no client has the image mapped or open.

## Official references

- [Image encryption](https://docs.ceph.com/en/umbrella/rbd/rbd-encryption/)
- [rbd command: encryption format, resize and flatten options](https://docs.ceph.com/en/umbrella/man/8/rbd/)
- [rbd-nbd](https://docs.ceph.com/en/umbrella/man/8/rbd-nbd/)
