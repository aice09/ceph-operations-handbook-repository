---
title: "Benchmarking"
doc_type: guide
classification: CRITICAL
applies_to: "Squid 19.2.x, Tentacle 20.2.x, Umbrella 21.2.x"
deployment: "any"
verified: "2026-12-22"
---

# Benchmarking

A benchmark answers one question. Write the question down first, for example: "Can this cluster serve 20 000 random 4 KiB writes per second below 10 ms for 50 virtual machines?" Without it you get a number that nobody can use.

**On a production cluster every benchmark is CAUTION at least.** It competes with clients, fills the pool, and can start `nearfull`. Use a separate pool, a time limit, a maintenance window, and somebody who watches client latency. Tests that write to a raw device are CRITICAL: they destroy its data.

The outputs on this page come from a lab with three OSDs in files on one virtual machine. **They show the format and the effects, not the performance of Ceph.**

## Method

1. Test from the bottom to the top: disk, network, RADOS, RBD or CephFS or RGW, application. If the disk gives 300 synchronous writes per second, nothing above it can be faster for that pattern.
2. Record the conditions: Ceph version, `ceph osd df`, pool size and rule, PG count, `osd_mclock_profile`, network speed, client kernel, `HEALTH_OK` or not.
3. Fill the working set first, and make it larger than all caches together.
4. Warm up, then measure for at least 5 minutes. SSDs need longer to reach a steady state.
5. Run it three times. If the results differ by more than 10 %, find out why before you change anything.
6. Change **one** thing between two runs.
7. Report the 99th percentile latency together with IOPS. IOPS alone says nothing about users.
8. Use several client hosts. One client often measures itself.

## How benchmarks mislead

| Trap | Effect | Avoid it |
|---|---|---|
| Cache | Reads come from OSD memory, writes from the librbd write-back cache | Working set larger than memory, `--direct=1`. For librbd set `rbd_cache=false` in a test configuration, or measure with `--fsync=1` |
| Queue depth | High depth gives high IOPS and bad latency. A database often uses depth 1 | Measure depth 1, then 4, 16, 32, 64. Report both numbers |
| Block size | 4 MiB gives MB/s, 4 KiB gives IOPS. They cannot be converted | Use the size of your application |
| Thin images | Reading blocks that were never written needs no disk. First writes also create objects | Write the whole image once before the test |
| Replication | One client write becomes three device writes, plus the metadata | Compare device writes in `iostat` with client writes |
| Compressible or zero data | Compression and some SSDs make it look fast | `--refill_buffers`, `--randrepeat=0` |
| Empty cluster | No fragmentation, small metadata, no recovery | Test at a realistic fill level |
| Short run | Measures cache and burst credit | At least 5 minutes after the warm-up |
| Average only | Hides pauses | Percentiles, and the IOPS over time |
| Few objects | All I/O hits a few PGs | Many objects or a large image |

Two lab runs with the same image show the first two traps. Random 4 KiB writes with `fio` and the `rbd` engine:

| Queue depth | IOPS | Mean completion latency | Median | 99.9 % |
|---|---|---|---|---|
| 1 | 1953 | 462 µs | 12 µs | 56 ms |
| 32 | 3700 | 8.6 ms | 2.1 ms | 442 ms |

A median of 12 µs is impossible for a write that is replicated to three OSDs. The librbd cache answered. The mean and the 99.9th percentile show when the cache had to be flushed. And 32 times the depth gave less than twice the IOPS, for 19 times the mean latency.

## 1. Disk

> **STOP — CONFIRM**
> The next command overwrites the device. Use only a new disk that is not part of any OSD, volume group or file system. Check `lsblk` and the serial number, and have a second person read the device name.

```bash
DEV=/dev/disk/by-id/REPLACE_WITH_NEW_EMPTY_DISK
lsblk -o NAME,SIZE,SERIAL,FSTYPE,MOUNTPOINT "$DEV"
fio --name=sync4k --filename="$DEV" --ioengine=libaio --direct=1 --sync=1 \
  --rw=write --bs=4k --iodepth=1 --numjobs=1 --runtime=60 --time_based
```

This is the pattern of the BlueStore write-ahead log. Drives with power-loss protection reach tens of thousands of IOPS here. Consumer SSDs often fall to a few hundred and are not usable for Ceph.

To check a disk that has data, only read from it: `--rw=randread --readonly`.

For an OSD that already runs, use the built-in test. It writes to the object store and cleans up. It loads this one OSD:

```bash
OSD_ID=0
ceph tell "osd.$OSD_ID" bench 104857600 4194304
```

Lab output (19.2.3)

```json
{
    "bytes_written": 104857600,
    "blocksize": 4194304,
    "elapsed_sec": 0.166205029,
    "bytes_per_sec": 630893064.01191986,
    "iops": 150.41662788675305
}
```

Compare all OSDs of the same model. The absolute value matters less than the one that differs.

The scheduler uses a capacity value that each OSD measures at its first start. A wrong value limits the OSD for good:

```bash
ceph config dump | grep osd_mclock_max_capacity_iops
ceph config show osd.0 osd_mclock_max_capacity_iops_hdd
```

## 2. Network

```bash
iperf3 -s -1 -p 5201
```

On a second host:

```bash
SERVER=10.10.20.11
iperf3 -c "$SERVER" -p 5201 -P 4 -t 30
iperf3 -c "$SERVER" -p 5201 -P 4 -t 30 -R
ping -M do -s 8972 -c 5 "$SERVER"
```

The `ping` proves an MTU of 9000 (8972 bytes plus 28 bytes of headers). Leave it out with an MTU of 1500.

