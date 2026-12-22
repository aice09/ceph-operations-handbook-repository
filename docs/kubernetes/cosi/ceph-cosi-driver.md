---
title: "Enable the Ceph COSI driver through Rook"
doc_type: guide
classification: CAUTION
applies_to: "Rook v1.21.5 (deploy/examples/cosi); COSI v0.2.2 (objectstorage.k8s.io/v1alpha1); ceph-cosi driver image quay.io/ceph/cosi v0.1.4 as listed in Rook images.txt; Ceph Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "Rook"
verified: "2026-12-23"
---

# Enable the Ceph COSI driver through Rook

> **CAUTION** — the COSI user created here holds bucket and user capabilities on the object store. Anyone who can read
> the COSI user's Secret can manage every bucket in that store. Keep the scope of the user as narrow as your
> environment allows (see section 3).

## 1. Scope

This guide covers enabling the Ceph COSI driver that Rook starts, and the Rook objects it needs. It does not cover
running the Ceph COSI driver outside Rook. Rook v1.21.5 documents COSI as experimental.

## 2. Components

```mermaid
flowchart LR
  A[COSI controller] --> B[CephCOSIDriver]
  B --> C[Ceph COSI driver pod]
  C --> D[CephObjectStoreUser cosi]
  D --> E[RGW object store]
```

| Component | Source | Role |
|---|---|---|
| COSI controller and CRDs | `kubernetes-sigs/container-object-storage-interface` at `v0.2.2` | Defines and reconciles `BucketClaim`, `BucketClass`, `Bucket`, `BucketAccessClass` and `BucketAccess`. |
| `CephCOSIDriver` | Rook `deploy/examples/cosi/cephcosidriver.yaml` | Tells the Rook operator to deploy the Ceph COSI driver. |
| Ceph COSI driver | Image `quay.io/ceph/cosi` v0.1.4 (Rook `images.txt`) | Creates buckets and access credentials in RGW. |
| `CephObjectStoreUser` `cosi` | Rook example | The RGW user the driver uses. |

## 3. Privileges

The example in `examples/kubernetes/cosi/cephcosidriver.yaml` grants the user `"*"` user capabilities and `"*"` bucket
capabilities. That is Rook's example value and it is broader than the driver needs. Narrow it after you confirm
which operations your driver version performs.

> **UNVERIFIED** — the minimum RGW user and bucket capabilities that the Ceph COSI driver v0.1.4 needs. Check the driver
> source (`quay.io/ceph/cosi` build) or ask the Rook project. Until then, keep `"*"` only in a dedicated store.

## 4. Enable the COSI controller

Rook's documentation applies the COSI CRDs and controller from the upstream repository at the matching tag:

```bash
kubectl apply -k 'github.com/kubernetes-sigs/container-object-storage-interface//?ref=v0.2.2'
```

Rook's documentation names the `container-object-storage-system` namespace for the controller. Confirm the namespace
after the apply:

```bash
kubectl get pods -A | grep -i cosi
```

## 5. Create the object store user and driver

Replace `REPLACE_WITH_OBJECT_STORE_NAME` in `examples/kubernetes/cosi/cephcosidriver.yaml` with your `CephObjectStore`
name, then apply the file. The file contains the `CephCOSIDriver` and the `CephObjectStoreUser`:

```bash
kubectl apply -f examples/kubernetes/cosi/cephcosidriver.yaml
kubectl -n rook-ceph get cephcosidriver,cephobjectstoreuser
```

Rook creates a Secret for the `cosi` user in the `rook-ceph` namespace. Its name follows Rook's naming
(`rook-ceph-object-user-<store>-cosi`). Read the name from `kubectl -n rook-ceph get secrets`, and do not print the
Secret's data. Use the name in the `BucketClass` and `BucketAccessClass` parameters (see [bucket-claims.md](bucket-claims.md)).

## 6. Validation

- `kubectl get pods -A | grep -i cosi` shows the controller and the driver pod `Running`.
- `kubectl get cephcosidriver -n rook-ceph` shows the driver object.
- The `cosi` user exists: `kubectl -n rook-ceph get cephobjectstoreuser cosi`.

## 7. Known limits

- COSI is experimental in Rook v1.21.5.
- The handbook pages assume Rook manages the object store. The RGW side is covered in
  [RGW users, buckets and quotas](../../storage/rgw/users-buckets-quotas.md).

## 8. Official references

- Rook COSI documentation (v1.21.5 `Documentation/Storage-Configuration/Object-Storage-RGW/ceph-cosi-driver.md`)
- <https://github.com/kubernetes-sigs/container-object-storage-interface/tree/v0.2.2>
- <https://docs.ceph.com/en/umbrella/radosgw/admin/>
