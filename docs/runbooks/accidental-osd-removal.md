---
title: "Accidental OSD removal"
doc_type: runbook
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Accidental OSD removal

## Impact and data-loss risk

`out`, `rm`, `destroy` and `purge` change the monitor's records. The data stays on the disk until the disk is zapped or
overwritten, so the OSD can usually be re-attached with its data. Zapping is the step that loses data.

| What was done | Data on the disk | Can the OSD be re-attached |
|---|---|---|
| `osd out` | Intact | Yes: `ceph osd in ID` |
| `osd rm`, `auth rm`, `osd crush rm` | Intact | Yes |
| `osd destroy`, `osd purge` | Intact, but the cephx key is deleted | Yes, **unless encrypted**: the LUKS key was deleted with it |
| `ceph orch osd rm --zap`, `ceph-volume lvm zap` | Gone | No: rebuild from the replicas |

> **STOP — CONFIRM** before any command that writes to the disk or to the monitors:
>
> - [ ] The orchestrator cannot zap the disk: `ceph orch osd rm status` shows no removal of this OSD that will zap.
> - [ ] `ceph orch pause` is set, so the orchestrator makes no new changes.
> - [ ] A second operator has read the steps and agrees.

## Decision tree

```mermaid
flowchart TD
  A[OSD removed by mistake] --> B[Stop the orchestrator reusing the disk]
  B --> C{Zapped}
  C -- yes --> D{All PGs active}
  D -- yes --> E[Create a new OSD and let it backfill]
  D -- no --> F[Inactive PGs]
  C -- no --> G{Encrypted and destroyed or purged}
  G -- yes --> H{LUKS key in a backup}
  H -- no --> D
  H -- yes --> I[Restore the key, then re-attach]
  G -- no --> I
```

## Diagnosis

First stop anything that could wipe the disk. Then read the label on the disk:

```bash
ceph orch osd rm status
ceph orch pause
ceph osd set noout
cephadm ceph-volume lvm list
ceph-bluestore-tool show-label --dev /dev/vg_osd/osd-12
ceph osd tree
```

The label holds what the OSD needs to come back: `whoami` (the OSD ID), `osd_uuid`, `ceph_fsid` and the key.

`Lab output (19.2.3)`: the label of an OSD that was purged in the lab. The key is shown as redacted, as it must be in
any copy of this output:

```text
        "osd_uuid": "d897fa3c-0dab-4187-92d6-c092af9b693b",
        "ceph_fsid": "b9d9d553-ba3e-4163-8b94-ad399a8c6192",
        "osd_key": "(redacted)",
        "ready": "ready",
        "whoami": "2",
```

Check that `ceph_fsid` is this cluster's fsid before going on.

> **UNVERIFIED** — the lab run also shows `ceph osd purge` refusing with `EBUSY` while the OSD still held PGs, and accepting
> the command once `--yes-i-really-mean-it` was added. The monitor source for `osd purge` is not in the scratch source tree.
> Check the refusal and its override on a test cluster before relying on it.

## Remediation

### Still in the removal queue

If `ceph orch osd rm status` still lists the OSD, cancel the removal and bring the OSD in again:

```bash
OSD_ID=12
ceph orch osd rm stop $OSD_ID
ceph osd in $OSD_ID
```

### Purged or destroyed, disk not wiped

> **STOP — CONFIRM**
>
> - [ ] `ceph_fsid` on the label is this cluster's fsid.
> - [ ] The ID is free, or shown as `destroyed` in `ceph osd tree`. If a new OSD took the ID, stop here.
> - [ ] The file system behind `/var/lib/ceph/osd/ceph-12` was never zapped.

Register the OSD ID and UUID again, add its key back, and start it:

```bash
OSD_ID=12
OSD_UUID=d897fa3c-0dab-4187-92d6-c092af9b693b
KEYRING=/var/lib/ceph/osd/ceph-$OSD_ID/keyring
ceph osd new $OSD_UUID $OSD_ID
ceph auth add osd.$OSD_ID mon 'allow profile osd' mgr 'allow profile osd' osd 'allow *' -i $KEYRING
cephadm unit --name osd.$OSD_ID start
```

`Lab output (19.2.3)`: the re-registration of the purged OSD, and the tree afterwards:

```text
$ ceph osd new d897fa3c-0dab-4187-92d6-c092af9b693b 2
2
added key for osd.2
 2    hdd  0.00980          osd.2      up   1.00000  1.00000
HEALTH_OK
```

The OSD rejoined at its old CRUSH position with its PGs. Only the writes it had missed were copied to it.

If the data directory is gone, recreate it: on a package-based host run `ceph-volume lvm activate --all`. In a cephadm
cluster, run `ceph cephadm osd activate HOST` once the ID and key are registered. The key lives in the label as `osd_key`.
Write it to a keyring file with restricted permissions. Never print it on a shared terminal:

```bash
OSD_ID=12
umask 077
KEY=$(ceph-bluestore-tool show-label --dev /dev/vg_osd/osd-$OSD_ID | awk -F'"' '/osd_key/ {print $4}')
printf '[osd.%s]\n\tkey = %s\n' "$OSD_ID" "$KEY" > /root/osd.$OSD_ID.keyring
```

Remove the keyring file from `/root` once the key is in place.

### Encrypted OSD

`destroy` and `purge` delete the LUKS key from the monitors' `config-key` store. If a backup of that key exists, put it back before
the OSD is activated:

```bash
OSD_UUID=d897fa3c-0dab-4187-92d6-c092af9b693b
ceph config-key set dm-crypt/osd/$OSD_UUID/luks -i /secure/osd-luks.key
```

Without the key, the data cannot be recovered.

### Finish

When every PG is active, resume the orchestrator and remove the flag:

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

Escalate when several OSDs were removed and PGs are inactive. Do not run `lvm zap`, reinstall or repartition anything on
the host until the owner agrees.

## Official references

- [Adding and removing OSDs](https://docs.ceph.com/en/umbrella/rados/operations/add-or-rm-osds/)
- [OSD service](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [ceph-bluestore-tool](https://docs.ceph.com/en/umbrella/man/8/ceph-bluestore-tool/)