Lab output (19.2.3), over loopback, trimmed

```text
[SUM]   0.00-2.01   sec  3.49 GBytes  15.0 Gbits/sec   44             sender
[SUM]   0.00-2.01   sec  3.49 GBytes  14.9 Gbits/sec                  receiver
```

The column before `sender` is the number of retransmits. On a clean storage network it is close to zero. One TCP stream uses only one link of a bond, so test with several streams. Test the public and the cluster network. `iperf3` fills the link, so it is CAUTION on a cluster in use.

## 3. RADOS

Create a pool with the same rule and size as the real one:

```bash
ceph osd pool create bench 128 128 replicated
ceph osd pool application enable bench rados
ceph osd pool set-quota bench max_bytes 107374182400
rados bench -p bench 300 write -b 4096 -t 16 --no-cleanup
rados bench -p bench 300 rand -t 16
rados bench -p bench 300 seq -t 16
rados -p bench cleanup
```

The quota protects the cluster if you make a mistake with the size.

Lab output (19.2.3), 5 seconds, trimmed

```text
Total time run:         5.00406
Total writes made:      4940
Write size:             4096
Object size:            4096
Average IOPS:           987
Stddev IOPS:            137.32
Average Latency(s):     0.0161961
Max latency(s):         0.178448
```

- `rand` and `seq` read what `write --no-cleanup` left. Drop the page cache on the OSD hosts or write more data than they have memory. The lab gave 9207 read IOPS against 987 for writes, because all reads came from memory.
- A run that is interrupted leaves objects. `rados -p bench cleanup` removes them. Check with `rados df`.
- One `rados bench` process can be limited by one CPU core. Start it on several hosts with different `--run-name` values.

Remove the pool:

> **STOP — CONFIRM**
> This deletes the pool and its data. Check the name. Set `mon_allow_pool_delete` back afterwards.

```bash
ceph config set mon mon_allow_pool_delete true
ceph osd pool delete bench bench --yes-i-really-really-mean-it
ceph config rm mon mon_allow_pool_delete
```

## 4. RBD

```bash
rbd create --size 100G vms/bench-img
fio --name=fill --ioengine=rbd --clientname=admin --pool=vms --rbdname=bench-img \
  --rw=write --bs=4M --iodepth=16
fio --name=rw4k --ioengine=rbd --clientname=admin --pool=vms --rbdname=bench-img \
  --rw=randrw --rwmixread=70 --bs=4k --iodepth=16 --ramp_time=60 --runtime=300 --time_based
```

The first job writes the whole image, so that the second one does not measure thin provisioning.

`rbd bench` is a quick check without `fio`:

```bash
rbd bench --io-type write --io-size 4K --io-threads 16 --io-total 1G --io-pattern rand vms/bench-img
```

Lab output (19.2.3), sequential pattern

```text
bench  type write io_size 4096 io_threads 16 bytes 16777216 pattern sequential
  SEC       OPS   OPS/SEC   BYTES/SEC
elapsed: 0   ops: 4096   ops/sec: 15058.8   bytes/sec: 59 MiB/s
```

15 000 operations per second here against 987 with `rados bench` on the same OSDs: the cache merged the sequential 4 KiB writes. Use `--io-pattern rand` and a large total.

For virtual machines, test inside a guest too. The virtual disk driver and its queue count change the result.

> **STOP — CONFIRM**
> Check the image name before you delete it.

```bash
rbd rm vms/bench-img
```

## 5. CephFS and RGW

For CephFS, run `fio --directory=/mnt/cephfs/bench --size=10G --ioengine=libaio --direct=1` from several clients, and test metadata separately by creating many small files. Data and metadata have different limits.

For RGW, use a tool that speaks S3, such as `warp` or `elbencho`, against the load balancer address. Test the object sizes of the application. See [S3 testing](../storage/rgw/s3-testing.md).

> **UNVERIFIED** — These two tests were not run in the lab.

## Watch the devices during the test

| Command | Look at | Meaning |
|---|---|---|
| `iostat -xmt 5` | `w_await`, `aqu-sz`, `%util` | `w_await` is the write latency in ms. For NVMe, 100 % `%util` does not mean that it is full |
| `iotop -oPa` (package `iotop-c`) | Processes and total I/O | Finds I/O that does not come from the OSD |
| `ceph osd perf` | Commit latency in ms | One OSD that differs |
| `ceph iostat -p 2` | Client traffic of the cluster | Runs until you stop it. Needs the `iostat` module |
| `smartctl -x /dev/sda` | Reallocated and pending sectors, CRC errors, temperature | CRC errors point to the cable, not the disk |
| `nvme smart-log /dev/nvme0` | `percentage_used`, `media_errors`, `critical_warning`, temperature | A hot NVMe drive slows itself down |

These commands only read. Run them on the OSD hosts as root. For disks that look bad, see [SMART diagnostics](../sop/osd/smart-diagnostics.md).

## Report template

| Field | Example |
|---|---|
| Question | 4 KiB random write, p99 below 10 ms |
| Cluster | Version, hosts, OSDs, device model, network, fill level |
| Pool | Size, rule, PGs, compression |
| Client | Number of hosts, tool version, full command line |
| Result | IOPS, MB/s, mean, p99, p99.9, for each queue depth, three runs |
| Limit found | Which component was at its limit, and how you know |

## Sources

- <https://docs.ceph.com/en/umbrella/man/8/rados/>
- <https://docs.ceph.com/en/umbrella/man/8/rbd/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/mclock-config-ref/>
- <https://docs.ceph.com/en/umbrella/rados/configuration/bluestore-config-ref/>
