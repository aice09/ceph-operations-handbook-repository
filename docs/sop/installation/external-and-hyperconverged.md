---
title: "Hyperconverged, external and Kubernetes-hosted clusters"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Hyperconverged, external and Kubernetes-hosted clusters

> **CAUTION** — these layouts share hosts or credentials between Ceph and other platforms. A resource shortage or a wide key on one side affects the other.

## Choose the layout

| Layout | Ceph managed by | Good for | Drawback |
|---|---|---|---|
| Independent cluster, clients elsewhere | cephadm | Several consumers, separate life cycles, large scale | More hosts |
| Independent cluster, Kubernetes as a client (**external**) | cephadm | Same storage for Kubernetes, VMs and S3 | Two teams or tools to coordinate |
| **Kubernetes-hosted** | Rook | Storage for one Kubernetes cluster, GitOps | Storage depends on that Kubernetes cluster |
| **Hyperconverged** VMs and OSDs | cephadm, or the platform's own tool (Proxmox VE, for example) | Small sites, few hosts | Compute and storage compete; a host failure hits both |

An independent cluster does not depend on Kubernetes at all. Prefer it if more than one platform uses the storage, or if storage must survive the loss of the Kubernetes control plane.

**One manager per cluster.** Rook and cephadm must never manage the same Ceph cluster. The same is true for Proxmox VE and cephadm.

## Hyperconverged hosts

Reserve resources for Ceph first; what remains belongs to the VMs.

| Resource | Rule |
|---|---|
| Memory | Lower the OSD autotune ratio from 0.7 to 0.2 |
| CPU | Keep cores free for OSDs: 1 to 3 threads per HDD, 4 to 6 per NVMe. Do not overcommit them |
| Network | Separate VLANs for VM, public and cluster traffic; 25 Gb/s or more |
| Drives | OSD drives only for OSDs; monitors on the system SSD |
| Failure planning | The remaining hosts must carry the failed host's VMs **and** the recovery load |

```bash
ceph config set mgr mgr/cephadm/autotune_memory_target_ratio 0.2
ceph config set osd osd_memory_target_autotune true
ceph config get osd osd_memory_target_autotune
ceph orch ps --daemon-type osd
```

`ceph orch ps` shows the calculated limit in the column MEM LIM. Example: 256 GiB host, ratio 0.2, 8 OSDs: about 51 GiB for all daemons, near 6 GiB per OSD. To exclude a host and set the value by hand:

```bash
ceph orch host label add ceph-node-05 _no_autotune_memory
ceph config set osd/host:ceph-node-05 osd_memory_target 6G
```

Clients on OSD hosts: use librbd (QEMU does) or run clients in VMs. Kernel RBD or CephFS mounts directly on an OSD host can deadlock under memory pressure.

