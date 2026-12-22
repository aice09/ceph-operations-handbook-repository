---
title: "ceph-csi security: secrets, RBAC, pod security and key migration"
doc_type: guide
classification: CRITICAL
applies_to: "ceph-csi v3.18.2; Kubernetes v1.34-1.36; Ceph Squid 19.2.6+, Tentacle 20.2.4+, Umbrella 21.2.x (CVE-2025-30156 fix)"
deployment: "ceph-csi"
verified: "2026-12-23"
---

# ceph-csi security: secrets, RBAC, pod security and key migration

> **STOP — CONFIRM** — the CephX key migration section rotates credentials that running volumes may depend on. A mistake
> locks Kubernetes out of new mounts until the Secret is fixed. Do not start the key steps until every line is true:
>
> - [ ] Ceph is on 19.2.6+, 20.2.4+ or 21.2.x, and `ceph versions` shows one version
> - [ ] Every node that maps or mounts volumes has a kernel that accepts `aes256k` (Linux 7.0 or backport), or you keep `aes` for those nodes
> - [ ] `ceph-common` on the hosts is 19.2.6+ or 20.2.4+ where the host runs `rbd` or `mount.ceph`
> - [ ] A maintenance window is booked, and the storage owner and the Kubernetes owner have both agreed to it
> - [ ] A backup of each CSI Secret (in an encrypted store) exists before any rotation
> - [ ] A rollback Secret with the old key exists

Most of this page is about the least privileges, secrets and pod security. The last section is the CephX migration,
which is part of the CVE-2025-30156 fix.

## 1. Secrets

- Each StorageClass names its CephX Secret. Every operation (provision, expand, publish, stage, snapshot) uses the Secret
  of its own key. The chart's `secret` value creates one Secret; the examples use the same name everywhere.
