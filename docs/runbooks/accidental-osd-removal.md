---
title: "Accidental OSD removal"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Accidental OSD removal

## Impact and data-loss risk

`purge`, `destroy` and `rm` only change the monitor's records. The data stays on the disk until it is zapped or overwritten, so the
OSD can usually be reattached with everything on it.

| What was done | Data on disk | Can it be reattached? |
|---|---|---|
| `osd out` | Intact | `ceph osd in 12` |
| `osd rm`, `auth rm`, `crush rm` | Intact | Yes |
| `osd destroy`, `osd purge` | Intact, key deleted | Yes, **unless encrypted**: the LUKS key was deleted as well |
| `ceph orch osd rm --zap`, `lvm zap` | Gone | No: rebuild from replicas |

## Decision tree

```mermaid
flowchart TD
  A[OSD removed by mistake] --> B[Stop the orchestrator from reusing the disk]
  B --> C{Zapped?}
  C -- yes --> D{All PGs active?}
  D -- yes --> E[Create a new OSD, let it backfill]
  D -- no --> F[inactive-pgs]
  C -- no --> G{Encrypted, and destroyed or purged?}
  G -- yes --> H{LUKS key in a config-key backup?}
  H -- no --> D
  H -- yes --> I[Restore the key, reattach]
  G -- no --> I
```

## Diagnosis

First stop anything that could wipe the disk:

```bash
ceph orch osd rm status
ceph orch pause
ceph osd set noout
```

Then read the label:

```bash
cephadm ceph-volume lvm list
ceph-bluestore-tool show-label --dev /dev/vg_osd/osd-12
ceph osd tree
```

`Lab output (19.2.3)` — after `ceph osd purge`:

```text
        "osd_uuid": "d897fa3c-0dab-4187-92d6-c092af9b693b",
        "ceph_fsid": "b9d9d553-ba3e-4163-8b94-ad399a8c6192",
        "osd_key": "(redacted)",
        "ready": "ready",
        "whoami": "2",
```

You need `whoami` (the ID), `osd_uuid` and the key. All three are on the disk.

> How it happens: `ceph osd purge` refuses when the OSD holds PGs, but `--yes-i-really-mean-it` **overrides that refusal**. In the lab the same
> OSD went from `Error EBUSY: OSD(s) 2 have 116 pgs currently mapped to them` to `purged osd.2` by adding the flag.

## Remediation

### Still in the removal queue

```bash
ceph orch osd rm stop 12
ceph osd in 12
```

### Purged or destroyed, disk not wiped

> **STOP — CONFIRM**
>
> - [ ] `ceph_fsid` on the label is this cluster's `ceph fsid`.
> - [ ] The ID is still free, or shown as `destroyed`, in `ceph osd tree`. If a new OSD took it, do not continue.
> - [ ] The file system behind `/var/lib/ceph/osd/ceph-12` was never zapped.

```bash
OSD_ID=12
OSD_UUID=d897fa3c-0dab-4187-92d6-c092af9b693b
KEYRING=/var/lib/ceph/osd/ceph-$OSD_ID/keyring
ceph osd new $OSD_UUID $OSD_ID
ceph auth add osd.$OSD_ID mon 'allow profile osd' mgr 'allow profile osd' osd 'allow *' -i $KEYRING
cephadm unit --name osd.$OSD_ID start
```

If the data directory is gone, recreate it with `ceph-volume lvm activate --all`, or in cephadm clusters run
`ceph cephadm osd activate HOST` after registering the ID and key. The key for the keyring file is `osd_key` in the label:

```bash
OSD_ID=12
umask 077
KEY=$(ceph-bluestore-tool show-label --dev /dev/vg_osd/osd-$OSD_ID | awk -F'"' '/osd_key/ {print $4}')
printf '[osd.%s]\n\tkey = %s\n' "$OSD_ID" "$KEY" > /root/osd.$OSD_ID.keyring
```

`Lab output (19.2.3)`

```text
$ ceph osd new d897fa3c-0dab-4187-92d6-c092af9b693b 2
2
added key for osd.2
 2    hdd  0.00980          osd.2      up   1.00000  1.00000
HEALTH_OK
```

The OSD rejoined at its old CRUSH position with its PGs. Only the writes it had missed were copied.

If aes256k keys are enforced, a key created before the [migration](../sop/upgrades/cephx-key-migration.md) may be refused. Rotate it after the
OSD is registered.

### Encrypted OSD

`destroy` and `purge` delete `dm-crypt/osd/UUID/luks` from the `config-key` store. If you have a backup, put it back before activation:

```bash
OSD_UUID=d897fa3c-0dab-4187-92d6-c092af9b693b
ceph config-key set dm-crypt/osd/$OSD_UUID/luks -i /secure/osd-luks.key
```

Without the key the data cannot be recovered.

### Finish

```bash
ceph orch resume
ceph osd unset noout
```

## Validation

```bash
ceph osd tree
ceph pg stat
ceph health detail
```

## Escalation

Escalate when several OSDs were removed and PGs are inactive. Do not run `lvm zap`, reinstall or repartition anything.

## Official references

- [Adding/Removing OSDs](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/)
- [List Devices](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [ceph-bluestore-tool -- bluestore administrative tool](https://docs.ceph.com/en/umbrella/man/8/ceph-bluestore-tool/)
