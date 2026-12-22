---
title: "Install cephadm in an isolated (airgapped) environment"
doc_type: sop
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-23"
---

# Install cephadm in an isolated (airgapped) environment

> **CAUTION** — the cluster pulls every image from your own registry. A wrong or missing image, or an insecure registry on
> some hosts only, shows up later as daemons that cannot start. Test the registry from every host before bootstrap.

## 1. Purpose

Bootstrap and run a cephadm cluster on hosts that cannot reach the internet. Every Ceph and monitoring image comes from a
local registry that you fill from a staging host with internet access.

## 2. Scope

Hosts with no route to `quay.io` or other public registries. Covers the local registry, the images to push, the
monitoring image settings, and the bootstrap with a local image. Upgrades in an airgapped site use the same registry and
are covered in [cephadm upgrade](../upgrades/cephadm-upgrade.md).

## 3. Applicable versions

Verified against Umbrella 21.2.2 documentation (`doc/cephadm/install.rst`, section "Deployment in an Isolated
Environment") and the cephadm source (`src/cephadm/cephadm.py`). The image tag below is an example; pin the tag you use.

## 4. Deployment method

cephadm, with images from a local registry. The cephadm executable itself must also come from a source you can reach:
copy the distribution package or the `cephadm` file into the site before you start.

## 5. Prerequisites

- A registry host on the isolated network with enough disk for the Ceph and monitoring images. Upstream runs the
  registry as a container with `registry:2`.
- A staging host with internet access, to pull and export the images.
- Every cluster host can reach the registry host on its port (5000 in the examples).
- The Podman or Docker host configuration is ready on every host to trust the registry. Plain-HTTP registries need an
  insecure entry on every host.
- The cephadm executable and its dependencies are on each host, from your internal mirror.

## 6. Required privileges

Root on the registry host and on every cluster host. Editing `registries.conf` and running containers both need root.

## 7. Risk assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Image missing from the registry | Medium | Daemon deployment fails on that host | Push every image in section 9 step 3 and list them with `curl` against the registry API |
| Insecure registry trusted on the bootstrap host only | High | Other hosts fail to pull | Configure every host, and check with `podman pull` on each |
| Images pulled from upstream by mistake | Low | Air gap broken; policy breach | Pin the image with `--image` to the local registry path |
| Registry host not backed up | Medium | Loss of the image set | Back it up with the same schedule as other site data |
| Monitoring images left at public defaults | High | Prometheus, Grafana, etc. pull from the internet | Set all four `container_image_*` options in the initial config |

## 8. Pre-operation health checks

On the staging host:

```bash
podman --version
podman pull quay.io/ceph/ceph:v21.2.2
```

On each cluster host, before bootstrap, with the registry name set:

```bash
REGISTRY=registry.example.internal:5000
podman pull "$REGISTRY/ceph/ceph:v21.2.2"
```

Both must succeed. A pull that fails on any host stops this SOP until it is fixed.

## 9. Procedure

### Step 1 — Run the local registry

On the registry host, run the registry container from the upstream example. The `-v` path holds the image data and must
be on a disk with room for the images:

```bash
podman run --privileged -d --name registry -p 5000:5000 \
  -v /var/lib/registry:/var/lib/registry --restart=always registry:2
```

The `registry:2` image is not in the cluster's image set. Pull it on the staging host and carry it across the same way as the other images (general airgap practice, not upstream text).

### Step 2 — Trust the insecure registry on every host

For a plain-HTTP registry, add an insecure entry to every cluster host. Upstream says this must be repeated for every host that
accesses the registry. Two ways:

- The `cephadm-set-container-insecure-registries.yml` playbook in [cephadm-ansible](ansible-automation.md) writes the entry
  to `/etc/containers/registries.conf` on all hosts in one run.
- By hand, add a `[[registry]]` block with `location` and `insecure = true` to `/etc/containers/registries.conf`.

A secure registry (TLS with a CA the hosts trust) needs no insecure entry. Use the registry login options in step 4 if it
asks for credentials.

### Step 3 — Push the images

On the staging host, pull each image, retag it to the local registry, and push it. The list is the set upstream names:

| Image | Upstream source example | Local path |
|---|---|---|
| Ceph | `quay.io/ceph/ceph:v21.2.2` | `ceph/ceph` |
| Prometheus | your pinned Prometheus image | `prometheus` |
| node-exporter | your pinned node-exporter image | `node_exporter` |
| Grafana | your pinned Grafana image | `grafana` |
| Alertmanager | your pinned Alertmanager image | `alertmanager` |

```bash
REGISTRY=registry.example.internal:5000
podman pull quay.io/ceph/ceph:v21.2.2
podman tag quay.io/ceph/ceph:v21.2.2 "$REGISTRY/ceph/ceph:v21.2.2"
podman push "$REGISTRY/ceph/ceph:v21.2.2"
```

Repeat for each monitoring image with its own local path. Use the same pattern and keep the tag, not `latest`.

### Step 4 — Log in to a registry that needs it

If the local registry needs credentials, bootstrap can take them. Use `--registry-json` with a file that has mode 600:

```bash
cephadm --image "$REGISTRY/ceph/ceph:v21.2.2" bootstrap --mon-ip 10.10.10.11 \
  --registry-json /root/registry.json --config /root/initial-ceph.conf
```

The JSON file shape is in [cephadm bootstrap](cephadm-bootstrap.md) section 9. Delete the file after bootstrap. Cephadm
stores the login in its config database, so other hosts added later also use it.

### Step 5 — Name the monitoring images in an initial config

Create a configuration file for the monitoring images. The option keys are the cephadm module settings
`container_image_prometheus`, `container_image_node_exporter`, `container_image_grafana` and `container_image_alertmanager`:

```bash
cat > /root/initial-ceph.conf <<'EOF'
[mgr]
mgr/cephadm/container_image_prometheus = registry.example.internal:5000/prometheus
mgr/cephadm/container_image_node_exporter = registry.example.internal:5000/node_exporter
mgr/cephadm/container_image_grafana = registry.example.internal:5000/grafana
mgr/cephadm/container_image_alertmanager = registry.example.internal:5000/alertmanager
EOF
```

The `--config` option of bootstrap merges this file. Upstream's text uses `--conf`; the argparse option in the source is
`--config` (short form `-c`), and argparse accepts an unambiguous prefix, so either spelling works. Write `--config`.

### Step 6 — Bootstrap from the local image

```bash
cephadm --image "$REGISTRY/ceph/ceph:v21.2.2" bootstrap --mon-ip 10.10.10.11 --config /root/initial-ceph.conf
```

Continue with [add hosts and services](add-hosts-and-services.md). Those steps also pull from the local registry, because
the image setting is stored cluster-wide.

### Step 7 — Check the image settings

```bash
cephadm shell -- ceph config get mgr mgr/cephadm/container_image_prometheus
cephadm shell -- ceph config get global container_image
```

Both must show the local registry path, not a public one.

## 10. Expected output

Illustrative output of the image check in step 7. Values are made up.

```text
Illustrative output
registry.example.internal:5000/prometheus
registry.example.internal:5000/ceph/ceph:v21.2.2
```

## 11. Validation

- On every host, `podman pull` of the Ceph image from the local registry succeeds.
- After the first host is added, `ceph orch ps` shows daemons running with the local image.
- `ceph health detail` shows no warning about a daemon that cannot pull its image or start after a pull failure.

## 12. Rollback

- Bootstrap failed: nothing to undo beyond the files cephadm wrote. See [cephadm bootstrap](cephadm-bootstrap.md) section 12.
- Wrong registry set: change the image with `ceph config set global container_image <new-path>` and redeploy the affected
  daemons with `ceph orch daemon redeploy` only after the new image is in the registry. This is the same procedure as an
  upgrade and carries its gates.
- Insecure entry added by mistake: remove the `[[registry]]` block on each host.

## 13. Escalation

- A host cannot pull from the registry: check DNS, the port, and the `registries.conf` entry on that host before anything else.
- A monitoring image is missing: deploy the rest first and escalate the monitoring stack separately.
- The registry has no room: stop. Do not delete images from the registry without a list of what other clusters use.

## 14. Post-operation checks

- Record the registry path and the list of pushed images with the change record.
- Add the image refresh to the registry's backup and to the upgrade plan.

## 15. Official references

- <https://docs.ceph.com/en/umbrella/cephadm/install/#deployment-in-an-isolated-environment>
- <https://docs.ceph.com/en/umbrella/install/containers/>
- <https://docs.ceph.com/en/umbrella/cephadm/services/monitoring/>
