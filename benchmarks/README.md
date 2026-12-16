# JogakCloud 실측 결과 · Galaxy Z Flip5

[English](#english) · [프로젝트 비교](../COMPARISON.md#한국어)

**[새 실측 표 · 동일한 Redis 8.0.4로 PRoot, Docker, Compose 비교](RESULTS.md)** · [Matched build comparison](RESULTS.md#english)

2026년 12월 16일 Galaxy Z Flip5 한 대(SM-F731N, Android 15, One UI 7)에서 측정했습니다. 아래는 프로젝트 이름 변경 전의 기록입니다. Redis 처리량과 네 서비스의 기동 시간은 서로 다른 실험입니다.

**Redis 처리량은 Android 셸 직접 실행의 95.2~99.0%였습니다.** 같은 폰의 QEMU TCG 가상머신에서 Docker로 실행한 경우와 비교하면 26.1~26.3배였습니다. **일반 Linux 호스트에서 가상머신 없이 실행한 Docker는 측정하지 않았습니다.** 따라서 서버용 Linux의 Docker와 성능 순위를 매기거나 Docker 자체의 비용을 추정할 수 없습니다.

## Redis 8.0.4 처리량과 지연 시간

첫 표는 초당 요청 수의 중앙값입니다. 비교 비율은 JogakCloud 처리량을 각 기준의 처리량으로 나눈 값입니다. 계산에 원본 수치를 사용하고 표시할 때 반올림했습니다.

| 명령 | Android 직접 실행 | QEMU TCG + Docker | JogakCloud | 직접 실행 대비 | QEMU TCG + Docker 대비 |
|---|---:|---:|---:|---:|---:|
| PING_MBULK | 35,714 | 1,333 | 35,092 | 98.3% | 26.3배 |
| SET | 33,784 | 1,282 | 33,445 | 99.0% | 26.1배 |
| GET | 35,971 | 1,309 | 34,248 | 95.2% | 26.2배 |

| 명령 | Android 직접 실행 p95 (ms) | QEMU TCG + Docker p95 (ms) | JogakCloud p95 (ms) |
|---|---:|---:|---:|
| PING_MBULK | 0.111 | 3.167 | 0.119 |
| SET | 0.119 | 3.487 | 0.127 |
| GET | 0.111 | 3.311 | 0.123 |

둘째 표는 회차마다 기록한 지연 시간의 95백분위수(p95)를 모아 중앙값을 낸 결과입니다. 원자료에는 개별 요청의 지연 시간이 없어 전체 요청을 합친 p95는 계산할 수 없습니다.

### 조건과 한계

- **공통 조건**은 명령별 5,000건, 클라이언트 4개, 데이터 크기 옵션 16바이트, 파이프라인 1입니다. 서버와 `redis-benchmark`를 각 환경 안에서 함께 실행해 로컬 TCP로 통신했습니다. Android에서는 CPU 번호 4에 고정하고 nice 16을 적용했습니다. 처리량에는 USB 왕복, 이미지 다운로드, 서버 기동 시간이 포함되지 않습니다.
- **JogakCloud**는 [첫 번째 실행](flip5-1.json)과 [두 번째 실행](flip5-2.json)의 원시 결과를 합쳤습니다. 명령당 6회, 세 명령에 총 90,000건입니다. 공식 Alpine 이미지의 ARM64 Redis와 jemalloc 5.3.0을 사용했습니다. 로더와 의존성을 포함해 9개 파일(약 40.3 MiB)을 전송했습니다. [벤치마크 코드](../jogak/bench.py)는 RDB 자동 저장과 AOF를 끄고 `maxmemory`를 16 MiB로 설정합니다. 일반 `jogak run redis`의 설정은 32 MiB입니다.
- **[비교 기준](baselines.csv)** 두 환경은 각각 명령당 3회, 환경당 총 45,000건입니다. 두 환경 모두 libc 메모리 할당기를 쓰는 Alpine 패키지 빌드를 사용했습니다. CSV의 `Android`는 ADB 셸에서 직접 실행한 결과입니다. `Docker`는 QEMU 10.0.0 TCG로 ARM64 Linux를 에뮬레이션한 결과입니다. 이 가상머신에는 1 vCPU, RAM 768 MiB와 Docker Engine 28.3.3, VFS 스토리지 드라이버를 사용했습니다.
- **해석 범위**는 짧게 반복한 로컬 Redis 작업입니다. 측정 시각과 빌드가 달라 직접 실행 대비 차이를 도구 자체의 오버헤드로 분리할 수 없습니다. 다른 기기, 장시간 부하와 발열, 디스크 영속성, 원격 클라이언트, 실제 애플리케이션의 성능은 별도 검증이 필요합니다.

### 재계산과 재실행

프로젝트 루트에서 아래 명령을 실행하면 폰에 접속하지 않고 저장한 JSON 두 개와 CSV에서 두 표를 다시 만듭니다.

```sh
python3 benchmarks/summarize.py
```

동일 모델에서 JogakCloud의 Redis 측정만 새로 실행하려면 다음 명령을 사용합니다. 한 번 실행하면 각 명령을 3회 측정합니다. 기존 기준 자료는 변경되지 않습니다.

```sh
redis='redis@sha256:55159ba0c16f0a9368b69f0d905d279f7dbeb2878ce87d33bf781f0eed59e8da'
jogak --model SM-F731N --cpu 4 bench-redis "$redis"
```

## 대시보드에서 확인한 서비스별 기동 시간

v0.3.0에서 Mac의 대시보드 API로 USB에 연결된 폰의 서비스를 하나씩 시작하고 종료했습니다. 이미지가 캐시에 있는 상태에서 실행 요청 직전부터 첫 성공을 관측할 때까지 측정했습니다. 상태 확인 간격은 0.4초였습니다. 아래 수치는 서비스당 한 번의 관측값입니다. 첫 다운로드 시간, 동시 기동, HTTP 처리량과 SQL 트랜잭션 성능은 측정하지 않았습니다.

| 실행 | 응답 | 소요 시간 |
|---|---|---:|
| nginx 1.28.3 | HTTP 200 및 세션별 응답 본문 | 1.62초 |
| Redis 8.0.4 | 인증 후 PONG | 2.04초 |
| PostgreSQL 16.16 | 새 클러스터 초기화 후 SELECT 1 | 5.08초 |
| Oracle MySQL 8.4.13 | 새 DB 초기화 후 TLS 연결에서 SELECT 1 | 8.89초 |

별도 CLI 시험에서 nginx의 서버 버전과 HTML, Redis의 SET·GET·DEL, 두 SQL 서버의 임시 테이블 생성·값 42 입력·조회·테이블 삭제를 확인했습니다. 종료 후에는 해당 서비스의 임시 경로와 포워딩을 확인했습니다.

## JogakCloud 0.4.0 명령 변경 후 재검증

위 성능 측정과 별도로, 같은 기기에서 0.4.0 대시보드의 시작 및 종료를 서비스별 한 번씩 확인했습니다. 이미지 캐시를 사용했습니다. 0.4초 간격으로 관측한 시작 시점부터 응답 확인까지의 시간은 nginx 1.62초, Redis 1.63초, PostgreSQL 5.49초, MySQL 8.92초였습니다. 이전 버전과의 속도 차이를 판단하기 위한 측정은 아닙니다.

- nginx가 반환한 HTML의 JogakCloud 표시와 HTTP 200을 확인했습니다.
- `jogak redis-cli PING`은 PONG을, `jogak psql 'SELECT 42'`와 `jogak mysql 'SELECT 42'`는 각각 42를 반환했습니다.
- 종료 후 폰의 임시 경로, 서비스 프로세스, Mac의 세션 파일과 해당 USB 포워딩이 모두 정리됐습니다.

## English

These are historical measurements from the early USB CLI on one Galaxy Z Flip5 (SM-F731N, Android 15) on 2026-12-16. See the [English comparison table](../COMPARISON.md#interpreting-the-redis-measurements) and the raw runs [one](flip5-1.json), [two](flip5-2.json) and [baselines](baselines.csv). To recompute both tables offline, run `python3 benchmarks/summarize.py` in the repository root.

- **Method.** Redis 8.0.4 and the benchmark client ran together over local TCP in each environment. Each command used 5,000 requests, four clients, 16-byte data and pipeline depth one. Android runs used CPU 4 and nice 16. Transfers, image extraction, startup and USB latency fall outside the measured interval.
- **Sampling.** The two JogakCloud batches contain six runs per command in total. Each baseline has three. Throughput is the median across the raw runs. Latency is the median of the per-run p95 values. Without per-request timings the pooled p95 is unknown.
- **Differences.** The CLI used jemalloc and disabled RDB autosaves and AOF. It capped Redis data at 16 MiB. The two baselines used an Alpine package with libc allocation. The Docker baseline used Docker Engine 28.3.3 inside a single-vCPU, 768 MiB QEMU 10.0.0 TCG guest with VFS storage.
- **Limits.** These short runs do not isolate overhead or establish sustained performance. No native Linux Docker baseline or persistent APK throughput was measured. The historical startup observations above are single samples from versions 0.3 and 0.4 with a warm image cache and 400 ms polling.
