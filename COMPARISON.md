# JogakCloud 비교 가이드 · Choosing an Android server

[한국어](#한국어) · [English](#english) · [README](README.md)

## 한국어

**개발 중 Redis를 잠깐 쓰거나, 남는 폰에서 테스트 DB를 계속 보관하고 싶을 때** JogakCloud를 선택할 수 있습니다. 두 방식 모두 루팅 없이 ARM64 Android 폰에서 nginx, Redis, PostgreSQL, MySQL을 직접 실행합니다. 서비스 실행에 Docker 데몬이나 Linux 가상 머신이 필요하지 않습니다.

### 데이터 수명에 따라 고르기

| 원하는 작업 | 실행 방법 | 종료 후 |
|---|---|---|
| 앱 설치 없이 한 번만 테스트 | 컴퓨터에서 USB 디버깅을 승인한 폰에 연결해 `jogak run redis` 또는 `jogak dashboard` 실행 | 정상 종료 시 해당 세션의 임시 데이터와 포트 연결을 정리합니다. 실행 중에는 컴퓨터와 USB 연결이 필요합니다. |
| DB를 다음 날 다시 사용 | [Android 앱](android/README.md#한국어)에서 서비스 시작 | 데이터가 앱에 남습니다. 앱을 삭제하거나 저장공간을 초기화하면 사라집니다. |
| 폰의 기존 서비스를 컴퓨터에서 관리 | USB로 `jogak phone` 실행. [소유자 키 등록](android/STUDIO.md#한국어) 후에는 같은 사설 Wi-Fi에서 `jogak files` 또는 `jogak ssh --key` 사용 | 관리 화면을 닫아도 폰의 서버는 계속 실행됩니다. Android가 메모리나 전력 문제로 앱을 종료할 수 있습니다. |

예를 들어 `jogak run redis`로 저장한 키는 앱의 Redis에서 보이지 않습니다. 두 인스턴스는 포트와 저장소가 다릅니다. 앱의 암호화 백업은 네 서비스의 데이터와 접속 정보만 담습니다. 작업 폴더, Linux 환경, SSH 키는 별도로 보관하세요.

### 다른 도구가 더 잘 맞는 경우

2026년 12월 16일에 확인한 각 프로젝트의 공개 문서를 기준으로 정리했습니다. 아래 프로젝트를 동일 기기에서 비교 측정하지 않았습니다.

| 목적 | 살펴볼 도구 | 선택 기준 |
|---|---|---|
| 미디어, 사진 백업, 홈 자동화 | [Homedroid](https://github.com/xmas-fernandes/homedroid) · [실행 구조](https://github.com/sudiptacmd/homedroid#how-it-works) | 웹 대시보드로 Jellyfin, Immich, Home Assistant 등을 관리합니다. 네이티브 서버를 APK에 포함하며 Linux 앱과 이미지에서 꺼낸 프로그램에는 PRoot를 사용합니다. |
| 패키지와 Linux 환경을 직접 구성 | [Termux](https://termux.dev/en/) · [PRoot-Distro](https://github.com/termux/proot-distro) | Termux는 APT로 패키지를 설치합니다. PRoot-Distro는 OCI 이미지나 로컬 아카이브로 환경을 만듭니다. JogakCloud는 Ubuntu, Debian, Alpine 셸을 PRoot로 제공하며 네 서버는 별도로 실행합니다. |
| Android 앱에서 다양한 이미지를 내려받아 실행 | [Droid Containers](https://github.com/nesror/Droid-Containers) | 앱 자체에서 레지스트리의 이미지를 내려받고 PRoot로 실행합니다. JogakCloud 앱은 네 서비스의 버전과 시작 설정을 미리 정해 둡니다. |
| 터미널에서 더 다양한 OCI 이미지 실험 | [vroot](https://github.com/fatakarim/vroot) · [PocketDock](https://github.com/afroni-sas/PocketDock) | vroot는 ARM64 ELF 로더와 사용자 공간 가상 커널을 사용합니다. PocketDock은 `ptrace`와 seccomp로 시스템 호출을 중개합니다. 호환성은 기기와 이미지마다 확인해야 합니다. |
| 폰에서 Docker 엔진이 필요한 개발 | [Podroid](https://github.com/ExTV/Podroid) · [Linxr](https://github.com/AI2TH/Linxr) | 별도 커널을 쓰는 Alpine Linux 가상 머신 안에서 Docker를 실행합니다. Podroid는 일부 지원 기기에서 Android Virtualization Framework도 사용합니다. |
| 컨테이너별 격리, 네트워크와 볼륨이 필요한 앱 | [Docker Engine](https://docs.docker.com/engine/) · [격리 방식](https://docs.docker.com/engine/security/) · [Compose](https://docs.docker.com/reference/compose-file/) | 지원되는 Linux 호스트에서 Docker가 컨테이너를 관리합니다. Compose로 서비스, 네트워크, 볼륨을 함께 정의할 수 있습니다. |

**기존 Docker 프로젝트를 옮길 때** 아래 세 가지를 확인하세요.

- [USB CLI](README.md)는 공식 이미지에서 필요한 ARM64 실행 파일과 라이브러리를 추출합니다. 별도 실행 파일을 지정할 수도 있지만 이미지의 `ENTRYPOINT`, `CMD`, 전체 파일시스템은 재현하지 않습니다.
- 앱의 [Compose 처리 코드](android/src/dev/jogak/cloud/Compose.java)는 `services`, `image`, 짧은 형식의 `depends_on`만 지원합니다. 네 서비스별로 인스턴스를 하나씩 시작합니다. `build`, `ports`, `volumes`, `environment`가 있는 파일은 거부합니다.
- 앱 셸과 서비스는 같은 Android 앱 권한을 공유합니다. USB 임시 실행은 ADB 셸 권한을 사용합니다. 서비스끼리 격리되지 않으므로 신뢰하는 코드와 테스트 데이터만 사용하세요.

### Redis 성능 수치를 읽는 법

[같은 Redis 실행 파일로 비교한 최신 결과](benchmarks/RESULTS.md#한국어)에서 Z 플립5의 JogakCloud USB, Termux PRoot, QEMU 안의 Docker와 Compose, Mac M4의 Docker Desktop을 확인하세요. 아래 표는 다른 빌드를 사용한 이전 측정입니다.

Galaxy Z Flip5 한 대에서 측정한 초기 **USB CLI**의 Redis 8.0.4 결과입니다. 서버와 부하 생성기는 각 환경 안에서 로컬 TCP로 통신했습니다. 표의 값은 초당 요청 수의 중앙값입니다.

| 명령 | Android 셸 직접 실행 | JogakCloud 임시 실행 | QEMU TCG 안의 Docker |
|---|---:|---:|---:|
| PING_MBULK | 35,714 | 35,092 | 1,333 |
| SET | 33,784 | 33,445 | 1,282 |
| GET | 35,971 | 34,248 | 1,309 |

세 명령에서 임시 실행 처리량은 직접 실행의 **95.2~99.0%**였습니다. QEMU TCG는 CPU를 소프트웨어로 에뮬레이션합니다. 가상 머신과 Docker의 비용은 따로 측정하지 않았고, Redis 빌드와 메모리 할당기도 달랐습니다. 앱의 영속 저장, 외부 접속, 장시간 부하, 일반 Linux 호스트의 Docker 성능은 이 실험 범위 밖입니다.

[조건과 원자료](benchmarks/README.md) · [측정 코드](jogak/bench.py) · 저장된 결과 재계산 명령 `python3 benchmarks/summarize.py`

## English

**Use JogakCloud when you need a disposable Redis instance during development or want to keep a test database on a spare phone.** Both modes run nginx, Redis, PostgreSQL and MySQL directly on an unrooted ARM64 Android device. The four services run without a Docker daemon or a Linux VM.

### Choose how long to keep the data

| Goal | Start here | What happens when you stop |
|---|---|---|
| Run a test without installing an app | Connect an authorized USB debugging device and run `jogak run redis` or `jogak dashboard` on your computer. | A clean shutdown removes the session’s temporary data and port forwards. Keep USB connected during the test. |
| Keep the database for tomorrow | Start a service in the [Android app](android/README.md#english). | The app retains data across normal restarts. Uninstalling the app or clearing its storage deletes the data. |
| Manage existing app services from a computer | Run `jogak phone` over USB. After [pairing an owner key](android/STUDIO.md#english), use `jogak files` or `jogak ssh --key` on the same private Wi-Fi subnet. | The services keep running when the viewer closes. Android can still stop the app under memory or power constraints. |

A key written to the Redis instance started by `jogak run redis` will be absent from the app’s Redis instance. They use separate ports and storage. Encrypted app backups cover only the four services’ data and credentials. Back up workspace files, Linux environments and SSH keys separately.

### When another tool fits better

These descriptions reflect project documentation checked on December 16, 2026. We have no head-to-head measurements of the projects below on the same phone.

| Goal | Project | How it works |
|---|---|---|
| Media, photo backups and home automation | [Homedroid](https://github.com/xmas-fernandes/homedroid) · [Architecture](https://github.com/sudiptacmd/homedroid#how-it-works) | Its dashboard manages Jellyfin, Immich, Home Assistant and other modules. It bundles native servers and uses PRoot for Linux apps and programs extracted from images. |
| Customize a Linux environment | [Termux](https://termux.dev/en/) · [PRoot-Distro](https://github.com/termux/proot-distro) | Termux offers APT packages. PRoot-Distro creates environments from OCI images or local archives. JogakCloud uses PRoot for its optional Ubuntu, Debian and Alpine shells. Its four servers run independently. |
| Pull a wider range of images in an Android app | [Droid Containers](https://github.com/nesror/Droid-Containers) | The app pulls registry images and runs them through PRoot. JogakCloud’s app uses predetermined versions and startup settings for its four services. |
| Experiment with OCI images from a terminal | [vroot](https://github.com/fatakarim/vroot) · [PocketDock](https://github.com/afroni-sas/PocketDock) | vroot uses an ARM64 ELF loader and a user-space virtual kernel. PocketDock intercepts system calls using `ptrace` and seccomp. Test each image on the intended device. |
| Run Docker Engine on a phone | [Podroid](https://github.com/ExTV/Podroid) · [Linxr](https://github.com/AI2TH/Linxr) | Both offer Docker inside an Alpine Linux VM with its own kernel. Podroid also supports Android Virtualization Framework on select devices. |
| Use container isolation, custom networks and volumes | [Docker Engine](https://docs.docker.com/engine/) · [Isolation](https://docs.docker.com/engine/security/) · [Compose](https://docs.docker.com/reference/compose-file/) | Docker manages containers on a supported Linux host. Compose defines services, networks and volumes together. |

**Before moving a Docker project**, check these three constraints.

- The [USB CLI](README.md) extracts selected ARM64 executables and libraries from official images. You can specify an executable, but the launcher omits the image’s `ENTRYPOINT`, `CMD` and full filesystem.
- The app’s [Compose parser](android/src/dev/jogak/cloud/Compose.java) accepts `services`, `image` and short-form `depends_on` for up to one instance of each bundled service. It rejects `build`, `ports`, `volumes` and `environment`.
- App shells and services share one Android app identity. Temporary USB processes run as the ADB shell. Services lack per-container isolation. Use trusted code and test data only.

### Interpreting the Redis measurements

See the [matched Redis 8.0.4 comparison](benchmarks/RESULTS.md#english) for JogakCloud USB, Termux PRoot, Docker and Compose on the phone and a Mac M4. The earlier measurements below used different builds.

The following medians in requests per second come from an early **USB CLI** build running Redis 8.0.4 on one Galaxy Z Flip5. The server and load generator used TCP loopback within each environment.

| Command | Direct Android shell | JogakCloud temporary session | Docker inside QEMU TCG |
|---|---:|---:|---:|
| PING_MBULK | 35,714 | 35,092 | 1,333 |
| SET | 33,784 | 33,445 | 1,282 |
| GET | 35,971 | 34,248 | 1,309 |

Across these commands, throughput reached **95.2–99.0%** of direct execution. QEMU TCG emulates the CPU in software. The test combined VM and Docker costs, and the Redis builds and memory allocators differed. Persistent app storage, remote clients, sustained load and Docker on a conventional Linux host remain unmeasured.

[Method and raw data](benchmarks/README.md) · [Benchmark code](jogak/bench.py) · Recompute the tables offline with `python3 benchmarks/summarize.py`.
