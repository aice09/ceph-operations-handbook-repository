---
title: "librados bindings: C, C++ and Python"
doc_type: reference
classification: CAUTION
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# librados bindings: C, C++ and Python

> **CAUTION** — a librados client writes objects directly. Writing to a pool that other clients use can overwrite their
> data. Use a dedicated pool and a CephX user with caps limited to it.

## Which binding

| Binding | Package and entry point | Use it for |
|---|---|---|
| C (`librados.h`) | `librados` library | Stable ABI for other languages |
| C++ (`librados.hpp`) | `librados` library | Native C++ applications |
| Python (`rados` module) | Python bindings package for Ceph | Scripts, automation, tests |
| SQLite VFS | `libcephsqlite` | A SQLite database stored in RADOS |
| Object class SDK | Server-side code loaded into OSDs | Custom methods that run on the OSD |

The RADOS-level clients (librbd, libcephfs) and the gateways are built on librados. Use librados directly only when no
higher-level interface fits.

## Install

The Python module is a separate package from the Ceph daemons and clients. Install the package for your distribution
from the Ceph repository, or from the distribution, and confirm that `import rados` works. The upstream guide is
[Getting librados for Python](https://docs.ceph.com/en/umbrella/rados/api/python/). Do not `pip install` a package named
`rados` from an unknown index.

## Connect (Python)

The client needs a configuration file with the monitor addresses and a keyring for a CephX user. Create a user with only
the caps the application needs:

```bash
ceph auth get-or-create client.app01 mon 'allow r' osd 'allow rw pool=app01-objects' \
    -o /etc/ceph/ceph.client.app01.keyring
chmod 600 /etc/ceph/ceph.client.app01.keyring
```

The upstream example uses `client.admin`. Do not use it for an application.

```python
import rados

cluster = rados.Rados(
    conffile="/etc/ceph/ceph.conf",
    conf=dict(keyring="/etc/ceph/ceph.client.app01.keyring"),
    rados_id="app01",
)
cluster.connect()
try:
    ioctx = cluster.open_ioctx("app01-objects")
    try:
        ioctx.write_full("hello", b"Hello World!")
        print(ioctx.read("hello"))
        ioctx.remove_object("hello")
    finally:
        ioctx.close()
finally:
    cluster.shutdown()
```

The upstream calls used in this example are `Rados(conffile=..., conf=...)`, `connect()`, `open_ioctx()`, `write_full`,
`read`, `remove_object`, `close` and `shutdown`. The `rados_id` argument is set to match the user name without the
`client.` prefix.

> **UNVERIFIED** — that `rados.Rados` in 21.2.2 accepts a `rados_id` argument. The upstream example does not use it, and
> the signature was not read from the Python source in this session. Check with `python3 -c "import rados, inspect;
> print(inspect.signature(rados.Rados))"` on a host with the package installed, and drop the argument if it is absent.

Upstream describes `open_ioctx()` and `open_ioctx2(pool_id)`, `write_full()` for a whole-object write, and
`set_xattr()` and `list_objects()` for attributes and iteration. Iteration over `list_objects()` returns objects; calling
`read()` on each is the upstream pattern in the Python guide.

## C and C++

The upstream C tutorial connects with `rados_create`, reads the configuration, `rados_connect`, then
`rados_ioctx_create(cluster, poolname, &io)` and `rados_write` (see [librados (C)](https://docs.ceph.com/en/umbrella/rados/api/librados/)).
The C++ binding mirrors the same flow with `librados::Rados` and `librados::IoCtx`
([librados (C++)](https://docs.ceph.com/en/umbrella/rados/api/libradospp/)). Link against `librados` and include the
headers from the development package.

## Error handling

Every call returns an error. In Python the errors are `rados.Error` and its subclasses, such as `rados.ObjectNotFound`.
Catch the subclass you can handle, and let the rest propagate. Do not retry a write without checking whether the first
one landed.

## Official references

- <https://docs.ceph.com/en/umbrella/rados/api/librados-intro/>
- <https://docs.ceph.com/en/umbrella/rados/api/librados/>
- <https://docs.ceph.com/en/umbrella/rados/api/libradospp/>
- <https://docs.ceph.com/en/umbrella/rados/api/python/>
- <https://docs.ceph.com/en/umbrella/rados/api/libcephsqlite/>
- <https://docs.ceph.com/en/umbrella/rados/api/objclass-sdk/>