- Use the least-privilege user from [ceph-preparation.md](ceph-preparation.md). Never create a Secret with `client.admin`.
- Create the Secret from a file kept out of git, with `umask 077`. Delete the file after `kubectl create -f`.
- Never run `kubectl get secret -o yaml` or `kubectl describe secret` in a shared place. The last-applied annotation
  holds the data as well (the handbook's Secret-annotation rule applies).
- Restrict `get`, `list` and `watch` on Secrets in the driver namespaces to the people who run the storage platform.
- The CephX key in a Secret is a long-lived credential. Rotate it with the procedure below when a person with access
  leaves, when a node is compromised, or on the schedule your policy sets.

## 2. RBAC

The chart creates a ServiceAccount and ClusterRole for the provisioner and the node plugin when `rbac.create: true`
(the default). The upstream RBD manifests name them `rbd-csi-provisioner` (with ClusterRole
`rbd-external-provisioner-runner`) and `rbd-csi-nodeplugin`; the CephFS manifests have their own names. The provisioner
watches the whole cluster, so its ClusterRole reads PVCs, PVs, snapshots and Secrets. Do not widen these roles for other
workloads. To audit them, read the ClusterRole rules in the release's rendered manifests (`helm template`).

## 3. Pod security

- The node plugin container runs `privileged: true` with `SYS_ADMIN`, and the pod uses `hostNetwork: true`. It mounts
  host `/dev`, `/sys`, `/lib/modules` and the kubelet plugin directory. This is required to map devices and mount
  filesystems.
- The v3.18.2 provisioner manifest does not set privileged mode on its containers.
- The namespace must admit privileged pods. The Pod Security Admission label is UNVERIFIED in these sources.
- `deploy/scc.yaml` is an OpenShift SecurityContextConstraints example. It allows host network, host PID, host IPC,
  host ports and host directory volumes. Apply it only on OpenShift and only to the driver's ServiceAccounts.
- Keep the node plugin in a namespace that only platform staff can change, because a compromised node plugin has
  access to every CephX key it stages.

## 4. Network access

The node plugin needs to reach the monitors and the OSDs on the Ceph public network. The `netNamespaceFilePath` option
(see [troubleshooting.md](troubleshooting.md#network-to-the-monitors)) runs `rbd map` and `mount` in a long-lived network
namespace. Use it only if you understand the plugin-restart behaviour in the upstream examples README.

## 5. ServiceAccount restriction for CephFS

The CephFS driver can limit a subvolume to named ServiceAccounts. It needs `podInfoOnMount: true` on the CSIDriver and
a controller-publish Secret in the StorageClass. The restriction is stored as subvolume metadata
(`.cephfs.csi.ceph.com/serviceaccount`). See the CephFS deploy doc for the `ceph fs subvolume metadata set` and
`metadata rm` commands.

## 6. Cluster-side hardening

- Transport encryption between clients and the monitors and OSDs is covered in
  [msgr2 and encryption](../../networking/msgr2-and-encryption.md).
- `auth_allowed_ciphers` and `auth_preferred_cipher` control which CephX key types the cluster accepts and issues. These
  are set on the monitors with `ceph mon set`.

## 7. CephX key migration (aes to aes256k)

CVE-2025-30156 added the `aes256k` CephX key type. The fixed releases are 19.2.6, 20.2.4 and 21.2.0 and later
(the [release support matrix](../../releases/release-support-matrix.md) lists the current floor). The cluster's
migration SOP is [cephx-key-migration.md](../../sop/upgrades/cephx-key-migration.md). This section covers only the
CSI keys.

The CSI keys follow these rules:

- Rotating a key with `ceph auth rotate` retires the old key. Plan the Secret update in the same window.
- `aes256k` needs host kernel support. Without it, the rotated key cannot map volumes on that node.
- The upstream Rook page says rotated CSI keys take effect only for new PVC mounts. That is Rook's description.
  UNVERIFIED for ceph-csi v3.18.2 directly: whether already-mounted volumes keep working and when the driver rereads
  the Secret.

### Steps

1. Allow both key types on the monitors and confirm (from `auth-config-ref`):

   ```bash
   ceph --format=json mon dump | jq -r '.auth_allowed_ciphers | map(.name) | join (",")'
   ceph mon set auth_allowed_ciphers aes,aes256k
   ```

2. Confirm kernels and client packages on every node that will map or mount CSI volumes. Keep `aes` for nodes that fail
   this check.

3. Rotate the RBD user in a window, saving the new keyring to a file with a restrictive umask. Do not print it.

   ```bash
   umask 077
   ceph auth rotate --key-type=aes256k client.csi-rbd > csi-rbd.keyring
   ```

4. Put the new key into the RBD Secret manifest without printing it, then apply the Secret. Create one new PVC and mount
   it on one node. Remove `csi-rbd.keyring` when done.

   ```bash
   sed -i "s|REPLACE_WITH_CSI_RBD_USER_KEY|$(ceph-authtool csi-rbd.keyring -n client.csi-rbd --print-key)|" rbd-secret.yaml
   kubectl apply -f rbd-secret.yaml
   rm -f csi-rbd.keyring
   ```

   Run this with `set +o history` in an interactive shell, and delete `rbd-secret.yaml` afterwards. The key is passed as
   an argument to `sed`, which other local users can see in `ps` for a moment; do it on a workstation you control.

5. Repeat for `client.csi-cephfs`.

6. Keep `aes` accepted until every CSI user has moved. Then, under a separate change, follow the migration SOP's
   later steps.

The SOP recommends a second admin key before touching `client.admin`. Never use `client.admin` for CSI, including this
migration.

### Rook users

Rook manages CSI keys through `spec.security.cephx.csi` on the CephCluster. Set `keyType` there and use
`keyRotationPolicy: KeyGeneration` to rotate. `keepPriorKeyCountMax` keeps the prior generation available while the
new one spreads. Rook's guidance is to keep `keyType: aes` until every node runs kernel 7.0 or later. See
[rook-vs-upstream.md](rook-vs-upstream.md).

### Health warnings

`AUTH_INSECURE_CLIENT_KEY_TYPE` is raised while clients still use `aes`. It clears after the client keys move. Rook
documents muting it temporarily; do not mute it in a cluster you do not run with Rook.

## Validation

- `ceph health detail` no longer lists `AUTH_INSECURE_CLIENT_KEY_TYPE` for the CSI users once all of them are rotated.
- A new PVC binds, maps and mounts on each node class (`kubectl get pvc`; pod `df -h`).
- Old keyring files are gone: `ls -l csi-*.keyring` shows nothing.

## Rollback

Put the old key back into the Secret only if the old key still exists in Ceph. `ceph auth rotate` retires the old key,
so this may not be possible. If the new key does not work on one node class, restore the Secret from its backup and
keep `aes` on that node class.

## Official references

- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/capabilities.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/docs/cephfs/deploy.md>
- <https://github.com/ceph/ceph-csi/blob/v3.18.2/deploy/scc.yaml>
- <https://github.com/rook/rook/blob/v1.21.5/Documentation/Storage-Configuration/Advanced/cephx-key-rotation.md>
- <https://docs.ceph.com/en/umbrella/security/CVE-2025-30156/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/auth-config-ref/>
