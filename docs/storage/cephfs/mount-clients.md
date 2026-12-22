---
title: "Mount CephFS: kernel and FUSE clients"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x (new mount device string: 19.2 and later mount helpers; old syntax still accepted)"
deployment: "any"
verified: "2026-12-23"
---

# Mount CephFS: kernel and FUSE clients

> **CAUTION** — a mount that uses the wrong CephX user or path can see more of the file system than intended. Create the
> user with `ceph fs authorize` and mount with its key. Mount with the path restriction the user was given.

## Applicable versions

- The kernel client follows the Linux kernel, not Ceph. The release matrix requires `ceph-common` 19.2.6+ or 20.2.4+
  for `mount.ceph`, and a kernel with `aes256k` support for `aes256k` keys
  ([kernel clients](../../releases/release-support-matrix.md#kernel-clients)).
- The device string below is the "v2" form that the 21.2.2 `mount.ceph` man page documents. The old `:/` form still works.
- `ceph-fuse` does not use the kernel client and is not affected by kernel key-type limits.

## Create a client user

```bash
ceph fs authorize cephfs client.app01 /app01 rw
ceph auth get client.app01 > /etc/ceph/ceph.client.app01.keyring
chmod 600 /etc/ceph/ceph.client.app01.keyring
```

To print the capabilities a client holds. The capture below is for `client.web`, which has a cap on `/web`:

```bash
ceph auth get client.web | grep caps
```

Lab output (19.2.3):

```text
        caps mds = "allow rw fsname=cephfs path=/web"
        caps mon = "allow r fsname=cephfs"
        caps osd = "allow rw tag cephfs data=cephfs"
```

The `/app01` path restricts the client to that directory. Use `/` to allow the whole file system. Keys are secrets:
store them in a file readable only by root, and never paste them in a shell command line.

Extract the key into a secret file so the mount command does not show it:

```bash
ceph auth print-key client.app01 > /etc/ceph/client.app01.secret
chmod 600 /etc/ceph/client.app01.secret
```

## Kernel client

Device string: `<name>@<fsid>.<fs_name>=<path>`. The FSID and monitors are optional when `mount.ceph` can read
`/etc/ceph/ceph.conf`. The dot before the file system name is required even when the FSID is omitted.

```bash
FSID=$(ceph fsid)
mkdir -p /mnt/app01
mount -t ceph client.app01@$FSID.cephfs=/app01 /mnt/app01 \
    -o mon_addr=10.10.10.11:6789/10.10.10.12:6789/10.10.10.13:6789,secretfile=/etc/ceph/client.app01.secret
```

Without FSID and monitors, when the config file is present:

```bash
mount -t ceph client.app01@.cephfs=/app01 /mnt/app01 -o secretfile=/etc/ceph/client.app01.secret
```

Options worth knowing (from `mount.ceph` in the 21.2.2 man page):

| Option | Use |
|---|---|
| `secretfile=` | Preferred. Path to a file with the key. |
| `secret=` | Puts the key on the command line. Avoid. |
| `mon_addr=` | Monitor addresses, `/` separated. Port defaults to 6789. |
| `ms_mode=` | `legacy`, `crc`, `secure`, `prefer-crc`, `prefer-secure`. `secure` encrypts on the wire. |
| `fs=` | Non-default file system (old-syntax name for the same thing). |
| `recover_session=` | `no` (default) or `clean` after blocklisting. |

`ms_mode=secure` encrypts traffic between the client and the cluster. It is a per-mount choice; see
[encryption in transit](../../security/encryption-in-transit.md).

### Old syntax

Still accepted by the kernel and the helper. Use it only on clients that do not yet have the new helper:

```bash
mount -t ceph :/ /mnt/app01 -o name=app01,secretfile=/etc/ceph/client.app01.secret,fs=cephfs
```

### Persistent mount

```text
client.app01@.cephfs=/app01  /mnt/app01  ceph  mon_addr=10.10.10.11:6789/10.10.10.12:6789,secretfile=/etc/ceph/client.app01.secret,_netdev,noatime  0  0
```

Add `_netdev` so the mount waits for the network. Test with `mount -a` before rebooting.

## FUSE client

`ceph-fuse` runs in user space, which makes it easier to upgrade than the kernel client, and slower for metadata-heavy
work.

```bash
mkdir -p /mnt/app01-fuse
ceph-fuse --id app01 -k /etc/ceph/ceph.client.app01.keyring -r /app01 /mnt/app01-fuse
```

`--id app01` means `client.app01`; `-r` mounts a subtree. For a non-default file system, use `--client_fs` (or
`client_fs` in `ceph.conf`):

```bash
ceph-fuse --id app01 --client_fs cephfs2 /mnt/app01-fuse
```

Unmount with `fusermount -u /mnt/app01-fuse` (FUSE) or `umount /mnt/app01` (kernel).

## Verify the mount

```bash
findmnt -t ceph,fuse.ceph-fuse
df -h /mnt/app01
touch /mnt/app01/.mount-test && rm /mnt/app01/.mount-test
```

Illustrative output:

```text
TARGET         SOURCE                                              FSTYPE  OPTIONS
/mnt/app01     client.app01@<fsid>.cephfs=/app01                   ceph    rw,relatime,name=app01,...
```

## Decision tree

```mermaid
flowchart TD
    A[Client needs CephFS] --> B{Kernel supports client features}
    B -->|Yes| C[Kernel mount.ceph with secretfile]
    B -->|No or old kernel| D[ceph-fuse with keyring]
    C --> E{Restricted path}
    D --> E
    E -->|Yes| F[Mount with the path given to fs authorize]
    E -->|No| G[Mount root]
```

## Official references

- <https://docs.ceph.com/en/umbrella/cephfs/mount-using-kernel-driver/>
- <https://docs.ceph.com/en/umbrella/cephfs/mount-using-fuse/>
- <https://docs.ceph.com/en/umbrella/man/8/mount.ceph/>
- <https://docs.ceph.com/en/umbrella/cephfs/client-auth/>
