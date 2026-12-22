---
title: "Object storage for Kubernetes: S3, bucket claims, COSI"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm RGW, Rook"
verified: "2026-12-22"
---

# Object storage for Kubernetes: S3, bucket claims, COSI

Object storage is **not CSI**. Nothing is mounted: the application speaks S3 over HTTPS to the RADOS Gateway (RGW), and Kubernetes only stores the endpoint and the keys. ceph-csi plays no part. The page is CRITICAL because of [removal](#remove).

## Three ways to give an application a bucket

| Way | Who creates the bucket | Maturity | Works without Rook |
|---|---|---|---|
| **RGW user and Secret** | You, with `radosgw-admin` and an S3 client | Stable; all parts are plain Ceph and Kubernetes | Yes |
| **ObjectBucketClaim** | Rook | Used in production; a Rook API, not a Kubernetes standard | No |
| **COSI** | COSI controller and Ceph driver | **Pre-alpha / experimental** | In theory |

Choose the first unless you already run Rook. Then ObjectBucketClaims are convenient.

```mermaid
flowchart LR
  subgraph k8s[Kubernetes]
    app[Application pod]
    sec[Secret: keys<br/>ConfigMap: endpoint, bucket]
    sec -- envFrom --> app
  end
  adm[radosgw-admin, Rook or COSI] -- creates user, bucket --> rgw
  adm -- writes --> sec
  app -- S3 over HTTPS --> rgw[RGW behind a load balancer] --> rados[(RADOS)]
```

## Bucket for an application

One RGW user per application. The `radosgw-admin` and S3 steps below were run on a 19.2.3 lab.

### 1. User with limits

```bash
umask 077
APP=app-orders
WORK=$(mktemp -d)
radosgw-admin user create --uid="$APP" --display-name="orders app" --max-buckets=5 > "$WORK/user.json"
radosgw-admin quota set --quota-scope=user --uid="$APP" --max-size=10G --max-objects=100000
radosgw-admin quota enable --quota-scope=user --uid="$APP"
radosgw-admin user info --uid="$APP" | jq '{max_buckets, user_quota}'
```

Lab output (19.2.3):

```json
{"max_buckets":5,"user_quota":{"enabled":true,"check_on_raw":false,"max_size":10737418240,"max_size_kb":10485760,"max_objects":100000}}
```

The output of `user create` contains the secret key. The commands above write it to a private file, not to the terminal.

### 2. Secret and ConfigMap

The names match what a Rook claim produces, so that the application does not change if you move later.

```bash
NS=storage-demo
jq -j '.keys[0].access_key' "$WORK/user.json" > "$WORK/AWS_ACCESS_KEY_ID"
jq -j '.keys[0].secret_key' "$WORK/user.json" > "$WORK/AWS_SECRET_ACCESS_KEY"
kubectl -n "$NS" create secret generic orders-backup \
  --from-file="$WORK/AWS_ACCESS_KEY_ID" --from-file="$WORK/AWS_SECRET_ACCESS_KEY"
kubectl -n "$NS" create configmap orders-backup \
  --from-literal=S3_ENDPOINT=https://s3.example.com \
  --from-literal=BUCKET_NAME=orders-backup \
  --from-literal=AWS_DEFAULT_REGION=us-east-1 \
  --from-literal=AWS_REQUEST_CHECKSUM_CALCULATION=when_required \
  --from-literal=AWS_RESPONSE_CHECKSUM_VALIDATION=when_required
rm -r "$WORK"
```

[`s3/bucket-access.yaml`](../../examples/kubernetes/s3/bucket-access.yaml) shows the same objects as YAML.

`AWS_DEFAULT_REGION` is needed by the SDKs for signing. RGW generally accepts any region for signing, but bucket creation compares the location with the zonegroup's API name. Use path-style addressing unless wildcard DNS is set up for RGW.

### 3. Create the bucket

Run as the application's user, so that the user owns the bucket. The commands assume that the two key variables of step 2 and `AWS_DEFAULT_REGION` are set in the environment.

```bash
export S3_ENDPOINT=https://s3.example.com
aws --endpoint-url "$S3_ENDPOINT" s3api create-bucket --bucket orders-backup
aws --endpoint-url "$S3_ENDPOINT" s3api put-bucket-versioning --bucket orders-backup \
  --versioning-configuration Status=Enabled
```

The lab used `s3cmd mb` for the same step. The `aws` commands were not run.

### 4. Use it in a pod

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: s3-client
  namespace: storage-demo
spec:
  restartPolicy: Never
  containers:
    - name: app
      image: docker.io/amazon/aws-cli:2.31.0
      command: ["sh", "-c", "aws --endpoint-url \"$S3_ENDPOINT\" s3 ls \"s3://$BUCKET_NAME\""]
      envFrom:
        - configMapRef: {name: orders-backup}
        - secretRef: {name: orders-backup}
```

Changing the Secret does not change the environment of a running pod: restart it after a rotation.

If the RGW certificate comes from a private CA, mount the CA file and set `AWS_CA_BUNDLE`. Do not disable verification.

## Validation

[`s3/validate-job.yaml`](../../examples/kubernetes/s3/validate-job.yaml) writes an object, reads it back, compares it and removes it.

```bash
kubectl apply -f examples/kubernetes/s3/validate-job.yaml
kubectl -n storage-demo wait --for=condition=Complete job/s3-validate --timeout=120s
kubectl -n storage-demo logs job/s3-validate
```

| Error | Cause |
|---|---|
| `InvalidAccessKeyId` | Key removed or mistyped; the lab showed this with a 403 after `key rm` |
| `SignatureDoesNotMatch` | Secret key has a newline, or a proxy rewrites the Host header |
| `RequestTimeTooSkewed` | Clock of node or RGW is wrong |
| `QuotaExceeded` | User or bucket quota |
| `NoSuchBucket` with a correct name | Client uses virtual-host style, but DNS or `rgw_dns_name` is missing |
| Checksum or `XAmzContentSHA256Mismatch` errors from new SDKs | Set the two `AWS_..._CHECKSUM_...` variables to `when_required` |

On the Ceph side: `radosgw-admin bucket stats --bucket=orders-backup` and `radosgw-admin user stats --uid=app-orders --sync-stats`.

## Lifecycle

Expiry belongs in the bucket, where it works even when Kubernetes does not. This rule keeps dumps for 30 days and removes unfinished uploads:

```json
{
  "Rules": [
    {
      "ID": "expire-dumps",
      "Status": "Enabled",
      "Filter": {"Prefix": "pgdump/"},
      "Expiration": {"Days": 30},
      "NoncurrentVersionExpiration": {"NoncurrentDays": 7},
      "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 3}
    }
  ]
}
```

```bash
aws --endpoint-url "$S3_ENDPOINT" s3api put-bucket-lifecycle-configuration \
  --bucket orders-backup --lifecycle-configuration file://lifecycle.json
aws --endpoint-url "$S3_ENDPOINT" s3api get-bucket-lifecycle-configuration --bucket orders-backup
```

```bash
radosgw-admin lc list
```

In the lab an equivalent expiry rule was set with `s3cmd` and appeared in `radosgw-admin lc list` as `UNINITIAL`, meaning not yet processed. Lifecycle runs once a day in a time window, so objects do not disappear on the minute. A rule deletes data without asking: check the prefix twice. More in [policies, versioning and lifecycle](../storage/rgw/policies-versioning-lifecycle.md).

The backup job in this handbook also writes `pgdump/LATEST`. It is rewritten every night, so the rule never catches it while backups run.

## Rotate the S3 keys

An RGW user can have two keys, so rotation needs no interruption:

```bash
umask 077
APP=app-orders
WORK=$(mktemp -d)
OLD=$(radosgw-admin user info --uid="$APP" | jq -r '.keys[0].access_key')
radosgw-admin key create --uid="$APP" --key-type=s3 --gen-access-key --gen-secret > "$WORK/user.json"
jq -j --arg old "$OLD" '[.keys[] | select(.access_key!=$old)][0].access_key' "$WORK/user.json" > "$WORK/AWS_ACCESS_KEY_ID"
jq -j --arg old "$OLD" '[.keys[] | select(.access_key!=$old)][0].secret_key' "$WORK/user.json" > "$WORK/AWS_SECRET_ACCESS_KEY"
kubectl -n storage-demo create secret generic orders-backup \
  --from-file="$WORK/AWS_ACCESS_KEY_ID" --from-file="$WORK/AWS_SECRET_ACCESS_KEY" \
  --dry-run=client -o yaml | kubectl apply -f -
rm -r "$WORK"
```

Restart the application and run the validation job. Only then remove the old key:

```bash
radosgw-admin key rm --uid=app-orders --key-type=s3 --access-key="$OLD"
```

## Rook ObjectBucketClaim

Needs a Rook-managed or Rook-connected object store. [`s3/rook-obc.yaml`](../../examples/kubernetes/s3/rook-obc.yaml) has a StorageClass (provisioner `rook-ceph.ceph.rook.io/bucket`) and a claim.

```bash
kubectl apply -f examples/kubernetes/s3/rook-obc.yaml
kubectl -n storage-demo get objectbucketclaim orders-backup -o jsonpath='{.status.phase}{"\n"}'
kubectl -n storage-demo get configmap orders-backup -o yaml
kubectl -n storage-demo get secret orders-backup -o json | jq '.data | keys'
```

Rook creates a user, a bucket, and in the claim's namespace a Secret (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`) and a ConfigMap (`BUCKET_HOST`, `BUCKET_PORT`, `BUCKET_NAME`), both named like the claim. There is no `S3_ENDPOINT`; build it from host and port. If you follow the manual way above in the same namespace, choose another claim name, because the objects would collide.

