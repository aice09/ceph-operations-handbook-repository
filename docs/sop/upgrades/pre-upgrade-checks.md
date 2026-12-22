---
title: "Pre-upgrade checks"
doc_type: sop
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Pre-upgrade checks

> **SAFE** — read-only. Ends in a go / no-go decision.

## 1. Purpose

Find everything that would block or break an upgrade while the cluster is still easy to fix.

## 2. Scope

All upgrades. Running the upgrade is covered in [cephadm upgrade](cephadm-upgrade.md) and
[package-based upgrade](package-based-upgrade.md).

## 3. Applicable versions

Any source release on a [supported path](decision-matrix.md).

## 4. Deployment method

Any. Lines marked *cephadm* apply only there.

## 5. Prerequisites

- The release notes of the target **and of every series in between** have been read.
- A staging cluster has done the same hop, including your real client types.
- `jq` on the admin host.

## 6. Required privileges

`client.admin`, or a user with `mon 'allow r'`, `mgr 'allow r'`, `osd 'allow r'`. Root on hosts for CPU and disk checks.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A gate is skipped because the cluster says HEALTH_OK | Medium | Failed or stuck upgrade | Work through every gate below |
| The saved copy contains secrets | High | Key disclosure | Mode 0700, encrypted storage |

## 8. Pre-operation health checks

These are the first gate. Any failure is a no-go.

```bash
ceph health detail
ceph -s
ceph pg stat
ceph osd tree down
ceph crash ls-new
```

## 9. Procedure

### Step 1 — Versions and path

```bash
ceph versions
ceph osd dump | grep require_osd_release
ceph mon dump | grep min_mon_release
```

One version everywhere, and both release floors within two of the target. Otherwise finish the previous upgrade first.

### Step 2 — Redundancy

```bash
ceph osd pool ls detail | grep -E 'size|erasure'     # no size 1; min_size below size
ceph quorum_status -f json | jq '.quorum_names'       # 3 or 5 monitors, all in quorum
ceph mgr stat                                         # plus a standby in ceph -s
ceph fs status                                        # standby MDS for each filesystem
ceph osd ok-to-stop 0                                 # sample; repeat for one OSD per host
```

### Step 3 — Capacity

```bash
ceph df
ceph osd df tree
```

The fullest OSD should stay under the nearfull ratio (default 85%) even with one host out. Monitor hosts need free
space for the store to grow, and container hosts room for a second image.

### Step 4 — Things removed or changed by the target

Go through [breaking changes](../../releases/upgrade-compatibility.md#breaking-changes-by-target). At least:

```bash
ceph osd metadata -f json | jq -r '.[] | [.id,.osd_objectstore,.ceph_version_short] | @tsv' | sort -k2 | head
ceph mgr module ls | grep -E 'restful|zabbix'
ceph features
ceph auth ls 2>/dev/null | grep -cE '^client\.'        # how many client keys will need migrating
```

For Umbrella, on every host:

```bash
/lib64/ld-linux-x86-64.so.2 --help | grep 'x86-64-v3'  # must say supported
python3 --version                                      # 3.9 or newer on cephadm hosts
```

### Step 5 — Orchestrator (cephadm)

```bash
ceph orch status
ceph orch host ls                                      # no Offline or Maintenance hosts
ceph orch ps | grep -v running
ceph orch upgrade status                               # nothing in progress
ceph orch upgrade check --image quay.io/ceph/ceph:v20.2.6
```

`upgrade check` pulls the image and lists what would change, which also proves registry access. Repeat the pull on one
host per network zone, or mirror the image.

### Step 6 — Save the state you may need

```bash
umask 077; D=ceph-pre-upgrade-$(date +%F); mkdir "$D"; cd "$D" || exit 1
ceph versions > versions.json
ceph config dump -f json-pretty > config.json
ceph osd dump -f json-pretty > osd.json
ceph osd getcrushmap -o crushmap.bin
ceph mon getmap -o monmap.bin
ceph osd getmap -o osdmap.bin
ceph fs dump -f json-pretty > fs.json
ceph auth export -o auth.keyring                       # every key in the cluster: treat as top secret
ceph orch ls --export > services.yaml                  # cephadm
```

These files help you rebuild settings. They are **not** a data backup and cannot reverse an upgrade. Confirm that
[data backups](../../runbooks/disaster-recovery-planning.md) are recent and that a restore has been tested.

## 10. Expected output

Lab output (19.2.3), a passing version gate:

```text
require_osd_release squid
min_mon_release 19 (squid)
```

Lab output (19.2.3), a failing monitor redundancy gate on a one-monitor cluster:

```text
Error EBUSY: not enough monitors would be available () after stopping mons [lab1]
```

## 11. Validation

| Gate | Go only if |
|---|---|
| Path | Supported in the matrix; target is the latest patch |
| Health | No ERR; every WARN understood and accepted in writing |
| PGs | All `active+clean` (scrubbing is fine) |
| Redundancy | Mon quorum full, standby mgr, standby MDS, no size-1 pools |
| Capacity | Survives losing one host |
| Clients | Every client type tested against the target |
| Recovery | Backups tested; intermediate and old images available |
| People | Window agreed; storage and application owners reachable |

## 12. Rollback

Nothing to roll back. Delete the saved directory securely when it is no longer needed.

## 13. Escalation

Unknown health codes, inconsistent PGs or a monitor out of quorum: stop and use the [runbooks](../../runbooks/README.md).

## 14. Post-operation checks

Record the decision, the evidence and who approved it in the [change request](../../../templates/change-request.md).

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/upgrade/>
- <https://docs.ceph.com/en/latest/releases/>
- <https://docs.ceph.com/en/umbrella/rados/operations/health-checks/>
