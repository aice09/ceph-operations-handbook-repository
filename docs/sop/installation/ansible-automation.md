---
title: "Automated deployment with Ansible"
doc_type: guide
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "cephadm"
verified: "2026-12-22"
---

# Automated deployment with Ansible

> **CAUTION** — the playbooks install packages and change repositories on every host in the inventory. Test them on a staging inventory first.

## Which project

| | `cephadm-ansible` | `ceph-ansible` |
|---|---|---|
| Does | Prepares hosts and wraps `cephadm` and `ceph orch` in modules | Installs and configures all daemons itself |
| Orchestrator | cephadm | None; not integrated with it |
| Status (repository, December 2026) | Maintained | README: "still maintained for the time being but it is encouraged to migrate to cephadm" |
| New clusters | **Use this** | Do not start with it |

`ceph-ansible` branches:

| Branch | Ceph | Remark |
|---|---|---|
| `stable-8.0` | Reef | Ceph release is end of life |
| `stable-9.0` | Squid | Newest stable branch |
| `main` | Tentacle, Umbrella | Development branch, "used with caution" |
| `stable-7.0` and older | Quincy and older | Deprecated |

If you run `ceph-ansible` today, plan the move to cephadm. Its playbook `infrastructure-playbooks/cephadm-adopt.yml` automates the conversion: [adopt-legacy-cluster.md](adopt-legacy-cluster.md).

## Install cephadm-ansible

```bash
git clone https://github.com/ceph/cephadm-ansible
cd cephadm-ansible
git log -1 --format=%H
```

Record the commit and use the same one everywhere. The project also publishes a collection: `ansible-galaxy collection install ceph.cephadm`.

| Playbook | Purpose |
|---|---|
| `cephadm-preflight.yml` | Repository, Podman, LVM2, chrony, cephadm |
| `cephadm-distribute-ssh-key.yml` | Installs the cluster's SSH key on the hosts |
| `cephadm-clients.yml` | Configures client hosts |
| `cephadm-set-container-insecure-registries.yml` | Registries without TLS; laboratory only |
| `cephadm-purge-cluster.yml` | **Destroys a cluster.** Not covered here: use the [decommission SOP](../removal/decommission-cluster.md) |

## Inventory

```ini
[ceph]
ceph-node-01 ansible_host=10.10.10.11 ceph_labels="['_admin','mon','mgr','osd']"
ceph-node-02 ansible_host=10.10.10.12 ceph_labels="['_admin','mon','mgr','osd']"
ceph-node-03 ansible_host=10.10.10.13 ceph_labels="['mon','osd']"

[admin]
ceph-node-01
```

`[admin]` holds the bootstrap host and `[clients]` client hosts. `ceph_labels` is our own variable, used below.

## Preflight

```bash
ansible-playbook -i hosts cephadm-preflight.yml \
  --extra-vars "ceph_origin=community ceph_release=umbrella" --check --diff
ansible-playbook -i hosts cephadm-preflight.yml \
  --extra-vars "ceph_origin=community ceph_release=umbrella"
```

- **Always pass `ceph_release`.** The README names `tentacle` as the default, but the `ceph_defaults` role contains `quincy`, which is end of life.
- `--check` cannot simulate every task, so an error there is not always a real one.

## Bootstrap and services

Save this as `deploy.yml` in the `cephadm-ansible` directory, so that Ansible finds the modules in `library/`:

```yaml
- name: Bootstrap the first node
  hosts: admin
  become: true
  gather_facts: false
  tasks:
    - name: Bootstrap
      cephadm_bootstrap:
        mon_ip: "{{ ansible_host }}"
        image: quay.io/ceph/ceph:v21.2.2
        cluster_network: 10.10.20.0/24

    - name: Read the public key of the cluster
      ansible.builtin.slurp:
        src: /etc/ceph/ceph.pub
      register: ceph_pub

- name: Distribute the cluster key
  hosts: ceph
  become: true
  gather_facts: false
  tasks:
    - name: Authorize the key
      ansible.posix.authorized_key:
        user: root
        key: "{{ hostvars[groups['admin'][0]].ceph_pub.content | b64decode }}"

- name: Hosts and services
  hosts: admin
  become: true
  gather_facts: false
  tasks:
    - name: Add the hosts
      ceph_orch_host:
        name: "{{ item }}"
        address: "{{ hostvars[item].ansible_host }}"
        labels: "{{ hostvars[item].ceph_labels }}"
      loop: "{{ groups['ceph'] }}"

    - name: Monitors by label
      ceph_orch_apply:
        spec: |
          service_type: mon
          placement:
            label: mon

    - name: OSDs on flash drives
      ceph_orch_apply:
        spec: |
          service_type: osd
          service_id: all_flash
          placement:
            label: osd
          spec:
            data_devices:
              rotational: 0
              size: '1T:'

    - name: A cluster option
      ceph_config:
        action: set
        who: global
        option: osd_pool_default_min_size
        value: "2"
```

```bash
ansible-galaxy collection install ansible.posix
ansible-playbook -i hosts deploy.yml --syntax-check
ansible-playbook -i hosts deploy.yml
```

- `cephadm_bootstrap` uses `mon_ip` with an underscore, and does nothing if the cluster already exists.
- `ceph_orch_apply` reads **one** YAML document per task, so use a task per service.
- The modules offer no preview. Test OSD filters by hand with `ceph orch apply -i osd.yaml --dry-run` before you automate them.
- Registry logins: use `cephadm_registry_login` and keep the password in Ansible Vault with `no_log: true`.

> **UNVERIFIED** — the playbook passed `ansible-playbook --syntax-check` with the modules of the repository, except the `ansible.posix.authorized_key` task: that collection could not be downloaded in the build environment. Nothing was run against hosts.

## Day 2

Use Ansible for the operating system (packages, users, NTP, firewall) and `ceph orch` for Ceph. Before OS updates with reboots, put one host at a time into maintenance and wait for `active+clean` in between ([node reboot](../lifecycle/node-shutdown-reboot.md)). Set `serial: 1` in such plays.

## Validation

```bash
sudo cephadm shell -- ceph -s
sudo cephadm shell -- ceph orch host ls
sudo cephadm shell -- ceph orch ls
```

Then [post-install-validation.md](post-install-validation.md).

## Official references

- [cephadm-ansible](https://github.com/ceph/cephadm-ansible)
- [ceph-ansible](https://github.com/ceph/ceph-ansible)
- [Installing Ceph](https://docs.ceph.com/en/umbrella/install/)