- `reclaimPolicy: Delete` in the StorageClass deletes the bucket **with its contents** when the claim is deleted. The example uses `Retain`.
- `additionalConfig` accepts only `maxObjects` and `maxSize` by default. Other fields, such as bucket policy, must be allowed by the administrator in the Rook operator settings, since they let namespace users change access rules.

## COSI

The Container Object Storage Interface wants to be for buckets what CSI is for volumes: `BucketClass`, `BucketClaim`, `BucketAccessClass`, `BucketAccess`.

Status at the verification date:

| Part | State |
|---|---|
| API | `objectstorage.k8s.io/v1alpha1`; the project documents breaking changes on the way to `v1alpha2` |
| COSI v0.2.2 | Its README carries the status "pre-alpha" |
| [ceph-cosi](https://github.com/ceph/ceph-cosi) | Calls itself a sample driver, with limits on access policies; its default manifests use moving `canary` and `latest` images |
| Rook | Deploys the driver through `CephCOSIDriver` and calls it experimental |

**Do not build production on it yet.** For a test cluster with Rook:

```bash
kubectl apply -k 'github.com/kubernetes-sigs/container-object-storage-interface//?ref=v0.2.2'
kubectl apply -f examples/kubernetes/s3/cosi-rook.yaml
kubectl -n storage-demo get bucketclaim,bucketaccess
kubectl -n storage-demo get secret cosi-demo-credentials -o json | jq '.data | keys'
```

[`s3/cosi-rook.yaml`](../../examples/kubernetes/s3/cosi-rook.yaml) creates an RGW user `cosi` whose capabilities cover **all** users and buckets of the store, because the driver creates users with it. Protect that Secret like an administrator key.

The application receives one Secret key, `BucketInfo`, with a JSON document. It must parse the file; there are no environment variables. The JSON layouts shown in the Rook and the ceph-cosi documentation differ, so inspect the real one before you write a parser.

## Security

- One user per application; no shared keys. Use bucket policies to share between applications.
- The user needs no `--caps`: those are for the admin API.
- Serve RGW with TLS, also inside the cluster network.
- Limit egress of pods to the RGW address with a NetworkPolicy.
- Set quotas. An unlimited user can fill the data pool, and a full pool stops all tenants.

## Remove

> **STOP — CONFIRM**
>
> Removing a bucket or user with its data cannot be undone. Versioning does not help once the bucket is gone.
>
> - [ ] `radosgw-admin bucket stats --bucket=orders-backup` shows what you expect to lose.
> - [ ] The bucket is not the only copy of a backup.
> - [ ] No other application uses it: check the bucket policy and the RGW access log.
> - [ ] The application's pods are stopped, and the Secret is deleted.

First take the access away, wait a few days, then delete. `user suspend` is reversible:

```bash
radosgw-admin user suspend --uid=app-orders
radosgw-admin user info --uid=app-orders | jq .suspended
```

Deleting the bucket and its objects:

```bash
radosgw-admin bucket rm --bucket=orders-backup --purge-objects
radosgw-admin user rm --uid=app-orders
```

`user rm` refuses while the user still owns buckets. Do not add `--purge-data` to get past that; look at what is left.

## Related pages

- [RGW users and buckets](../storage/rgw/users-buckets.md)
- [Backup and restore jobs that use this bucket](ceph-csi/workloads.md#backup-and-restore)

## Official references

- [RGW admin guide](https://docs.ceph.com/en/umbrella/radosgw/admin/)
- [Rook object bucket claims](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Object-Storage-RGW/ceph-object-bucket-claim.md)
- [Rook COSI](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Object-Storage-RGW/cosi.md)
- [COSI v0.2.2](https://github.com/kubernetes-sigs/container-object-storage-interface/tree/v0.2.2)
