# Docker and Compose inside an offline ARM64 guest

**Reference source only. Never run these files on a host.** The guest init scripts mount filesystems, replace the root filesystem and power off the VM. This directory omits the VM builder, Android staging tool, kernel, initramfs, runtime binaries and image layers. It cannot launch a VM by itself.

**측정 방법을 검토하기 위한 소스입니다. 호스트에서 실행하지 마세요.** 게스트 전용 초기화 코드는 파일 시스템을 전환하고 가상 머신을 종료합니다. 자동 빌더나 실행 이미지는 포함하지 않습니다.

## Environment and inputs

| Layer | Configuration |
|---|---|
| Android launcher | [launch.sh](launch.sh) records the device-side QEMU arguments. CPU 4, nice 16, QEMU 10.0.0, one emulated Cortex-A57 vCPU, single-threaded TCG, 768 MiB guest RAM, no network interface |
| Alpine guest | AArch64 v3.22, Linux 6.12.122-virt, BusyBox 1.37.0, cgroup v2, tmpfs root |
| Container runtime | Docker Engine and CLI 28.3.3, VFS storage, containerd 2.1.5, runc 1.3.7, Docker Compose plugin 2.36.2 |
| Workload | Redis 8.0.4 ARM64. [redis.json](redis.json) lists the pinned OCI manifest and SHA-256 of the nine executable and library files shared with the USB benchmark. |

The private build verified signed Alpine package indexes and the package payload hashes. Its minimal container root included the selected Redis files, a static BusyBox shell, minimal system files and [redis-test.sh](redis-test.sh). Docker imported this filesystem as `bench:local` once. The original image entrypoint was omitted.

## What the scripts measure

1. [init](init) starts as PID 1 in the guest. [bench-init](bench-init) switches to a tmpfs root, starts a private Docker daemon, imports the image, then runs `docker run -d` followed by `docker compose up -d`. The Compose YAML is embedded in that script. Both containers use the same local image and loopback TCP with networking disabled.
2. Inside each container, Redis binds to 127.0.0.1 with a fresh password, a 16 MiB data limit and persistence disabled. The script checks PING, SET and GET, waits one second, then runs three rounds of PING_MBULK, SET and GET. Each operation uses 5,000 requests per round, four clients, 16-byte data and pipeline depth one.
3. Each mode must emit nine CSV rows, exit successfully and remove its container. The guest checks that no containers remain, prints `JCVM END status=OK containers=2` and powers off.

## Reading the log

- `pong_ms` measures from the guest CLI invocation to the first observed PONG. The guest uses a shared uptime clock with 10 ms resolution and retries readiness every 100 ms. VM boot, daemon startup and image import are separate.
- `detached_ms` ends when the CLI returns. `run_ms` includes the workload and the wait for container exit. Use Redis CSV rows for throughput and latency.
- The second VM boot reversed the order. Move the final `trial docker` line immediately after `trial compose` to match it. Both orders share a daemon and an imported image within one boot. Two launches per mode cannot isolate Compose overhead or estimate Docker performance on native Linux.

The four shell files have execution bits cleared. For accidental host invocation, the reference copies of `init` and `redis-test.sh` add a PID 1 check to the measured code.