Hosts for the five-node hyperconverged example are those of [deployment scenarios](scenarios.md#five-node-production), without RGW if the CPUs are needed for VMs.

## External cluster for Kubernetes

Ceph stays under cephadm. Kubernetes gets only pools and restricted users.

1. On the Ceph side create a pool, a CephX user with minimal rights, and for CephFS a subvolume group.
2. Open 3300, 6789 and 6800-7568 from **all** Kubernetes nodes to all Ceph hosts ([ports and firewall](../../networking/ports-and-firewall.md)).
3. Check the nodes' kernels for `aes256k` support ([CephX key migration](../upgrades/cephx-key-migration.md)).
4. Connect with one of these:

| Way | Use when | Guide |
|---|---|---|
| ceph-csi directly | You need only volumes | [ceph-csi with an external cluster](../../kubernetes/ceph-csi/external-cluster.md) |
| Rook external mode | You already run Rook, or want its resources for object storage | Below |

[Rook or upstream ceph-csi](../../kubernetes/ceph-csi/rook-vs-upstream.md) compares them.

### Rook external mode

On the Ceph side, run the export script of **your** Rook version where `client.admin` works (inside `cephadm shell`, for example). Read it with `--dry-run` first: it creates users.

```bash
curl -fsSLO https://raw.githubusercontent.com/rook/rook/v1.21.5/deploy/examples/create-external-cluster-resources.py
python3 create-external-cluster-resources.py --rbd-data-pool-name k8s-rbd \
  --cephfs-filesystem-name cephfs --namespace rook-ceph \
  --k8s-cluster-name prod --restricted-auth-permission true \
  --format bash --dry-run
```

Run it again without `--dry-run` and with `--output rook-export.sh`. The output holds **secret keys**: mode 0600, pass it on through a secret store, delete it afterwards. `--cephx-key-type aes` or `aes256k` selects the key type.

On the Kubernetes side:

```bash
git clone --single-branch --branch v1.21.5 https://github.com/rook/rook.git
cd rook/deploy/examples
kubectl create -f crds.yaml -f common.yaml -f csi-operator.yaml
kubectl create -f operator.yaml -f common-external.yaml -f cluster-external.yaml
source ./rook-export.sh
bash import-external-cluster.sh
kubectl -n rook-ceph get cephcluster
kubectl get storageclass
```

The cluster must reach `Connected`.

## Kubernetes-hosted with Rook

Rook 1.21.5 supports Kubernetes 1.32 to 1.37 and Ceph 19.2.0 and later, 20.2.1 and later, and 21.2.0 and later.

Requirements: at least three worker nodes with raw, empty drives; `lvm2` on the nodes for encrypted OSDs, a metadata device or several OSDs per device; and the [hardware rules](hardware-sizing.md) for each node.

```bash
git clone --single-branch --branch v1.21.5 https://github.com/rook/rook.git
cd rook/deploy/examples
kubectl create -f crds.yaml -f common.yaml -f csi-operator.yaml
kubectl create -f operator.yaml
kubectl -n rook-ceph rollout status deployment/rook-ceph-operator
```

Do not apply `cluster.yaml` unchanged in production: it uses all nodes and all empty devices. Name them:

```yaml
apiVersion: ceph.rook.io/v1
kind: CephCluster
metadata:
  name: rook-ceph
  namespace: rook-ceph
spec:
  cephVersion:
    image: quay.io/ceph/ceph:v20.2.6
    allowUnsupported: false
  dataDirHostPath: /var/lib/rook
  mon:
    count: 3
    allowMultiplePerNode: false
  mgr:
    count: 2
  dashboard:
    enabled: true
    ssl: true
  storage:
    useAllNodes: false
    useAllDevices: false
    nodes:
      - name: k8s-storage-01
        devices:
          - name: /dev/disk/by-id/REPLACE_WITH_DISK_ID_01
      - name: k8s-storage-02
        devices:
          - name: /dev/disk/by-id/REPLACE_WITH_DISK_ID_02
      - name: k8s-storage-03
        devices:
          - name: /dev/disk/by-id/REPLACE_WITH_DISK_ID_03
```

```bash
kubectl create -f cluster-prod.yaml
kubectl -n rook-ceph get cephcluster -w
kubectl create -f toolbox.yaml
kubectl -n rook-ceph exec deploy/rook-ceph-tools -- ceph -s
```

For a test on one node use `cluster-test.yaml`.

Differences from the rest of this handbook when Rook manages the cluster:

- Change the custom resources, not the daemons. `ceph orch` and `cephadm` commands do not apply.
- Upgrades change `cephVersion.image`; Rook does the rolling restart.
- `/var/lib/rook` on the nodes holds monitor data. Losing it on a majority of nodes means disaster recovery, so exclude it from node clean-up and reprovisioning.
- Drain one storage node at a time, and wait for `active+clean`.

> **UNVERIFIED** — no Kubernetes cluster was available for this page, so nothing here was run. Rook file names, the support
> matrix and the export script options were checked against the Rook 1.21.5 sources. The `kubectl` sequence and the
> `cluster-prod.yaml` file name (a file you create from the example) still need a test on a non-production cluster.

## Validation

[Post-installation validation](post-install-validation.md) applies to all layouts. For hyperconverged hosts, also run the VMs' peak load and a recovery **at the same time**, and look at client latency.

## Official references

- [OSD memory autotuning](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
- [Rook quickstart](https://rook.io/docs/rook/v1.21/Getting-Started/quickstart/)
- [Rook external cluster](https://rook.io/docs/rook/v1.21/CRDs/Cluster/external-cluster/external-cluster/)
- [Rook examples, v1.21.5](https://github.com/rook/rook/tree/v1.21.5/deploy/examples)
