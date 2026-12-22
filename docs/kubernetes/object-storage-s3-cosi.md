---
title: "Object storage for Kubernetes: S3 users, bucket claims, COSI"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x; checked against Ceph 21.2.2 source and docs, Rook v1.21.5, COSI v0.2.2"
deployment: "cephadm RGW, Rook"
verified: "2026-12-23"
---

# Object storage for Kubernetes: S3 users, bucket claims, COSI

> **CRITICAL** — removing a bucket or an RGW user deletes data, and it cannot be undone. The page also rotates S3 keys,
> which breaks any client that still uses the old key. The removal and rotation steps have their own
> `STOP — CONFIRM` blocks.

Object storage is **not CSI**. Nothing is mounted. The application speaks S3 over HTTPS to the RADOS Gateway (RGW), and
Kubernetes only stores the endpoint and the keys. ceph-csi plays no part in this page; see the
[ceph-csi index](ceph-csi/README.md) for block and file volumes.

## Site values

```bash
APP=app-orders                         # RGW user, one per application
NS=storage-demo                        # application namespace
BUCKET=orders-backup                   # bucket name
S3_ENDPOINT=https://s3.example.com     # RGW endpoint behind the load balancer
```

## Three ways to give an application a bucket

| Way | Who creates the bucket | Status in this handbook | Needs Rook |
|---|---|---|---|
| **RGW user and Secret** | You, with `radosgw-admin` and an S3 client | Plain Ceph and Kubernetes objects; the default choice | No |
| **ObjectBucketClaim** | Rook, from a `StorageClass` with provisioner `rook-ceph.ceph.rook.io/bucket` | Rook API (`objectbucket.io/v1alpha1`), not a Kubernetes standard | Yes |
| **COSI** | COSI controller and Ceph COSI driver | Experimental: COSI is `pre-alpha` and Rook documents the driver as experimental | Yes, in practice |

