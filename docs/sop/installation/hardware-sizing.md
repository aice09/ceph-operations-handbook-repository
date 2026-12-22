---
title: "Hardware sizing"
doc_type: guide
classification: SAFE
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-23"
---

# Hardware sizing

The numbers come from the upstream hardware recommendations (`doc/start/hardware-recommendations.rst` in the 21.2.2 tree) unless marked *rule of thumb*. Treat them as a starting point and benchmark your own workload. Items without a source or a rule-of-thumb mark are **UNVERIFIED**.

## Per daemon

| Daemon | CPU | RAM | Storage |
|---|---|---|---|
| OSD on HDD | 1 thread minimum, 3 recommended | 4 GB or more | 1 drive |
| OSD on NVMe | 4 threads minimum, 6 recommended; can use more | 4 GB or more; 8 GB is a common choice (*rule of thumb*) | 1 drive |
| MON | 2 cores | 5 GB or more | 100 GB SSD |
| MGR | 2 cores (*rule of thumb*) | Grows with the cluster | – |
| MDS | 2 cores with a high clock rate; mostly single-threaded | 8 GB or more; cache default is 4 GB | None locally |
| RGW | 4 cores (*rule of thumb*) | 4 to 8 GB (*rule of thumb*) | None locally |

Nodes that run only MON and MGR: 32 GB for a very small cluster, 64 GB up to 300 OSDs, 128 GB above.

## Memory for OSD hosts

`osd_memory_target` is 4 GiB by default. It is a target and not a limit: recovery can exceed it.

> Installed RAM > number of OSDs × `osd_memory_target` × 2, which leaves room for the OS and other daemons (upstream). The "plus 20 %" margin in the earlier draft is *rule of thumb*.

| Host | OSD target | OSD sum | Recommended RAM |
|---|---|---|---|
| 12 HDD | 4 GiB | 48 GiB | 96 to 128 GiB |
| 10 NVMe | 8 GiB (*rule of thumb*) | 80 GiB | 192 GiB (*rule of thumb*) |
| 24 HDD + 2 NVMe for DB | 5 GiB | 120 GiB | 256 GiB |

- Targets under 2 GB are not recommended. Upstream: at least 6 GiB can help with slow requests on HDD OSDs.
- cephadm divides memory by itself: it gives OSDs 70 % of the host's RAM (`mgr/cephadm/autotune_memory_target_ratio`, default 0.7) minus the other daemons. On hyperconverged hosts, lower it to 0.2.
- Do not configure swap for OSD hosts.

## Drives

The table is *rule of thumb* except the 256 GB and 960 GB boot figures, the 1+ DWPD endurance class and the PLP advice, which upstream gives.

| Topic | Advice |
|---|---|
| OSD drive | 1 TB or more; one OSD per drive. Splitting a drive into several OSDs only makes sense for very large, fast NVMe |
| HDD over 8 TB | Only for cold data and large objects: IOPS per TB is low and recovery takes long |
| SSD | Enterprise class with power-loss protection. Consumer SSDs collapse on synchronous writes |
| Endurance | About 1 DWPD is enough for most clusters |
| DB/WAL device | One SATA SSD for 4 to 5 HDDs, one NVMe for at most 15. If it fails, **all** its OSDs are lost |
| MON store | SSD, not shared with OSDs |
| Boot | Mirrored SSD, 960 GB recommended, 256 GB minimum if it also holds the MON store and logs |
| Controller | Plain HBA (IT mode). RAID modes add cost, latency and failure modes |

HDDs with a volatile write cache often perform better with it off. Measure before and after. Read the current state:

```bash
DEV=/dev/sda
sudo hdparm -W "$DEV"
sudo smartctl -g wcache "$DEV"
```

## Usable capacity

> usable ≈ raw × 1/size × 0.85, and be able to lose one host

`nearfull` warns at 85 %. You must also be able to rebuild a failed host on the others.

Example: 5 hosts × 12 × 8 TB = 480 TB raw. With `size=3`: 160 TB. Kept to 4/5 so that a host can fail: 128 TB. At 85 %: **about 109 TB**.

| Layout | Overhead | Hosts needed for self-healing (failure domain `host`) |
|---|---|---|
| Replica 3 | 3.0 | 4 |
| EC 2+2 | 2.0 | 5 |
| EC 4+2 | 1.5 | 7 |
| EC 8+3 | 1.375 | 12 |

The last column is `size` (or `k+m`) plus one. With exactly `size` hosts, the cluster survives a host failure but stays degraded until it returns.

## Network

10 Gb/s minimum, 25 Gb/s for substantial load, 100 Gb/s for dense nodes. See [network design](../../networking/network-design.md). BMC on its own network.

## Number of hosts

*Rule of thumb*: the monitor count and the advice on host sizes are not quoted from upstream.

- More, smaller hosts are better than a few large ones. In a 4-host cluster, one host is 25 % of the capacity.
- Keep the hosts' capacities similar. The largest host limits what you can use safely.
- 3 monitors; 5 from five hosts on. Always an odd number.

## Example configurations

*Rules of thumb*, for orientation:

| Use | Host |
|---|---|
| Laboratory | 1 VM: 4 vCPU, 16 GB RAM, 3 empty virtual disks of 20 GB or more |
| Small production (5 hosts) | 16 cores, 128 GB, 8 to 12 HDD, 2 NVMe for DB, 2 × 25 Gb/s |
| All-flash block storage | 32 to 64 cores, 256 GB, 8 to 10 NVMe, 2 × 100 Gb/s |
| Large object store | 32 cores, 256 GB, 24 HDD, 2 NVMe for DB, 2 × 25 Gb/s, separate RGW hosts |
| MON/MGR | 8 cores, 64 GB, 2 × 960 GB SSD, 2 × 10 Gb/s |

## Test the drives

This **overwrites the device**, so run it only on new, empty drives. It measures the 4 KiB synchronous writes that separate enterprise from consumer SSDs. Shown as text on purpose; set the device yourself:

```text
fio --name=/dev/sdX --ioengine=libaio --direct=1 --fsync=1 --readwrite=randwrite --blocksize=4k --runtime=300
```

After deployment use the non-destructive tests in [benchmarking](../../monitoring/benchmarking.md).

## Official references

- [Hardware recommendations](https://docs.ceph.com/en/umbrella/start/hardware-recommendations/)
- [OSD memory autotuning](https://docs.ceph.com/en/umbrella/cephadm/services/osd/)
