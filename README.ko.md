# JogakCloud · 조각구름 ☁️

[English](README.md) · [유사 프로젝트 비교](COMPARISON.md#한국어) · [Android 빌드](android/README.md#직접-빌드하기) · [보안 안내](SECURITY.md#한국어) · [변경 기록](CHANGELOG.md)

**루팅하지 않은 ARM64 안드로이드 폰에서 nginx, Redis, PostgreSQL, MySQL을 실행합니다.** 잠깐 쓸 Redis가 필요하면 컴퓨터에서 `jogak run redis`를 실행하세요. 다음 날에도 같은 DB를 쓰려면 Android 앱으로 시작하세요. 앱은 USB를 뽑아도 폰에서 동작합니다.

**v2.0.0-alpha.4 · 소스 공개판**입니다. 개발과 테스트 데이터용이며 APK와 서버 실행 파일은 포함하지 않습니다.

**[처음 설치하기](docs/Quickstart.md#한국어) · [USB 없이 폰 단독으로 쓰기](docs/Phone-Setup.md#한국어) · [AI와 MCP 연결하기](docs/AI.md#한국어)**

![예시 데이터로 표시한 조각구름 대시보드와 실행 중인 네 서비스](docs/dashboard-ko.png)

*폰에서 제공하는 대시보드를 USB로 연결한 예시 화면입니다. 상태 수치는 설명용입니다.*

## 데이터를 어디에 둘지 먼저 정하세요

| 목적 | 시작 방법 | 종료하면 |
|---|---|---|
| 앱 설치 없이 테스트 | `jogak run redis` 또는 `jogak dashboard` | 임시 서비스를 종료하면 **데이터가 삭제됩니다**. 실행 중에는 USB가 필요합니다. |
| DB를 폰에 보관 | [앱을 빌드해 설치](android/README.md#직접-빌드하기)하고 **실행** 선택 | 정상 종료 뒤에도 앱에 남습니다. 앱을 삭제하거나 저장공간을 비우면 사라집니다. |
| 폰 앱을 컴퓨터로 관리 | USB로 `jogak phone` 또는 키 등록 후 `jogak files` | 관리 화면을 닫아도 폰의 서비스는 유지됩니다. |

## USB로 Redis 실행하기

macOS 또는 Linux에서 Python 3.10 이상과 [ADB](https://developer.android.com/tools/releases/platform-tools)를 준비하세요. 앱을 설치할 필요가 없습니다. [소스 ZIP](https://github.com/junegun/JogakCloud/releases/tag/v2.0.0-alpha.4)을 풀었다면 `setup.sh`가 있는 폴더에서 세 번째 줄부터 실행하세요.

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

[APK를 직접 빌드](docs/Phone-Setup.md#한국어)해 설치하고 폰에서 한 번 엽니다. 암호화 백업, 재부팅 후 첫 잠금 해제 시 자동 시작, 웹 터미널, 파일 관리자와 Ubuntu·Debian·Alpine 셸을 사용할 수 있습니다.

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

Z 플립5에서 Redis 8.0.4와 부하 생성기를 함께 실행했습니다. USB는 준비와 결과 수집에 썼고 요청은 폰 내부에서 처리했습니다. 케이블을 뺀 뒤에는 앱의 저장 설정으로 별도 측정했습니다.

**JogakCloud USB 임시 실행은 첫 세트에서 초당 29,830건, 나중에 반복한 대조 시험에서 18,657건**이었습니다. 첫 세트에서 Termux의 PRoot는 2,754건, QEMU 소프트웨어 가상 머신 안의 Docker는 577건이었습니다. 각 환경에서 함께 실행한 부하 생성기 비용이 포함된 단기 시험입니다. 이 결과로 일반 Linux의 Docker 비용이나 폰의 영속 앱 성능을 추정할 수 없습니다.

**USB 분리 시험**에서는 앱에 포함된 Redis의 영속 저장을 켜고 별도 폴더를 사용했습니다. 연결 시 GET 중앙값은 초당 23,426건, 케이블을 뺀 상태에서는 **초당 24,755건**이었습니다. 분리 중 Wi-Fi SSH로 접속해 앱의 nginx 응답도 확인했습니다. [분리 시험 조건과 한계](benchmarks/RESULTS.md#usb-분리-실측)

참고로 **AWS EC2 t4g.medium**에서 2 vCPU 중 하나에 Redis 6.0.16과 부하 생성기를 고정해 측정한 GET 중앙값은 **초당 41,842건**이었습니다. 폰과 Redis 버전 및 백그라운드 부하가 다릅니다.

[전체 실측과 Compose 기동 시간, EC2 및 Mac 비교](benchmarks/RESULTS.md#한국어) · [유사 프로젝트 비교](COMPARISON.md#한국어) · [실기기 검증 기록](android/README.md#device-checks) · [이전 Redis 측정](benchmarks/README.md)

## 참여와 라이선스

[기여 안내](CONTRIBUTING.md#한국어)에 테스트 방법과 개선 과제를 정리했습니다. 로그를 공유하기 전에 [보안 안내](SECURITY.md#한국어)를 확인하세요.

JogakCloud 자체 코드는 [MIT](LICENSE)를 따릅니다. 외부 구성요소에는 [개별 조건](THIRD_PARTY_NOTICES.md)이 적용됩니다. APK를 재배포하기 전에 해당 조건을 확인하세요.