Choose the first way unless you already run Rook. Then ObjectBucketClaims are convenient. COSI is for test clusters
only; see [COSI](#cosi).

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

Use one RGW user per application. The user, its quotas and the key handling are covered in
[RGW users, keys, buckets and quotas](../storage/rgw/users-buckets-quotas.md). This section shows the steps that the
Kubernetes objects depend on.

### 1. User with limits

Run this on a host with the admin keyring, for example from `cephadm shell`. Every command here writes to files or
to the admin API; none of them prints a key.

```bash
umask 077
WORK=$(mktemp -d)
radosgw-admin user create --uid="$APP" --display-name="orders app" --max-buckets=5 > "$WORK/user.json"
radosgw-admin quota set --quota-scope=user --uid="$APP" --max-size=10G --max-objects=100000
radosgw-admin quota enable --quota-scope=user --uid="$APP"
radosgw-admin user info --uid="$APP" | jq '{max_buckets, user_quota}'
```

`--max-size` accepts B, K, M, G and T suffixes, and a negative value disables the limit
([admin guide, quotas](https://docs.ceph.com/en/umbrella/radosgw/admin/)). The `user create` output contains the
secret key, which is why it goes to a private file.

Lab output (19.2.3):

```json
{"max_buckets":5,"user_quota":{"enabled":true,"check_on_raw":false,"max_size":10737418240,"max_size_kb":10485760,"max_objects":100000}}
```

### 2. Secret and ConfigMap

The objects below are named like the ones a Rook ObjectBucketClaim creates, so the application can keep the same
names if you move to Rook later. The keys do not match exactly: Rook's ConfigMap has `BUCKET_HOST` and `BUCKET_PORT`
and no `S3_ENDPOINT` ([Rook OBC documentation](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Object-Storage-RGW/ceph-object-bucket-claim.md)).
Code that reads `S3_ENDPOINT` must change when you move.

```bash
jq -j '.keys[0].access_key' "$WORK/user.json" > "$WORK/AWS_ACCESS_KEY_ID"
jq -j '.keys[0].secret_key' "$WORK/user.json" > "$WORK/AWS_SECRET_ACCESS_KEY"
kubectl -n "$NS" create secret generic "$BUCKET" \
  --from-file="$WORK/AWS_ACCESS_KEY_ID" --from-file="$WORK/AWS_SECRET_ACCESS_KEY"
kubectl -n "$NS" create configmap "$BUCKET" \
  --from-literal=S3_ENDPOINT="$S3_ENDPOINT" \
  --from-literal=BUCKET_NAME="$BUCKET" \
  --from-literal=AWS_DEFAULT_REGION=us-east-1 \
  --from-literal=AWS_REQUEST_CHECKSUM_CALCULATION=when_required \
  --from-literal=AWS_RESPONSE_CHECKSUM_VALIDATION=when_required
rm -r "$WORK"
```

> **UNVERIFIED** — the two `AWS_..._CHECKSUM_...` variables and their value `when_required`. They are AWS SDK settings,
> not Ceph ones, and the Ceph sources in this handbook do not define them. Check against the SDK version your
> application uses, and check that uploads succeed against your RGW.

> **UNVERIFIED** — whether RGW accepts any region for request signing, and how `CreateBucket` location constraints are
> compared with the zonegroup `api_name`. The value `us-east-1` is an example. Check by creating a bucket in a test
> store with the region you set.

Addressing style: RGW supports path-style and virtual-hosted-style access. Virtual-hosted-style needs the gateway FQDN
in [`rgw_dns_name`](https://docs.ceph.com/en/umbrella/radosgw/config-ref/) and a DNS record for the bucket subdomains.
Without them, use path-style requests. Path-style access is deprecated by AWS
([S3 common requests](https://docs.ceph.com/en/umbrella/radosgw/s3/commons/)).

### 3. Create the bucket

Run these as the application's user, so that the user owns the bucket. The keys are read from the Secret into the
shell environment, not printed:

```bash
export AWS_ACCESS_KEY_ID=$(kubectl -n "$NS" get secret "$BUCKET" -o jsonpath='{.data.AWS_ACCESS_KEY_ID}' | base64 -d)
export AWS_SECRET_ACCESS_KEY=$(kubectl -n "$NS" get secret "$BUCKET" -o jsonpath='{.data.AWS_SECRET_ACCESS_KEY}' | base64 -d)
export AWS_DEFAULT_REGION=us-east-1
aws --endpoint-url "$S3_ENDPOINT" s3api create-bucket --bucket "$BUCKET"
aws --endpoint-url "$S3_ENDPOINT" s3api put-bucket-versioning --bucket "$BUCKET" \
  --versioning-configuration Status=Enabled
```

Versioning keeps old object versions, so deleting an object does not free its space. Plan lifecycle rules for it: see [RGW lifecycle, bucket versioning and object lock](../storage/rgw/lifecycle-and-versioning.md).

### 4. Use it in a pod

Replace `REPLACE_WITH_S3_CLIENT_IMAGE` with an S3 client image that you have tested. The page does not pin an image.
The pod reads its environment only from the ConfigMap and the Secret; no key appears in the manifest.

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
      image: REPLACE_WITH_S3_CLIENT_IMAGE
      command: ["sh", "-c", "aws --endpoint-url \"$S3_ENDPOINT\" s3 ls \"s3://$BUCKET_NAME\""]
      envFrom:
        - configMapRef: {name: orders-backup}
        - secretRef: {name: orders-backup}
```

Save the manifest as `s3-client.yaml`, then:

```bash
kubectl apply -f s3-client.yaml
kubectl -n "$NS" logs pod/s3-client
```

Changing the Secret does not change the environment of a running pod. Restart the pod after a rotation.

If the RGW certificate comes from a private CA, mount the CA file in the pod and point the SDK at it. Do not disable
certificate verification.

> **UNVERIFIED** — the environment variable name that AWS SDKs read for a custom CA bundle. The Ceph sources in this
> handbook do not define it. Check the SDK documentation for your image.

## Validation

Check each layer, from the Ceph side to the pod:

```bash
radosgw-admin bucket stats --bucket="$BUCKET"
radosgw-admin user stats --uid="$APP" --sync-stats
kubectl -n "$NS" get secret "$BUCKET" -o json | jq '.data | keys'
kubectl -n "$NS" logs pod/s3-client
```

`user stats --sync-stats` updates the user's stored statistics from the current bucket state
([admin guide](https://docs.ceph.com/en/umbrella/radosgw/admin/)). Print only the key names of the Secret, as above.
Never print its values.

The gateway returns these documented S3 errors ([S3 common requests](https://docs.ceph.com/en/umbrella/radosgw/s3/commons/)):

| HTTP | Error | Meaning in the docs |
|---|---|---|
| 403 | `AccessDenied` | Access denied. |
| 403 | `UserSuspended` | The RGW user is suspended. See [Remove](#remove). |
| 403 | `RequestTimeTooSkewed` | The request time differs from the gateway clock. |
| 404 | `NoSuchBucket` | The bucket does not exist. |

> **UNVERIFIED** — the causes of `InvalidAccessKeyId`, `SignatureDoesNotMatch`, `QuotaExceeded` and checksum errors
> (`XAmzContentSHA256Mismatch`). They do not appear in the Ceph docs in this handbook. Reproduce each one in a test store
> and record the gateway response before you rely on the cause.

## Rotate the S3 keys

> **STOP — CONFIRM**
>
> Rotation creates a new key. Removing the old key with `key rm` breaks every client that still uses it.
>
> - [ ] Every pod that reads the Secret can be restarted, and the restart is scheduled.
> - [ ] The new key is in the Secret, and the pods have restarted and read it.
> - [ ] The validation commands above succeed with the new key.
> - [ ] Nothing else uses the old key. Check the gateway access log for it.

An RGW user can hold more than one S3 key. Create a second key, switch the application to it, and remove the old
key only after the switch is verified:

```bash
umask 077
WORK=$(mktemp -d)
OLD=$(radosgw-admin user info --uid="$APP" | jq -r '.keys[0].access_key')
radosgw-admin key create --uid="$APP" --key-type=s3 --gen-access-key --gen-secret > "$WORK/user.json"
jq -j --arg old "$OLD" '[.keys[] | select(.access_key!=$old)][0].access_key' "$WORK/user.json" > "$WORK/AWS_ACCESS_KEY_ID"
jq -j --arg old "$OLD" '[.keys[] | select(.access_key!=$old)][0].secret_key' "$WORK/user.json" > "$WORK/AWS_SECRET_ACCESS_KEY"
kubectl -n "$NS" create secret generic "$BUCKET" \
  --from-file="$WORK/AWS_ACCESS_KEY_ID" --from-file="$WORK/AWS_SECRET_ACCESS_KEY" \
  --dry-run=client -o yaml | kubectl -n "$NS" replace -f -
rm -r "$WORK"
```

`replace` is used instead of `apply` on purpose. `kubectl apply` stores the whole object, including the data, in the
`last-applied-configuration` annotation. Do not put key material in an annotation.

Restart the application, run the validation commands, and only then remove the old key:

```bash
radosgw-admin key rm --uid="$APP" --key-type=s3 --access-key="$OLD"
```

## Rook ObjectBucketClaim

Use this only with a Rook-managed object store. Rook provisions the bucket for an ObjectBucketClaim and writes the
access details into a Secret and a ConfigMap, both named after the claim. The official example is
[Rook's ObjectBucketClaim documentation](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Object-Storage-RGW/ceph-object-bucket-claim.md).

Rook writes these keys ([same page](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Object-Storage-RGW/ceph-object-bucket-claim.md)):

- ConfigMap: `BUCKET_HOST`, `BUCKET_PORT`, `BUCKET_NAME`
- Secret: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`

Two settings matter for safety:

- `reclaimPolicy: Delete` in the StorageClass makes Rook physically delete the bucket when the claim is deleted.
  `Retain` keeps the bucket. Rook's own example for `Retain` is `storageclass-bucket-retain.yaml` in the Rook repository.
- `additionalConfig` accepts only `maxObjects` and `maxSize` by default. Other fields, such as `bucketPolicy`, must be
  allowed by the administrator with the `ROOK_OBC_ALLOW_ADDITIONAL_CONFIG_FIELDS` setting in the
  `rook-ceph-operator-config` ConfigMap. Rook's documentation warns that these fields can break the object store for
  every user. Its `bucketOwner` field lets a claim author obtain the credentials of any RGW user they can name, so
  allow it only when every claim author is trusted with the whole store.

Read the claim's status and the generated objects; print only key names:

```bash
kubectl -n "$NS" get objectbucketclaim "$BUCKET" -o jsonpath='{.status.phase}{"\n"}'
kubectl -n "$NS" get configmap "$BUCKET" -o yaml
kubectl -n "$NS" get secret "$BUCKET" -o json | jq '.data | keys'
```

> **UNVERIFIED** — whether the claim status field `.status.phase` returns `Bound` with the Rook version in use. Rook's
> documentation in this handbook's sources does not show the status output. Check it in a test namespace.

If you already created the same objects by hand (step 2), use another claim name. The objects would collide.

## COSI

The Container Object Storage Interface gives buckets the role that CSI gives volumes. Its objects are `BucketClass`,
`BucketClaim`, `BucketAccessClass` and `BucketAccess`. The object model, the CRD fields, and the driver setup are
covered in [COSI index](cosi/README.md), [bucket claims](cosi/bucket-claims.md) and
[enable the Ceph COSI driver](cosi/ceph-cosi-driver.md). This page does not repeat them.

Status at the verification date:

| Part | State and source |
|---|---|
| COSI API | `objectstorage.k8s.io/v1alpha1`. The COSI v0.2.2 README states the status `pre-alpha`. |
| Rook driver | Rook documents COSI as experimental ([Rook COSI documentation](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Object-Storage-RGW/cosi.md)). |

**Do not build production on COSI yet.** Use it only in a test namespace on a test store.

Rook's example COSI user is created with `"*"` capabilities, which cover all users and buckets of the store. Protect its
Secret like an administrator key. The base [driver page](cosi/ceph-cosi-driver.md) explains the capabilities and why
they are broader than the driver needs.

> **UNVERIFIED** — the layout of the `BucketInfo` JSON document that the driver writes, and whether the application
> receives any environment variables from COSI. The handbook's COSI pages only describe the Secret key. Inspect a real
> Secret in a test namespace before you write a parser.

## Security

- One RGW user per application. Do not share keys between applications. Use bucket policies to share a bucket
  ([bucket policies](https://docs.ceph.com/en/umbrella/radosgw/bucketpolicy/), and
  [RGW identity and policies](../security/rgw-identity-and-policies.md)).
- Caps grant access to the Admin Ops API (`radosgw-admin caps add`), not to S3 objects. An application user needs none.
- Serve RGW with TLS, also inside the cluster network.
- Restrict egress of the application pods to the RGW address with a NetworkPolicy.
- Set quotas on every user. Without a quota, one application can fill the data pool that every user shares.
- Keep key material out of logs, shell history and annotations. Write it to files with mode `600`, as in the steps above.

## Remove

> **STOP — CONFIRM**
>
> Removing a bucket or a user with its data cannot be undone. Versioning does not help once the bucket is gone.
>
> - [ ] `radosgw-admin bucket stats --bucket="$BUCKET"` shows what you expect to lose.
> - [ ] The bucket is not the only copy of any backup.
> - [ ] No other application uses it. Check the bucket policy and the gateway access log.
> - [ ] The application's pods are stopped, and the Secret and ConfigMap are deleted.
> - [ ] You have read the [removal procedure for RGW](../sop/removal/remove-rgw.md).

First take the access away and wait. Suspending the user is reversible:

```bash
radosgw-admin user suspend --uid="$APP"
radosgw-admin user info --uid="$APP" | jq .suspended
```

`user enable` reverses a suspension. Once a user is suspended, its requests fail with `UserSuspended`, so watch the
application for errors during the wait.

After the wait, delete the bucket and its objects, then the user:

```bash
radosgw-admin bucket rm --bucket="$BUCKET" --purge-objects
radosgw-admin user rm --uid="$APP"
```

`--purge-objects` removes the bucket's objects before the bucket. `user rm --purge-data` would also purge all data
associated with the user ([admin guide, removing a user](https://docs.ceph.com/en/umbrella/radosgw/admin/)). Do not
add it to get past an error. Read the error first.

> **UNVERIFIED** — the behavior of `user rm` when the user still owns buckets. The Ceph sources in this handbook do not
> include the RGW user code. Check it in a test store before you rely on it.

## Official references

- [RGW admin guide (Umbrella)](https://docs.ceph.com/en/umbrella/radosgw/admin/)
- [RGW S3 common requests (Umbrella)](https://docs.ceph.com/en/umbrella/radosgw/s3/commons/)
- [RGW bucket policies (Umbrella)](https://docs.ceph.com/en/umbrella/radosgw/bucketpolicy/)
- [RGW configuration reference (Umbrella)](https://docs.ceph.com/en/umbrella/radosgw/config-ref/)
- [Rook object bucket claims (v1.21.5)](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Object-Storage-RGW/ceph-object-bucket-claim.md)
- [Rook COSI (v1.21.5)](https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Object-Storage-RGW/cosi.md)
- [Container Object Storage Interface v0.2.2](https://github.com/kubernetes-sigs/container-object-storage-interface/tree/v0.2.2)

## Related pages

- [RGW users, keys, buckets and quotas](../storage/rgw/users-buckets-quotas.md)
- [RGW lifecycle, bucket versioning and object lock](../storage/rgw/lifecycle-and-versioning.md)
- [RGW deployment](../storage/rgw/deploy-rgw.md)
- [S3 API](../api/s3-api.md)
- [RGW identity and policies](../security/rgw-identity-and-policies.md)
- [COSI index](cosi/README.md)
- [ceph-csi index](ceph-csi/README.md)
- [Remove RGW](../sop/removal/remove-rgw.md)
