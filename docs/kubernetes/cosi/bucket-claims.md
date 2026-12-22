---
title: "Create COSI bucket claims and access secrets"
doc_type: guide
classification: CAUTION
applies_to: "COSI v0.2.2 (objectstorage.k8s.io/v1alpha1 CRDs); Rook v1.21.5 driver rook-ceph.ceph.objectstorage.k8s.io; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "Rook"
verified: "2026-12-23"
---

# Create COSI bucket claims and access secrets

> **CAUTION** — a `BucketClass` with `deletionPolicy: Delete` deletes the bucket when its claim is deleted. The examples
> here use `Retain`. Check the policy before you delete a claim.

## 1. Object model

```mermaid
flowchart TD
  A[BucketClass] --> B[BucketClaim]
  B --> C[Bucket]
  D[BucketAccessClass] --> E[BucketAccess]
  B --> E
  E --> F[Secret with BucketInfo JSON]
```

| Kind | Scope | Required spec fields (COSI v0.2.2 CRD) |
|---|---|---|
| `BucketClass` | Cluster | `driverName`, `deletionPolicy` |
| `BucketClaim` | Namespace | `protocols` |
| `Bucket` | Cluster (created by the controller) | `bucketClaim`, `bucketClassName`, `driverName`, `protocols` |
| `BucketAccessClass` | Cluster | `driverName`, `authenticationType` |
| `BucketAccess` | Namespace | `bucketAccessClassName`, `bucketClaimName`, `credentialsSecretName` |

## 2. Values that must match the CRD

- `protocols` and `protocol` accept the COSI v0.2.2 enum value `S3`. Rook's example writes `s3`, which the Go enum
  does not list. Use `S3` in the manifests in this handbook.
- `authenticationType` is required and must be exactly `Key` or `IAM`. The COSI v0.2.2 sidecar compares the value with
  these constants (`sidecar/pkg/bucketaccess/bucketaccess_controller.go`); any other spelling, such as the `KEY` in
  Rook's example, is treated as an unknown type.

> **UNVERIFIED** — whether the Rook driver v1.21.5 accepts `S3` and `Key`, or only the lowercase and uppercase forms in
> Rook's examples. Check with the driver: create a `BucketAccessClass` in a test namespace, then `kubectl describe` it
> and the `BucketAccess`, and look for validation or driver errors. Do not use a production store for this test.

## 3. Create the classes

Replace `REPLACE_WITH_COSI_USER_SECRET_NAME` in the manifests with the Secret name from
[ceph-cosi-driver.md](ceph-cosi-driver.md), then apply:

```bash
kubectl apply -f examples/kubernetes/cosi/bucketclass.yaml
kubectl apply -f examples/kubernetes/cosi/bucketaccessclass.yaml
```

`bucketclass.yaml` sets `deletionPolicy: Retain`. `bucketaccessclass.yaml` sets `authenticationType: Key`.

## 4. Create a claim and access

Replace `REPLACE_WITH_APP_NAMESPACE` with the application namespace, then apply the claim and the access request:

```bash
kubectl apply -f examples/kubernetes/cosi/bucketclaim.yaml
kubectl apply -f examples/kubernetes/cosi/bucketaccess.yaml
```

The `BucketAccess` makes the controller write a Secret named by `credentialsSecretName` in the same namespace. The
Secret holds a `BucketInfo` JSON document with the endpoint, bucket name and credentials.

## 5. Consume the credentials

Mount the Secret in the application pod, or read it through `envFrom`. Do not print its values in shared logs. Read the
field names from the Secret keys, not the values:

```bash
kubectl -n APP_NAMESPACE get secret sample-access-secret -o jsonpath='{.data}' | tr ',' '\n' | cut -d: -f1
```

The `BucketInfo` JSON carries the endpoint and bucket name. Decode it inside the application, not on a shared
terminal.

## 6. Validation

- `kubectl -n APP_NAMESPACE get bucketclaim sample-bucket` shows the claim as bound.
- `kubectl get bucket` lists the bucket created for the claim.
- `kubectl -n APP_NAMESPACE get bucketaccess sample-access` shows no error in its status.
- From a test pod with the Secret mounted, an S3 client lists the bucket. Use the endpoint from the RGW service
  (see [S3 API](../../api/s3-api.md)).

## 7. Known limits

- COSI v0.2.2 and the Rook driver are at different stages of maturity. Treat the object model as experimental.
- Bucket quotas and users are managed on the RGW side. See [RGW users, buckets and quotas](../../storage/rgw/users-buckets-quotas.md).

## 8. Official references

- <https://github.com/kubernetes-sigs/container-object-storage-interface/tree/v0.2.2>
- Rook COSI documentation (v1.21.5)
- <https://docs.ceph.com/en/umbrella/radosgw/s3/>
