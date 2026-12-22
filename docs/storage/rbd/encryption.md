---
title: "RBD image encryption"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# RBD image encryption

librbd can encrypt an image with LUKS on the client. OSDs, backups and mirrors only see ciphertext. This is different from OSD encryption (dmcrypt), which protects lost disks but not data from a Ceph administrator.

| Layer | Protects against | Where |
|---|---|---|
| RBD LUKS | Reading data through the cluster | Per image, client key |
| OSD dmcrypt | Lost or returned disks | Per OSD, key in the monitors |
| msgr2 `secure` | Reading network traffic | [Networking](../../networking/README.md) |

## Limits

- librbd clients only: QEMU and rbd-nbd. **krbd does not support it.** On a krbd host, use `cryptsetup` on the mapped device instead.
- An image with journaling cannot be formatted, so journal-based mirroring is not possible.
- The LUKS2 header uses 16 MiB of the image.
- If you lose the passphrase, the data is lost. Nobody can recover it.

## Encrypt a new image

> **STOP — CONFIRM**
> `rbd encryption format` makes all existing data on the image unreadable. Run it only on a new, empty image. Store the passphrase in your secret manager **before** you write data.

```bash
umask 077
openssl rand -hex 32 | tr -d '\n' > vm-02.pass
rbd create --size 100G rbd-prod/vm-02
rbd encryption format rbd-prod/vm-02 luks2 vm-02.pass
rbd resize --size 100G --encryption-passphrase-file vm-02.pass rbd-prod/vm-02
```

The `tr` matters: a newline at the end of the file is part of the passphrase. The `resize` gives the usable size of 100 GiB back, because the header took 16 MiB.

A `cryptsetup luksDump` of the exported header in the lab showed LUKS version 2, `aes-xts-plain64`, a 512-bit key, 4096-byte sectors, argon2id and a data offset of 16 MiB.

## Use the image

```bash
rbd device map -t nbd -o encryption-passphrase-file=vm-02.pass rbd-prod/vm-02 --id app01
```

For QEMU, give the passphrase to libvirt as a secret and set `<encryption format='luks2' engine='librbd'>` in the disk definition.

> **UNVERIFIED** — mapping was not run, because the lab has no `nbd` module. Format, resize and the wrong-key error were.

If you map the image **without** the passphrase, the device shows the raw LUKS data and works. A `mkfs` on it destroys the header and all data. Always check with `blkid` first: `crypto_LUKS` means that the encryption is not loaded.

A wrong passphrase gives:

```text
Lab output (19.2.3)
rbd: encryption load failed: (1) Operation not permitted
```

## Clones

A clone can have its own passphrase. Format the clone, then give one passphrase for each layer when you open it, child first and parent last:

```bash
rbd device map -t nbd -o encryption-passphrase-file=clone.pass,encryption-passphrase-file=parent.pass rbd-prod/vm-02-clone --id app01
```

A clone that you do not format uses the parent's encryption and passphrase.

## Change the passphrase

RBD has no command for this. The header is standard LUKS, so `cryptsetup` can work on the raw data. Map the image with rbd-nbd **without** the encryption option, back up the header, then change the key slot:

```bash
DEV=/dev/nbd0
cryptsetup luksHeaderBackup "$DEV" --header-backup-file vm-02.luksheader
cryptsetup luksChangeKey "$DEV"
```

No client may have the image open. The documentation names this method; it was not run in the lab. The old passphrase still opens the header backup, so store that file as a secret and delete it when it is no longer needed.

## Official references

- [Image encryption](https://docs.ceph.com/en/umbrella/rbd/rbd-encryption/)
