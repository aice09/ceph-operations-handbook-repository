---
title: "Workload examples"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "ceph-csi"
verified: "2026-12-22"
---

# Workload examples

Complete files are in [`examples/kubernetes`](../../../examples/kubernetes/). They were checked against Kubernetes schemas, not run on a cluster. Image tags are pinned; replace them with digests from your own registry for production.

| Workload | File | Storage |
|---|---|---|
| Single pod | [`rbd/pod.yaml`](../../../examples/kubernetes/rbd/pod.yaml) | RBD, RWO |
| StatefulSet, one disk per replica | [`workloads/statefulset-rbd.yaml`](../../../examples/kubernetes/workloads/statefulset-rbd.yaml) | RBD, RWO |
| PostgreSQL | [`workloads/postgresql-rbd.yaml`](../../../examples/kubernetes/workloads/postgresql-rbd.yaml) | RBD, RWOP, `Retain` |
| Shared web content | [`cephfs/shared-app.yaml`](../../../examples/kubernetes/cephfs/shared-app.yaml) | CephFS, RWX |
| Datasets, training, model serving | [`workloads/ml-training-cephfs.yaml`](../../../examples/kubernetes/workloads/ml-training-cephfs.yaml) | CephFS RWX and ROX, RBD scratch |
| Backup and restore | [`workloads/backup-restore-jobs.yaml`](../../../examples/kubernetes/workloads/backup-restore-jobs.yaml) | RGW S3 |

```bash
kubectl apply -f examples/kubernetes/workloads/namespace.yaml
```

## Which storage for which workload

| Question | Yes | No |
|---|---|---|
| Must several nodes write the same files? | CephFS | next |
| Is it a database, queue or VM disk? | RBD | next |
| Does the program speak S3? | [RGW](../object-storage-s3-cosi.md) | RBD for one pod, CephFS for many |

## StatefulSet

```bash
kubectl apply -f examples/kubernetes/workloads/statefulset-rbd.yaml
kubectl -n storage-demo rollout status sts/kv --timeout=5m
kubectl -n storage-demo get pvc -l app=kv
kubectl -n storage-demo delete pod kv-1
kubectl -n storage-demo wait --for=condition=Ready pod/kv-1 --timeout=180s
kubectl -n storage-demo exec kv-1 -- cat /data/index.html
```

`kv-1` returns with the same claim, `data-kv-1`, even on another node. `persistentVolumeClaimRetentionPolicy: Retain` keeps claims when you scale down or delete the set; you remove them deliberately.

## PostgreSQL

Create the password first. It is generated in place and never shown.

```bash
kubectl -n storage-demo create secret generic orders-db --from-literal=password="$(openssl rand -hex 24)"
kubectl apply -f examples/kubernetes/workloads/postgresql-rbd.yaml
kubectl -n storage-demo rollout status sts/orders-db --timeout=10m
kubectl -n storage-demo exec orders-db-0 -- psql -U orders -d orders -c 'select version()'
```

Why the file looks as it does:

- **One replica.** Raising `replicas` creates empty, unrelated databases. For high availability use a PostgreSQL operator with streaming replication, one RBD volume per instance.
- **`ReadWriteOncePod`.** Two PostgreSQL processes on one data directory corrupt it. This blocks the second pod at the scheduler.
- **`Retain`.** Deleting the claim leaves the data.
- **`PGDATA` in a subdirectory.** The mount root can contain `lost+found`, and initdb refuses a non-empty directory.
- **Long startup probe.** Crash recovery after a node loss can take minutes. The probe allows five before kubelet restarts the container; raise it for a large WAL.
- **No fsync tuning.** Leave `fsync` and `synchronous_commit` on. Ceph acknowledges a write only when all active replicas in the acting set have it, which is what the database expects.

Ceph replicates the volume already, but Ceph replication does not protect against a dropped table. Keep the backup job.

## Machine learning on CephFS

