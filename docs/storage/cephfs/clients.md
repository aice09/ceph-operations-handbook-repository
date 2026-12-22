---
title: "CephFS clients: access and mounts"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# CephFS clients: access and mounts

## Create a client key

```bash
umask 077
ceph fs authorize cephfs client.web /web rw -o ceph.client.web.keyring
ceph auth get client.web | grep caps
```

```text
Lab output (19.2.3)
        caps mds = "allow rw fsname=cephfs path=/web"
        caps mon = "allow r fsname=cephfs"
        caps osd = "allow rw tag cephfs data=cephfs"
```

The path must exist before the client can mount it. Flags after `rw`:

| Flag | Allows |
|---|---|
| `p` | Change quotas and layouts |
| `s` | Create and delete snapshots |

Give application clients `rw` only. With `p`, a tenant can remove its own quota. Without `s`, `mkdir .snap/x` fails with `Permission denied`.

Running `ceph fs authorize` again with another path adds it to the capabilities. The path limits the MDS, **not** the OSDs: the client can still read objects of the data pool if it knows their names. For strict tenant separation use [subvolumes with isolated namespaces](subvolumes-quotas.md#create).

## Prepare the client host

```bash
scp ceph-mon-01:/etc/ceph/ceph.conf /etc/ceph/ceph.conf
ceph auth get-key client.web > /etc/ceph/web.secret
chmod 600 /etc/ceph/web.secret /etc/ceph/ceph.client.web.keyring
```

Run the second command on an admin host and copy the file. The client must reach the monitors (3300 and 6789), all MDS daemons and all OSDs (6800-7568).

## Kernel mount

The kernel client is the fastest. Current device string:

```bash
mkdir -p /mnt/web
mount -t ceph web@.cephfs=/web /mnt/web -o secretfile=/etc/ceph/web.secret,noatime
```

`web` is the user without `client.`, `cephfs` is the file system, and `/web` is the path. The dot is required. The `mount.ceph` helper reads the FSID and the monitors from `ceph.conf`. Without that file, give them:

```bash
FSID=$(ssh ceph-mon-01 ceph fsid)
mount -t ceph "web@${FSID}.cephfs=/web" /mnt/web -o mon_addr=10.10.10.11:6789/10.10.10.12:6789,secretfile=/etc/ceph/web.secret
```

In `/etc/fstab`:

```text
web@.cephfs=/web  /mnt/web  ceph  secretfile=/etc/ceph/web.secret,noatime,_netdev  0 0
```

The old form `mount -t ceph :/ /mnt -o name=web,fs=cephfs` still works.

> **UNVERIFIED** — the kernel mount was not run. The lab host has no `ceph` kernel module. The commands come from the 21.2.2 documentation. The FUSE mounts below were run.

`aes256k` keys need Linux 7.0 or a kernel with the backport. An older kernel cannot use such a key. Check [CephX key migration](../../sop/upgrades/cephx-key-migration.md) before you create a key.

## FUSE mount

Slower, but it follows the Ceph release and not the kernel. Use it when the kernel is too old.

```bash
ceph-fuse /mnt/web --id web -k /etc/ceph/ceph.client.web.keyring -r /web --client_fs cephfs
```

```text
none  /mnt/web  fuse.ceph  ceph.id=web,ceph.client_mountpoint=/web,_netdev,defaults  0 0
```

Unmount with `umount /mnt/web`.

## Which client

| Need | Client |
|---|---|
| Performance, normal hosts | Kernel |
| Newest CephFS features on an old kernel | FUSE |
| Windows or hosts without Ceph software | SMB or NFS gateway |
| Kubernetes | [ceph-csi](../../kubernetes/ceph-csi/cephfs.md) |

## Sessions and eviction

```bash
ceph tell mds.cephfs:0 session ls | jq '.[] | {id, host: .client_metadata.hostname, root: .client_metadata.root, num_caps}'
```

Eviction cuts a client off and adds its address to the OSD blocklist. Data that the client has not written yet is **lost**. Evict only a client that is dead or that blocks others:

```bash
CLIENT_ID=4305
ceph tell mds.cephfs:0 client evict id="$CLIENT_ID"
ceph osd blocklist ls
```

The MDS evicts a silent client by itself after 300 seconds (`session_autoclose`). After an eviction, unmount and mount again. A kernel mount with `recover_session=clean` reconnects without that, and drops the unwritten data.

## A hanging mount

| Check | If it fails |
|---|---|
| `ceph fs status cephfs` shows an `active` rank | [MDS failure](../../runbooks/mds-failure.md) |
| `ceph health detail` shows no `FULL` | [Full cluster](../../runbooks/full-cluster.md) |
| `ceph osd blocklist ls` does not list the client | Unmount and mount again |
| `dmesg \| grep -i ceph` on the client | Key, feature or network problem |

More in [CephFS unavailable](../../runbooks/cephfs-unavailable.md).

## Official references

- [Kernel mount](https://docs.ceph.com/en/umbrella/cephfs/mount-using-kernel-driver/), [FUSE mount](https://docs.ceph.com/en/umbrella/cephfs/mount-using-fuse/)
- [Client authentication](https://docs.ceph.com/en/umbrella/cephfs/client-auth/)
- [Eviction](https://docs.ceph.com/en/umbrella/cephfs/eviction/)
