# JogakCloud · 조각구름 ☁️

[English](README.md) · [폰 설치](docs/Phone-Setup.md#한국어) · [USB 빠른 시작](docs/Quickstart.md#한국어) · [AI · MCP](docs/AI.md#한국어) · [EC2 · Mac 비교](#성능은-어느-정도인가요)

**루팅 없이 ARM64 안드로이드 폰에서 nginx, Redis, PostgreSQL, MySQL을 실행하세요.**

**[JogakCloud Setup APK 다운로드](https://github.com/junegun/JogakCloud/releases/download/v2.0.0-alpha.8/JogakCloud-Setup-2.0.0-alpha.8-arm64.apk)** · Android 10 이상 · ARM64 · 첫 설치 시 약 473 MB 추가 다운로드

폰에 **JogakCloud Setup**을 설치하고 **다운로드 시작**을 누른 뒤 **JogakCloud** 설치를 승인하세요. 컴퓨터 연결이나 직접 빌드가 필요 없습니다.

**alpha.8 새 기능** · [24시간 서버 모드](android/README.md#24시간-서버-모드)에서는 외부 전원 없이 배터리가 10% 이하로 떨어지면 서비스를 멈춥니다. 전원을 연결하면 실행 중이던 서비스만 다시 시작합니다. [화면을 끄고 실행 시간을 측정](android/README.md#24시간-배터리-시험)해 보세요. 한 번 충전으로 24시간 실행을 보장하지는 않습니다.

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-phone-get-ko-small.svg">
  <img width="100%" src="docs/redis-phone-get-ko.svg" alt="Z 플립5의 Redis GET 처리량 · 초당 요청 수  ·  6회 중앙값. 실행 방식 비교, 영속 저장 끔. JogakCloud USB 29,830, Termux PRoot 2,754, QEMU + Compose 585, QEMU + Docker 577. 동일한 클라이언트로 재시험, 영속 저장 끔. JogakCloud 재측정 18,657, 서버만 PRoot 4,129. 폰 앱 · USB 연결과 분리, 영속 저장 켬. USB 연결 23,426, 배터리 · USB 분리 24,755">
</picture>

영속 저장을 켠 Redis의 읽기 처리량은 USB를 연결했을 때 초당 23,426건, **케이블을 뽑았을 때 초당 24,755건**이었습니다. 두 구간의 측정 범위가 겹쳐 전원만으로 차이를 설명하기는 어렵습니다.

[시험 조건과 원자료](benchmarks/RESULTS.md#한국어) · [USB 분리 시험](benchmarks/RESULTS.md#usb-분리-실측) · [유사 프로젝트 비교](COMPARISON.md#한국어)

<details>
<summary><strong>Z 플립5의 SET · PING 그래프 보기</strong></summary>

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-phone-set-ko-small.svg">
  <img width="100%" src="docs/redis-phone-set-ko.svg" alt="Z 플립5의 Redis SET 처리량 · 초당 요청 수  ·  6회 중앙값. 실행 방식 비교, 영속 저장 끔. JogakCloud USB 29,448, Termux PRoot 2,802, QEMU + Compose 588, QEMU + Docker 567. 동일한 클라이언트로 재시험, 영속 저장 끔. JogakCloud 재측정 18,383, 서버만 PRoot 4,102. 폰 앱 · USB 연결과 분리, 영속 저장 켬. USB 연결 18,706, 배터리 · USB 분리 19,771">
</picture>

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-phone-ping-ko-small.svg">
  <img width="100%" src="docs/redis-phone-ping-ko.svg" alt="Z 플립5의 Redis PING 처리량 · 초당 요청 수  ·  6회 중앙값. 실행 방식 비교, 영속 저장 끔. JogakCloud USB 31,177, Termux PRoot 2,800, QEMU + Compose 603, QEMU + Docker 588. 동일한 클라이언트로 재시험, 영속 저장 끔. JogakCloud 재측정 19,013, 서버만 PRoot 4,134. 폰 앱 · USB 연결과 분리, 영속 저장 켬. USB 연결 24,097, 배터리 · USB 분리 26,111">
</picture>

</details>

**v2.0.0-alpha.8** · 개발과 테스트용입니다. [직접 빌드](android/README.md#직접-빌드하기) · [변경 기록](CHANGELOG.md) · [보안 안내](SECURITY.md#한국어)

## 데이터를 어디에 둘지 먼저 정하세요

| 목적 | 시작 방법 | 종료하면 |
|---|---|---|
| 앱 설치 없이 테스트 | `jogak run redis` 또는 `jogak dashboard` | 임시 서비스를 종료하면 **데이터가 삭제됩니다**. 실행 중에는 USB가 필요합니다. |
| DB를 폰에 보관 | [폰에 앱을 설치](docs/Phone-Setup.md#한국어)하고 **실행** 선택 | 정상 종료 뒤에도 앱에 남습니다. 앱을 삭제하거나 저장공간을 비우면 사라집니다. |
| 폰 앱을 컴퓨터로 관리 | USB로 `jogak phone` 또는 키 등록 후 `jogak files` | 관리 화면을 닫아도 폰의 서비스는 유지됩니다. |

## USB로 Redis 실행하기

macOS 또는 Linux에서 Python 3.10 이상과 [ADB](https://developer.android.com/tools/releases/platform-tools)를 준비하세요. 앱을 설치할 필요가 없습니다. [소스 ZIP](https://github.com/junegun/JogakCloud/releases/tag/v2.0.0-alpha.8)을 풀었다면 `setup.sh`가 있는 폴더에서 세 번째 줄부터 실행하세요.

```sh
git clone --depth 1 https://github.com/junegun/JogakCloud.git
cd JogakCloud
sh setup.sh --lang ko
```

ARM64 폰 한 대를 연결하고 USB 디버깅을 승인하세요. 아래 첫 명령으로 연결을 확인한 뒤 두 번째 명령을 실행하세요.

```sh
.venv/bin/jogak doctor --device --lang ko
.venv/bin/jogak run redis
```

**`redis ready`와 `PONG`이 보이면 성공입니다.** 처음에는 Docker Hub에서 이미지를 내려받습니다. 실행 중에는 USB를 유지하세요. **Ctrl+C로 종료하면 임시 데이터가 삭제됩니다.** [연결 문제 해결](docs/Quickstart.md#한국어) · [다른 서비스 사용법](docs/USB.md#한국어)

## AI에 설치를 도와달라고 하려면

저장소를 읽을 수 있는 AI에 아래 문장을 붙여 넣으세요. [AGENTS.md](AGENTS.md)와 [llms.txt](llms.txt)에 명령과 문서 위치를 정리했습니다.

> JogakCloud의 AGENTS.md를 읽고 내 컴퓨터에서 설치 준비 상태를 확인해 줘. USB로 Redis만 시험할 때와 폰에 데이터를 계속 보관할 때의 차이를 한국어로 알려 줘. 아직 폰 설정이나 데이터는 바꾸지 마.

MCP를 쓰려면 `sh setup.sh --mcp --lang ko`로 설치한 뒤 [연결 안내](docs/AI.md#한국어)를 따르세요. 기본 모드에서는 컴퓨터 환경과 설치 가이드만 조회합니다.

## 폰에 데이터를 남기려면

![예시 데이터로 표시한 조각구름 대시보드와 실행 중인 네 서비스](docs/dashboard-ko.png)

*폰에서 제공하는 대시보드를 USB로 연결한 예시 화면입니다. 상태 수치는 설명용입니다.*

[폰 설치 안내](docs/Phone-Setup.md#한국어)에 따라 설치한 뒤 **JogakCloud**를 열고 원하는 서비스 옆의 **실행**을 누르세요. 암호화 백업, [재부팅·앱 업데이트 후 서비스 자동 복구](android/README.md#재부팅-후-자동-시작), 웹 터미널, 파일 관리자와 Ubuntu·Debian·Alpine 셸을 사용할 수 있습니다.

**다른 기기로 대시보드 보기** · 폰이나 `jogak phone`에서 **대시보드 공유**를 켜세요. 같은 Wi-Fi의 다른 기기에서 표시된 주소(기본값 `https://폰의IP:18443/`)를 열고 인증서 지문을 확인한 뒤 일회용 조회 또는 제어 코드로 로그인하세요. 개인 기기에서는 [신뢰하는 Wi-Fi에서 최대 30일간 로그인 유지](android/README.md#신뢰하는-wi-fi에서-대시보드-복구)를 설정할 수 있습니다. [다른 사설망 연결과 접속 권한 회수](android/README.md#집-wi-fi에서-다른-기기로-접속하기)도 지원합니다.

컴퓨터에서 OpenSSH를 준비하고 신뢰하는 사설 Wi-Fi에 폰과 함께 연결하세요. 첫 줄은 USB로 한 번만 실행합니다. 이후에는 USB 없이 저장한 Ed25519 키로 접속할 수 있습니다.

```sh
. .venv/bin/activate
jogak key pair
jogak ssh --key
jogak files
jogak sftp
```

셸은 `exit`로 나가고 파일 관리자 터널은 Ctrl+C로 닫습니다. 키 소유자는 앱 전체에 접근할 수 있습니다. USB에서 `jogak key off`로 접속을 끌 수 있습니다. [키 관리와 Linux 설치, Compose 예시](android/STUDIO.md#한국어)를 확인하세요.

## 어떤 원리인가요?

공식 Linux ARM64 이미지에서 네 서비스에 필요한 실행 파일과 라이브러리를 골라 Android 커널 위에서 직접 실행합니다. 서비스 실행에 Docker 데몬이나 별도 가상 머신이 필요하지 않습니다. 선택한 Linux 셸은 PRoot로 실행하며 가상 머신 실험 기능은 별도입니다.

앱의 서버와 셸은 Android 앱 권한을 공유하고 USB 임시 실행은 ADB 셸 권한을 사용합니다. **컨테이너 격리가 없으므로 신뢰하는 코드와 테스트 데이터만 사용하세요.** Compose는 네 서비스의 일부 설정만 지원합니다. Android의 전력·메모리 관리로 실행 중인 프로세스가 종료될 수 있습니다.

## 성능은 어느 정도인가요?

각 기기 안에서 Redis와 부하 생성기를 함께 실행했습니다. **Mac과 EC2는 참고용**입니다. Mac은 Docker Desktop의 CPU 하나를 썼고 EC2는 2 vCPU 중 하나에서 다른 작업과 함께 측정했습니다. Redis 버전과 부하가 달라 기기 전체의 성능 순위로 해석하기 어렵습니다.

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-hosts-get-ko-small.svg">
  <img width="100%" src="docs/redis-hosts-get-ko.svg" alt="기기별 Redis GET 처리량 · 초당 요청 수  ·  6회 중앙값. 기기별 참고값, 영속 저장 끔. Mac M4 · Docker Compose 113,695, Mac M4 · Docker Desktop 113,636, AWS EC2 · t4g.medium 41,842, Z 플립5 · 첫 측정 29,830, Z 플립5 · 재측정 18,657">
</picture>

<details>
<summary><strong>EC2 · Mac · Z 플립5의 SET과 PING 그래프 보기</strong></summary>

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-hosts-set-ko-small.svg">
  <img width="100%" src="docs/redis-hosts-set-ko.svg" alt="기기별 Redis SET 처리량 · 초당 요청 수  ·  6회 중앙값. 기기별 참고값, 영속 저장 끔. Mac M4 · Docker Compose 113,636, Mac M4 · Docker Desktop 113,636, AWS EC2 · t4g.medium 41,842, Z 플립5 · 첫 측정 29,448, Z 플립5 · 재측정 18,383">
</picture>

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-hosts-ping-ko-small.svg">
  <img width="100%" src="docs/redis-hosts-ping-ko.svg" alt="기기별 Redis PING 처리량 · 초당 요청 수  ·  6회 중앙값. 기기별 참고값, 영속 저장 끔. Mac M4 · Docker Compose 120,499, Mac M4 · Docker Desktop 113,695, AWS EC2 · t4g.medium 42,735, Z 플립5 · 첫 측정 31,177, Z 플립5 · 재측정 19,013">
</picture>

</details>

- **실행 방식**　Z 플립5의 JogakCloud USB는 첫 측정에서 초당 29,830건, 가상 머신 시험 후 재측정에서 18,657건이었습니다. PRoot 첫 측정과 QEMU에서는 요청을 보내는 프로그램도 같은 환경에서 실행했습니다. QEMU의 소프트웨어 에뮬레이션 비용이 포함돼 일반 Linux의 Docker 성능과 다를 수 있습니다.
- **같은 클라이언트로 재시험**　요청을 보내는 프로그램을 두 경우 모두 Android에서 직접 실행했습니다. Redis를 직접 실행했을 때 18,657건, 서버만 PRoot에서 실행했을 때 4,129건이었습니다.
- **USB 분리 시험**　alpha.2 앱에 포함된 Redis만 별도 폴더에서 실행하고 쓰기 로그를 매초 동기화했습니다. USB가 빠진 동안 Wi-Fi SSH로 접속해 nginx 응답을 확인했습니다. 그래프는 폰 내부 TCP 처리량입니다.

[처리량·지연 시간과 측정 방법](benchmarks/RESULTS.md#한국어) · [USB 분리 시험 CSV](benchmarks/usb-power.csv) · [실기기 기록](android/README.md#device-checks) · [이전 측정](benchmarks/README.md)

## 참여와 라이선스

[기여 안내](CONTRIBUTING.md#한국어)에 테스트 방법과 개선 과제를 정리했습니다. 로그를 공유하기 전에 [보안 안내](SECURITY.md#한국어)를 확인하세요.

JogakCloud 자체 코드는 [MIT](LICENSE)를 따릅니다. 외부 구성요소에는 [개별 조건](THIRD_PARTY_NOTICES.md)이 적용됩니다. APK를 재배포하기 전에 해당 조건을 확인하세요.