Flow in the example: `dataset-load` writes shards to a working volume; a snapshot freezes version 1; `dataset-v1` mounts that snapshot `ReadOnlyMany`; four indexed training pods read their share and write checkpoints to `model-store`; `model-server` serves from there.

```bash
FILE=examples/kubernetes/workloads/ml-training-cephfs.yaml
kubectl apply -f "$FILE"
kubectl -n storage-demo wait --for=condition=Complete job/dataset-load --timeout=30m
kubectl -n storage-demo get volumesnapshot dataset-v1
```

Applying everything at once can snapshot the working volume **before** the load has finished. In a pipeline apply the snapshot and later objects only after the wait succeeds. If you applied it in one go, delete the Job `train`, the claim `dataset-v1` and the snapshot, then apply the file again.

Practices that matter at scale:

| Practice | Reason |
|---|---|
| Few large shards (100 MB to 1 GB) instead of millions of small files | Each open and stat goes to the MDS |
| Immutable dataset versions through snapshots | Reproducible training, and read-only mounts need no write locks |
| Write to a temporary name, fsync, rename | A killed pod leaves the previous checkpoint intact |
| One checkpoint file per rank | Several writers on one file force synchronous I/O |
| Scratch data on an ephemeral RBD volume or local disk | Keeps temporary files off the MDS; removed with the pod |
| Spread dataset directories | One very hot directory is served by one MDS rank; see [MDS pinning](advanced.md#cephfs-metadata-pinning) |

Read throughput is limited by OSD disks and node network, not by CSI. Measure with your real loader before you buy accelerators.

Model storage: write each run to its own directory, and treat published directories as read-only. For very large model fleets or access from outside the cluster, S3 is easier to version and share.

## Backup and restore

`orders-db-backup` dumps the database to a temporary RBD volume, checks that the dump can be read, and uploads it with a checksum to S3. `orders-db-restore` is suspended and restores into a **new** database, `orders_restore`, so that it cannot overwrite live data.

Create the bucket, its Secret and its ConfigMap as in [object storage](../object-storage-s3-cosi.md#bucket-for-an-application), then:

```bash
kubectl apply -f examples/kubernetes/workloads/backup-restore-jobs.yaml
kubectl -n storage-demo create job --from=cronjob/orders-db-backup backup-now
kubectl -n storage-demo wait --for=condition=Complete job/backup-now --timeout=1h
kubectl -n storage-demo logs job/backup-now --all-containers
```

Test the restore on a schedule; an untested backup is a guess:

```bash
kubectl -n storage-demo patch job orders-db-restore -p '{"spec":{"suspend":false}}'
kubectl -n storage-demo wait --for=condition=Complete job/orders-db-restore --timeout=2h
kubectl -n storage-demo exec orders-db-0 -- psql -U orders -d orders_restore -c '\dt+'
```

Compare row counts of important tables with production. A Job runs once: delete and apply it again for the next test, and drop `orders_restore` in between.

Limits of this example:

- The recovery point is one day. Use WAL archiving for less.
- A bucket in the **same** Ceph cluster does not survive the loss of that cluster. Point `S3_ENDPOINT` at another site.
- Objects are not encrypted by the job. Use server-side encryption or encrypt before upload if the bucket is shared.
- Expiry is a [bucket lifecycle rule](../object-storage-s3-cosi.md#lifecycle), not part of the job.

For file volumes, mount a snapshot (`ReadOnlyMany` on CephFS, a restored claim on RBD) in the backup pod and copy from there, so that the source does not change during the backup.

## Clean up

The `storage-demo` namespace contains claims with reclaim policy `Delete`. Deleting the namespace deletes their data. Volumes of class `csi-rbd-retain` remain as `Released` PVs. Read [RBD deletion](rbd.md#delete) first.

## Official references

- [ceph-csi examples](https://github.com/ceph/ceph-csi/tree/v3.18.2/examples)
- [CephFS best practices](https://docs.ceph.com/en/umbrella/cephfs/app-best-practices/)
