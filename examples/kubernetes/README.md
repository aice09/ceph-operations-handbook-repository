# Kubernetes examples

Manifests and Helm values referenced by [docs/kubernetes](../../docs/kubernetes/README.md). Every file is a template:
replace each `REPLACE_WITH_…` value, and never commit a filled-in Secret.

| Path | Used by | What it is |
|---|---|---|
| `ceph-csi/rbd/values.yaml` | [install-rbd.md](../../docs/kubernetes/ceph-csi/install-rbd.md) | Helm values for `charts/ceph-csi-rbd` at tag v3.18.2 |
| `ceph-csi/rbd/secret.yaml` | install-rbd.md, [security.md](../../docs/kubernetes/ceph-csi/security.md) | RBD CephX Secret (`userID`, `userKey`) |
| `ceph-csi/rbd/storageclass.yaml` | [storageclasses.md](../../docs/kubernetes/ceph-csi/storageclasses.md) | RBD StorageClass, RWO |
| `ceph-csi/rbd/encrypted-storageclass.yaml` | [encryption.md](../../docs/kubernetes/ceph-csi/encryption.md) | RBD StorageClass with LUKS2 encryption |
| `ceph-csi/rbd/volumesnapshotclass.yaml` | [snapshots-and-clones.md](../../docs/kubernetes/ceph-csi/snapshots-and-clones.md) | RBD VolumeSnapshotClass |
| `ceph-csi/rbd/volumesnapshot.yaml` | snapshots-and-clones.md | Snapshot of `rbd-pvc` |
| `ceph-csi/rbd/pvc.yaml`, `pvc-restore.yaml`, `pvc-clone.yaml`, `pvc-block.yaml` | snapshots-and-clones.md, [workloads.md](../../docs/kubernetes/ceph-csi/workloads.md) | Filesystem PVC, restore, clone, raw block |
| `ceph-csi/rbd/statefulset.yaml` | workloads.md | StatefulSet with one RBD volume per replica |
| `ceph-csi/cephfs/values.yaml` | [install-cephfs.md](../../docs/kubernetes/ceph-csi/install-cephfs.md) | Helm values for `charts/ceph-csi-cephfs` |
| `ceph-csi/cephfs/secret.yaml` | install-cephfs.md | CephFS CephX Secret |
| `ceph-csi/cephfs/storageclass.yaml` | storageclasses.md | CephFS StorageClass, RWX capable |
| `ceph-csi/cephfs/volumesnapshotclass.yaml` | snapshots-and-clones.md | CephFS VolumeSnapshotClass |
| `ceph-csi/cephfs/pvc-rwx.yaml`, `deployment-rwx.yaml` | workloads.md | RWX PVC shared by two pods |
| `ceph-csi/kms/encryption-kms-config.yaml` | encryption.md | KMS ConfigMap with the `metadata` (Secret-backed) type |
| `cosi/cephcosidriver.yaml` | [ceph-cosi-driver.md](../../docs/kubernetes/cosi/ceph-cosi-driver.md) | Rook `CephCOSIDriver` and the COSI user |
| `cosi/bucketclass.yaml`, `bucketaccessclass.yaml` | [bucket-claims.md](../../docs/kubernetes/cosi/bucket-claims.md) | COSI classes |
| `cosi/bucketclaim.yaml`, `bucketaccess.yaml` | bucket-claims.md | A bucket request and its credentials Secret |
| `s3/rook-obc.yaml` | [object-storage-s3-cosi.md](../../docs/kubernetes/object-storage-s3-cosi.md) | Rook StorageClass and ObjectBucketClaim (Rook only, not COSI) |
| `s3/bucket-access.yaml` | object-storage-s3-cosi.md | Manual ConfigMap and Secret for one RGW bucket; do not apply with `rook-obc.yaml` |
| `s3/validate-job.yaml` | object-storage-s3-cosi.md | Job that writes, reads back and deletes a test object through RGW |
| `workloads/namespace.yaml` | [workloads.md](../../docs/kubernetes/ceph-csi/workloads.md) | Namespace `storage-demo` with baseline Pod Security |
| `workloads/statefulset-rbd.yaml` | workloads.md | StatefulSet with one RWO RBD volume per replica, headless Service |
| `workloads/postgresql-rbd.yaml` | workloads.md | Single-instance PostgreSQL on RBD (RWOP claim) |
| `workloads/ml-training-cephfs.yaml` | workloads.md | CephFS datasets from a snapshot, indexed training Job, RWX model server |
| `workloads/backup-restore-jobs.yaml` | [operations.md](../../docs/kubernetes/ceph-csi/operations.md) | Nightly `pg_dump` to RGW S3 as a CronJob, and a suspended restore Job into a new database |
| `ceph-csi/snapshots/rbd-group-snapshot.yaml` | [snapshots-and-clones.md](../../docs/kubernetes/ceph-csi/snapshots-and-clones.md) | RBD VolumeGroupSnapshotClass and a crash-consistent group snapshot (feature must be enabled) |
| `ceph-csi/snapshots/cephfs-snapshot-restore.yaml` | snapshots-and-clones.md | CephFS restore from a snapshot: writable clone and shallow read-only view |
| `ceph-csi/rbd/volumeattributesclass.yaml` | [advanced.md](../../docs/kubernetes/ceph-csi/advanced.md) | krbd QoS limits through VolumeAttributesClass (Alpha) |
| `ceph-csi/rbd/storageclass-topology.yaml` | [storageclasses.md](../../docs/kubernetes/ceph-csi/storageclasses.md) | RBD StorageClass with one pool per zone (topology-constrained pools) |
| `ceph-csi/rbd/static-pv.yaml` | advanced.md | PV and PVC for an existing RBD image (`staticVolume`) |
| `ceph-csi/rbd/block-rwop.yaml` | workloads.md | Raw block PVC with ReadWriteOncePod and a pod that uses it |
| `ceph-csi/cephfs/static-pv.yaml` | advanced.md | PV and PVC for an existing CephFS subvolume (`rootPath`) |
| `ceph-csi/cephfs/shared-app.yaml` | workloads.md | RWX content volume: writer CronJob and three readers |

## Checks

```bash
cd ~/ceph-operations-handbook-repository
python3 -c "import yaml,glob; [list(yaml.safe_load_all(open(f))) for f in glob.glob('examples/kubernetes/**/*.yaml', recursive=True)]; print('all parse')"
```

Helm values files are not Kubernetes objects. Check their keys against `charts/*/values.yaml` at the same tag before
you install.
