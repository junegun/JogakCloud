# Redis 8.0.4 · JogakCloud, PRoot, Docker and Compose

[한국어](#한국어) · [English](#english) · [Tool comparison](../COMPARISON.md) · 2026-12-16

## 한국어

Z 플립5 한 대에서 같은 Redis를 실행했습니다. **JogakCloud USB의 GET 중앙값은 첫 세트에서 초당 29,830건, VM 시험이 끝난 후 반복한 대조 세트에서 18,657건**이었습니다. 첫 세트 기준으로 서버와 부하 생성기를 모두 PRoot 안에 둔 경우 대비 10.8배, 이 폰에서 QEMU TCG로 실행한 Docker 대비 51.7배였습니다. [PRoot](https://github.com/termux/proot)나 가상 머신 안에서 부하 생성기까지 함께 돌린 결과입니다. 이 값으로 서버 자체의 성능 차이나 일반 Linux의 Docker 비용을 추정할 수 없습니다.

| Runtime | PING_MBULK/s | SET/s | GET/s | GET p95 (ms) | GET min–max (/s) |
|---|---:|---:|---:|---:|---:|
| Z Flip5 · JogakCloud USB | 31,177 | 29,448 | 29,830 | 0.147 | 27,174–32,051 |
| Z Flip5 · Termux PRoot | 2,800 | 2,802 | 2,754 | 1.023 | 2,592–2,859 |
| Z Flip5 · QEMU + Docker | 588 | 567 | 577 | 13.307 | 508–789 |
| Z Flip5 · QEMU + Compose | 603 | 588 | 585 | 12.827 | 522–641 |
| Z Flip5 · Direct client control | 19,013 | 18,383 | 18,657 | 0.231 | 17,182–19,608 |
| Z Flip5 · PRoot server only | 4,134 | 4,102 | 4,129 | 1.043 | 4,102–4,198 |
| Mac M4 · Docker Desktop | 113,695 | 113,636 | 113,636 | 0.039 | 104,167–121,951 |
| Mac M4 · Docker Compose | 120,499 | 113,636 | 113,695 | 0.039 | 104,167–125,000 |

- **비교 조건**은 명령당 5,000건, 클라이언트 4개, 데이터 16바이트, 파이프라인 1, 로컬 TCP입니다. 행마다 독립 기동 2회에 각각 3회씩, 총 6개 표본의 중앙값을 표시합니다. GET p95도 회차별 p95의 중앙값입니다. 마지막 열은 GET 6회 중 최솟값과 최댓값입니다. Redis의 데이터 상한은 16 MiB이며 RDB 자동 저장과 AOF를 껐습니다.
- **PRoot 추가 대조**는 부하 생성기를 양쪽 모두 Android에서 직접 실행한 별도 세트입니다. 같은 세트의 직접 실행은 18,657건/초, 서버만 PRoot에서 실행하면 4,129건/초로 4.5배 차이였습니다. 이 시험은 Termux의 PRoot 실행 파일을 사용합니다. Termux 앱 전체나 Homedroid의 성능 시험은 아닙니다.
- **Docker와 Compose**는 Z 플립5에서도 실제 Docker Engine과 Compose 플러그인을 사용했습니다. Docker와 Compose는 별도 시험용 파일 시스템에 같은 Redis 바이너리 9개를 가져왔습니다. 단일 코어 소프트웨어 에뮬레이션과 VFS를 거쳐 Mac의 Docker Desktop과 실행 조건이 다릅니다. Mac M4에서는 두 경로의 GET 중앙값 차이가 0.05%였습니다. [Compose](https://docs.docker.com/compose/)가 컨테이너를 시작한 뒤 요청을 처리하는 것은 동일한 Redis입니다.
- **제한**은 폰 한 대, 짧은 반복과 통제하지 않은 백그라운드 부하입니다. 앱의 영속 저장은 [USB 분리 시험](#usb-분리-실측)에서 따로 측정했습니다. Wi-Fi와 SQL 처리량, 장시간 안정성이나 발열, 별도 Linux 호스트의 Docker 성능은 검증 범위 밖입니다. [이전 자료](README.md)의 Alpine 패키지 빌드와 이번 고정 이미지 실험을 합산하지 않았습니다.
- **JogakCloud Compose**는 별도 기능입니다. 이전 alpha.2 앱에서 네 서비스가 이미 실행 중인 상태로 `jogak compose -f compose.yaml up -d`를 재적용해 포트와 실행 상태가 유지됨을 확인했습니다. 이 확인은 최초 기동 성능 측정에 포함되지 않습니다.

두 직접 실행 세트의 GET 중앙값 차이는 약 37%였습니다. 실행 순서는 첫 직접 실행·PRoot 세트, VM 두 번, 서버만 PRoot를 적용한 대조 세트였습니다. 원인을 분리할 CPU 클럭과 스케줄링 자료는 없습니다. 측정값은 특정 조건의 관찰이며 고정 성능이나 보장 수치로 사용하지 마세요.

### USB와 폰 단독 실행

첫 표의 **USB는 시험을 준비하고 결과를 회수한 경로**입니다. [실행 코드](phone_proot.py)는 폰에서 Redis와 [부하 생성기](../jogak/bench.py)를 모두 실행합니다. 두 프로세스는 폰의 `127.0.0.1`을 통해 요청을 주고받습니다. Mac에서 USB로 접속하는 클라이언트의 지연이나 Wi-Fi 처리량은 여기에 포함되지 않습니다.

- **임시 CLI**의 `jogak run redis`는 Mac에서 주기적으로 보내는 신호가 끊기면 종료하도록 설계됐습니다. USB를 뽑고 계속 운영할 때는 [Android 앱](../android/README.md#한국어)을 사용하세요.
- **폰 단독 검증**에서는 USB 전원과 데이터 연결이 모두 끊긴 상태를 기록하고, 앱 프로세스가 유지되는지와 nginx가 `/health` 요청에 응답하는지 확인합니다. Redis는 전용 임시 폴더에서 앱의 저장 설정을 적용해 측정합니다. 이 시험의 결과는 저장을 끈 위 표와 따로 해석해야 합니다.

### USB 분리 실측

Z 플립5의 JogakCloud **2.0.0-alpha.2** 앱 계정으로 앱에 포함된 Redis 8.0.4를 별도 실행했습니다. 전용 폴더와 임시 로컬 포트를 사용했고 앱의 저장 설정(`appendonly yes`, `appendfsync everysec`, `save 300 1`, 32 MiB 상한)을 적용했습니다. 기존 앱 DB에는 벤치마크 요청을 보내지 않았습니다. 부하 생성기는 ADB로 미리 복사해 폰에서 독립 실행했습니다. 두 프로세스 모두 CPU 번호 4와 nice 16을 사용했습니다.

| Z Flip5 · Redis 8.0.4 · AOF | PING_MBULK/s | SET/s | GET/s | GET p95 (ms) | GET min–max (/s) |
|---|---:|---:|---:|---:|---:|
| USB connected | 24,097 | 18,706 | 23,426 | 0.179 | 21,834–27,624 |
| Battery, USB disconnected | 26,111 | 19,771 | 24,755 | 0.175 | 23,474–25,641 |

[회차별 원자료](usb-power.csv) · 각 단계에서 클라이언트 4개, 데이터 16바이트, 파이프라인 깊이 1로 명령당 5,000건씩 6회 실행한 중앙값입니다. 배터리 구간 GET 중앙값은 USB 연결 구간보다 **5.7% 높았고**, 두 구간의 측정 범위는 겹쳤습니다. 두 표 모두 저장소 루트에서 `python3 benchmarks/compare.py`로 다시 계산할 수 있습니다. 같은 Redis 프로세스를 유지한 한 차례의 순차 시험이므로 전원 변경만의 효과나 장시간 성능을 추정할 수 없습니다.

- 분리 구간에서는 두 묶음(각 3회) 시작 전과 종료 후에 Android의 USB 전원 및 데이터 연결이 모두 꺼져 있고 다른 외부 전원이 없는지 확인했습니다. 앱 PID와 시험용 Redis 실행 ID가 그대로였고 테스트 키도 유지됐습니다.
- USB가 끊긴 동안 기존 소유자 키로 Wi-Fi SSH에 접속해 폰 내부의 nginx `/health` 응답을 확인했습니다. 표의 수치는 폰 내부 TCP 처리량입니다. Wi-Fi를 통한 Redis 처리량, 재부팅 후 복구, 장시간 대기 상태는 이 시험에 포함되지 않았습니다.

### AWS EC2 참고 측정

[AWS EC2 t4g.medium](https://aws.amazon.com/ec2/instance-types/t4/)은 Graviton2(Arm Neoverse-N1), 2 vCPU, 메모리 4 GiB 사양입니다. 별도 임시 Redis 6.0.16과 부하 생성기를 1 vCPU에 고정해 낮은 우선순위(nice 16)로 실행했습니다. 위와 같은 요청 수, 클라이언트 수, 데이터 크기, 파이프라인 깊이로 로컬 TCP에서 6회 측정했습니다.

| 환경 | PING_BULK/초 | SET/초 | GET/초 |
|---|---:|---:|---:|
| AWS EC2 t4g.medium · Redis 6.0.16 | 42,735 | 41,842 | 41,842 |

Z 플립5의 직접 실행 GET 중앙값은 EC2 측정값의 **첫 세트 71.3%, 추가 대조 44.6%**였습니다. Redis 버전이 다르고 EC2에서 다른 작업도 실행 중이었습니다. CPU 크레딧 상태는 기록하지 않았습니다. 이 비율은 단기 측정값에만 해당합니다. EC2의 구버전 도구는 PING_BULK로 표기하며 CSV에 p95를 제공하지 않습니다. EC2는 요약만 제공하며 아래 재계산 대상에서 제외했습니다.

### 최초 PONG 관측 시간 · ms

| 환경 | 1회 | 2회 |
|---|---:|---:|
| Z Flip5 · Docker | 7,460.0 | 13,370.0 |
| Z Flip5 · Compose | 13,690.0 | 15,110.0 |
| Mac M4 · Docker | 345.6 | 265.0 |
| Mac M4 · Compose | 292.8 | 279.6 |

폰은 게스트 안의 실행 명령부터 첫 PONG 응답까지 측정했습니다. 부팅, 데몬 초기화 및 이미지 가져오기는 제외합니다. Mac은 호스트의 실행 명령과 별도 `docker exec` 준비 확인을 포함합니다. 각 환경에서 첫 기동은 Docker, 다음은 Compose 순으로 실행하고 두 번째 세트에서 순서를 뒤집었습니다. 표본은 두 개뿐이며 폰과 Mac의 구간이 달라 직접 비교할 수 없습니다.

## English

The first, non-persistent Redis 8.0.4 table reports the median of six local [redis-benchmark](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/) runs per operation and the range of GET throughput. GET p95 is the median of the six per-run percentiles. Each row covers 90,000 requests. A set consists of two launches per mode, three rounds per launch, 5,000 requests per operation, four clients, 16-byte payloads and pipeline depth one. The runs in that table use authenticated TCP loopback, a 16 MiB Redis data limit, disabled AOF and disabled RDB autosaves.

On the Z Flip5 the temporary USB CLI delivered **29,830 GET/s**. Running both the server and load generator under PRoot measured 2,754 GET/s. The guest Docker measurement was 577 GET/s, including the cost of [QEMU software emulation](https://www.qemu.org/docs/master/system/introduction.html) for both client and server. This cannot estimate native Docker overhead. The additional control keeps both clients outside PRoot and compares 18,657 direct GET/s to 4,129 GET/s with the server under PRoot. Compare within each set. The first paired set ran before the two VM boots. The later control ran after them. The direct GET medians differed by roughly 37%. The measurements cannot attribute this difference to a single cause. Treat the ratios as observations from these runs.

The timing table shows milliseconds from launch to the first observed PONG. On the phone, these are guest-side measurements that exclude boot, daemon startup and image import. On the Mac, they include a host CLI invocation and a separate readiness probe via `docker exec`. Two observations per mode are too few to rank startup times. Compose and direct Docker launched the same Redis workload in each environment.

### USB and standalone operation

**USB identifies the control path** for staging and collecting results in the table. The [driver](phone_proot.py) runs Redis and the [load generator](../jogak/bench.py) on the phone. Requests travel over the phone’s own `127.0.0.1`. The rates exclude USB client latency and Wi-Fi throughput.

- **Disposable CLI** sessions started by `jogak run redis` stop when the computer stops sending heartbeats. Use the [Android app](../android/README.md#english) for operation away from a computer.
- **Standalone testing** requires evidence of both USB power and data disconnect, checks of the app process and nginx `/health`, and a separate Redis data directory with the app's persistence settings. Keep these measurements separate from the non-persistent table.

### Battery test with USB disconnected

The [per-run CSV](usb-power.csv) covers a separate, sequential trial on the Z Flip5 with JogakCloud 2.0.0-alpha.2. The app's SSH shell launched its packaged Redis 8.0.4 under the app UID in a fresh data directory on a private loopback port. It used the app's AOF policy (`everysec`), `save 300 1` and 32 MiB limit. An ADB-staged load generator ran independently on the phone. Both used CPU 4 and nice 16. The same Redis process served six rounds per phase with 5,000 requests per command, four clients, 16-byte payloads and pipeline depth one.

Median GET throughput went from **23,426/s with USB connected** to **24,755/s on battery** (+5.7%). The table in the Korean section lists all phases. At each three-round block boundary on battery, Android reported both USB power and data disconnected and no other external supply. The app PID, Redis run ID and test key remained stable. Wi-Fi SSH access and the app's local nginx health endpoint worked during disconnection. This single sequence cannot isolate the effect of power or establish Wi-Fi Redis throughput, recovery after reboot or sustained performance.

### AWS EC2 reference measurement

The [AWS EC2 t4g.medium](https://aws.amazon.com/ec2/instance-types/t4/) has a Graviton2 processor (Arm Neoverse-N1), two vCPUs and 4 GiB of memory. A temporary Redis 6.0.16 instance and its load generator shared one vCPU at nice 16. Six loopback runs used the same request count, clients, payload size and pipeline depth as the phone. Median throughput was **42,735 PING_BULK/s, 41,842 SET/s and 41,842 GET/s**. The older tool uses the PING_BULK label and omits p95 from its CSV.

The phone's direct GET medians reached **71.3%** of the observed EC2 result in the first set and **44.6%** in the later control. Redis versions differed, other workloads ran on the instance and CPU credit levels were unrecorded. The percentages describe these short runs only. The EC2 figures are available in summary form only and are outside the offline recalculation below.

### Source and reproduction

- [Phone data](phone-proot.json) · [Server-only control](phone-server.json) · [Phone driver](phone_proot.py). A Galaxy Z Flip5, Android 15, ARM64, CPU 4, nice 16. Direct → PRoot → PRoot → direct. The Termux build of PRoot 5.1.107.105 was staged with the same Redis payload. The Termux and Homedroid apps were outside the test.
- [VM data](phone-vm.json) · [Guest scripts and environment](guest/README.md). Docker Engine 28.3.3, Compose 2.36.2, QEMU 10.0.0 TCG, one vCPU, 768 MiB, VFS and no NIC. Two boots ran Docker → Compose and Compose → Docker. The same nine Redis runtime files were imported with a static shell. [File hashes](guest/redis.json) are checked against the direct payload.
- [Mac data](mac-docker.json) · [Mac driver with generated Compose file](mac_docker.py). Apple M4, Docker Desktop Engine 27.4.0, Compose 2.31.0-desktop.2, linux/arm64. Docker → Compose → Compose → Docker. One CPU pinned to CPU 0 in the Docker VM, 128 MiB container memory and no external network. The Mac provides a separate platform reference.
- The full Android APK, durable writes, Wi-Fi latency, SQL throughput, sustained workloads and native Linux Docker are outside this comparison. The app's limited Compose launcher was checked separately by reapplying a four-service configuration on alpha.2 without changing the active ports.

Recompute both Redis 8.0.4 throughput tables offline from the repository root with `python3 benchmarks/compare.py`. The commands below cover the non-persistent trials. For those phone tests, connect one authorized spare device and select a CPU available to ADB. The first run needs the pinned official ARM64 image and Termux packages. Each command creates and removes temporary instances. Use distinct output paths to preserve the historical results.

```sh
python3 benchmarks/phone_proot.py --model SM-F731N --cpu 4 > local-pair.json
python3 benchmarks/phone_proot.py --model SM-F731N --cpu 4 --proot-server-only > local-server.json
```

To repeat the Mac tests with Docker Desktop running and the `docker-compose` command available, pull the pinned image first.

```sh
docker --context desktop-linux pull --platform linux/arm64 redis@sha256:55159ba0c16f0a9368b69f0d905d279f7dbeb2878ce87d33bf781f0eed59e8da
python3 benchmarks/mac_docker.py > local-desktop.json
```
