# Disposable USB services · USB 임시 서비스

[English](#english) · [한국어](#한국어) · [Home](../README.md)

## English

With one authorized ARM64 device attached, use the [CLI setup](../README.md#try-redis-over-usb) and keep the first terminal open. Run the client in a second terminal with the same virtual environment active. USB mode does not need the APK. **Stopping the service deletes its data.** Use the [Android app](../android/README.md#english) for persistence.

| Start in terminal 1 | Try in terminal 2 | Additional requirements |
|---|---|---|
| `jogak run nginx` | Open the displayed loopback URL | Test page and health endpoint only |
| `jogak run redis` | `jogak redis-cli PING` | Host redis-cli |
| `jogak run postgres` | `jogak psql 'SELECT 1'` | psql, clang and ld.lld |
| `jogak run mysql` | `jogak mysql 'SELECT 1'` | Oracle MySQL 8.4+ client |

- Use `jogak dashboard` for a browser view. Closing the tab leaves processes running. Ctrl+C in the dashboard terminal stops services it owns. Each standalone `run` command owns its own session. An abrupt disconnect can leave temporary files behind.
- JogakCloud checks the pinned ARM64 image and layer digests, extracts selected dependencies, stages them under a random directory in `/data/local/tmp` and connects loopback ports via ADB. The four profiles bypass the original container entrypoints. They run with ADB shell permissions. Review the [trust model](../SECURITY.md) before running code.
- The first pull needs internet access. The default cache is `~/.cache/jogak`. Use the same `--cache` directory for the server and client. A private session file holds credentials until normal shutdown. Keep the cache and dashboard URL private.
- Redis uses a 32 MiB data limit with persistence disabled. PostgreSQL uses a fresh cluster and an Android compatibility adapter. MySQL starts a fresh InnoDB directory, uses the jogak database and requires TLS. Both SQL profiles limit connections to eight.
- `python -m jogak inspect redis:8.0.4-alpine /usr/local/bin/redis-server` inspects a binary without a phone. Supplying an explicit ELF executable to `run` is experimental and defaults to 20 seconds. Prefer static or musl executables. The bundled glibc adaptation is specific to the MySQL profile. Full image filesystems, users, volumes, namespaces, Docker networks and general Compose support are outside this mode.

## 한국어


USB로 연결한 비루팅 Android 폰을 개발용 서버로 씁니다. Mac에서 `jogak dashboard`를 실행하면 브라우저에서 nginx, Redis, PostgreSQL, MySQL을 시작하고 종료할 수 있습니다. 폰 화면은 USB 디버깅을 승인할 때만 필요합니다. 폰에 별도 앱을 설치하지 않습니다.

공식 Docker 이미지에서 필요한 ARM64 실행 파일과 라이브러리를 추출해 Android 커널에서 직접 실행합니다. **실험용 임시 서비스이며 종료 시 데이터가 삭제됩니다.** 실행에 사용한 컴퓨터와 USB 연결이 계속 필요합니다. 데이터 보존, 자동 복구, 무인 운영, 컨테이너 격리는 지원하지 않습니다.

개발용 노트북과 여분의 폰이 있다면, 폰의 CPU와 메모리로 테스트 서비스를 돌리면서 컴퓨터에서는 평소 쓰던 클라이언트로 접속할 수 있습니다. [Z 플립5의 Redis 단기 측정](../benchmarks/README.md)에서는 Android 셸 직접 실행 대비 95.2~99.0%의 처리량을 기록했습니다. 일반 Linux의 Docker와는 비교하지 않았습니다.

### 빠른 시작

1. 컴퓨터에 Python 3.10 이상과 [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools)를 준비합니다. USB 디버깅을 허용한 ARM64 기기 한 대가 `adb devices -l`에 표시되는지 확인합니다.
2. 처음 설치할 때만 저장소 루트에서 Python 가상 환경을 활성화하고 `python -m pip install .`을 실행합니다. 명령을 실행할 각 터미널에서 프로젝트 가상환경을 활성화하세요.
3. 터미널에서 다음 한 줄을 실행합니다. 첫 이미지 다운로드에는 인터넷이 필요합니다. 이후에는 해시로 검증한 캐시를 사용할 수 있습니다.

```sh
jogak dashboard
```

대시보드가 로컬 브라우저에 열립니다. Mac에서 배포본의 `JogakCloud Dashboard.command`를 더블 클릭해도 됩니다. 브라우저가 열리지 않으면 터미널에 표시된 전체 주소를 사용하세요. 이 주소는 세션별로 바뀌며 해당 컴퓨터에서 서비스를 제어할 수 있으므로 공유하지 마세요. 브라우저 자동 열기를 끄려면 `jogak dashboard --no-open`을 사용합니다.

- **실행**을 누르면 각 서버의 실제 HTTP, PING, 또는 SQL 응답을 확인한 뒤 접속 정보를 표시합니다. 기기 정보는 약 6초 간격으로 다시 읽습니다. 표시된 응답은 시작 시 확인한 결과입니다.
- **종료**는 해당 대시보드에서 실행한 서버만 중지합니다. 다른 터미널에서 실행한 서버는 그 터미널에서 종료하세요. JogakCloud 이외의 서비스는 조회하거나 제어하지 않습니다.
- 브라우저 탭을 닫아도 서버는 유지됩니다. 대시보드를 실행한 터미널에서 **Ctrl+C**를 누르면 그 대시보드에서 시작한 서버도 종료됩니다. USB를 갑자기 분리하면 폰에 임시 파일이 남을 수 있습니다.

### 터미널로 실행

아래 표에서 원하는 행의 명령을 입력하세요. 첫 번째 터미널에 `ready`가 뜨면 두 번째 터미널에서 확인합니다. 시간 제한은 `jogak run --timeout 60 postgres`처럼 설정합니다.

| 실행 | 버전 | 두 번째 터미널 또는 브라우저 | 준비물 |
|---|---|---|---|
| `jogak run nginx` | 1.28.3 Alpine | 표시된 http://127.0.0.1 포트로 접속 | 기본 설치 |
| `jogak run redis` | 8.0.4 Alpine | `jogak redis-cli PING` | 클라이언트에 redis-cli 필요 |
| `jogak run postgres` | 16.16 Alpine | `jogak psql 'SELECT 1'` | psql, clang, ld.lld |
| `jogak run mysql` | 8.4.13 Oracle Linux | `jogak mysql 'SELECT 1'` | Oracle MySQL 8.4 이상 클라이언트 |

- nginx는 테스트 페이지와 기동 확인용 경로만 제공합니다. 외부 사이트 호스팅 설정은 포함하지 않습니다.
- Redis는 `maxmemory`를 32 MiB로 설정하고 RDB 자동 저장과 AOF를 끕니다. 이 값은 프로세스 전체의 메모리 상한과 다릅니다.
- PostgreSQL은 시작할 때 작은 호환 라이브러리를 컴파일합니다. Android의 사용자 정보와 셸 경로를 처리하고 매번 새로 생성한 클러스터에서 공유 메모리 헤더를 mmap으로 구현합니다. 안정 버전 Rust에 포함된 ld.lld와 Homebrew libpq 또는 postgresql 패키지의 psql도 탐색합니다. 연결은 최대 8개, shared_buffers는 8 MiB입니다. 기본 계정과 DB는 postgres입니다. JIT, 병렬 워커, 자동 청소를 끕니다. 저장한 클러스터를 재사용하는 용도로 설계하지 않았습니다.
- MySQL은 매번 새 DB를 초기화합니다. TCP에 TLS를 요구하고, 임시 계정 jogak은 jogak DB만 사용합니다. 유닉스 소켓과 MySQL X 프로토콜을 끕니다. InnoDB 버퍼 풀은 32 MiB, 연결은 최대 8개입니다. MariaDB 클라이언트의 호환성은 검증하지 않았습니다.
- 두 SQL 클라이언트는 질의를 생략하면 대화형으로 열립니다. 별도 네트워크 접속 옵션은 받지 않습니다.

### USB 임시 실행 방식과 경계

**신뢰하는 이미지와 명령에만 사용하세요.** Android의 ADB 셸 권한으로 실행합니다. 프로세스, 파일시스템과 네트워크를 컨테이너처럼 격리하지 않습니다. SHA-256 검증은 출처와 코드 안전성을 보증하지 않습니다. 공개망에서 운영하거나 실제 자산·고객 데이터를 처리하지 마세요.

1. Docker Hub 공식 이미지의 `linux/arm64` 매니페스트, 설정과 레이어를 SHA-256으로 확인합니다. 네 서비스는 다이제스트가 고정되어 있습니다. 기본 캐시는 `~/.cache/jogak`입니다. 태그로 검사할 때는 레지스트리에 다시 질의합니다. 캐시 위치를 변경하려면 서버와 클라이언트에 같은 `--cache` 경로를 지정하세요.
2. 일반 tar 및 gzip 레이어를 순서대로 병합하고 OCI whiteout을 처리합니다. 경로 이탈과 특수 파일은 거부합니다. MySQL에는 검증한 두 레이어에서 지정된 일반 파일만 추출하는 전용 처리를 적용합니다.
3. ARM64 ELF의 의존성을 확인해 실행에 필요한 파일을 보냅니다. 기기에서 tar의 SHA-256을 다시 확인합니다. 실행마다 `/data/local/tmp/jogak-<임의값>`에 전용 디렉터리를 만들고 종료 시 정리합니다. 낮은 CPU 우선순위를 사용합니다.
4. 폰과 컴퓨터의 루프백 임시 포트를 USB로 연결합니다. DB는 매번 새 비밀번호를 생성합니다. 접속 정보는 실행 중 캐시의 `<서비스>-session.json`에 권한 0600으로 보관합니다. 정상 종료 시 파일과 해당 포워딩을 제거합니다. 캐시 경로당 서비스별로 한 세션만 실행할 수 있습니다.
5. 폰은 시작 완료 후 15초 동안 컴퓨터에서 신호가 오지 않으면 관리 중인 프로세스를 종료하도록 설계했습니다. 갑작스러운 연결 단절, 강제 종료, 절전과 재부팅 시 복구는 실기기에서 검증하지 않았습니다.

## 다른 이미지 검사와 실행

```sh
python3 -m jogak inspect redis:8.0.4-alpine /usr/local/bin/redis-server
alpine='alpine@sha256:e233f2058b0628266762f745a2c17e623b418e0090f47d223909d1f9a7d4367e'
redis='redis@sha256:55159ba0c16f0a9368b69f0d905d279f7dbeb2878ce87d33bf781f0eed59e8da'
python3 -m jogak run "$alpine" /bin/busybox uname -m
python3 -m jogak run "$redis" /usr/local/bin/redis-server --version
python3 -m jogak --model SM-F731N --cpu 4 bench-redis "$redis"
```

`inspect`는 폰 없이도 동작합니다. 실행 파일 경로를 명시한 일반 `run`은 기본 20초로 제한됩니다. 일반 실행은 정적 ELF와 musl 기반 바이너리 위주로 지원하며 glibc 지원은 지정한 MySQL 프로필에 한정됩니다. 원래 이미지의 ENTRYPOINT, CMD, 초기화 스크립트, 파일시스템, 사용자, 환경 변수, 볼륨, Docker 네트워크와 Compose를 재현하지 않습니다. 모든 이미지나 Android 기기에 대한 호환성을 보장하지 않습니다.

[OCI image layers](https://github.com/opencontainers/image-spec/blob/main/layer.md) · [OCI configuration](https://github.com/opencontainers/image-spec/blob/main/config.md) · [Docker Registry authentication](https://docs.docker.com/reference/api/registry/auth/)
