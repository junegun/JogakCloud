# JogakCloud · Release notes

## v2.0.0-alpha.8 · Battery protection and screen-off testing

[Install or update with JogakCloud Setup](docs/Phone-Setup.md#english). On first launch, choose **Enable mode** or **Not now**. You can change this later under **Connections**.

- [24-hour server mode](android/README.md#24-hour-server-mode) pauses the four managed services at 10% battery or less while unplugged. Connecting power resumes the services that were running. Android battery exemptions and the CPU wake lock are optional.
- Setup uses refreshed Termux packages for PRoot and QEMU. If a previous installer reports a missing download, update Setup and try again.
- The dashboard estimates time to the 10% cutoff from observed battery drain. The [24-hour battery test](android/README.md#24-hour-battery-test) records local checks while the screen stays off and the phone runs on battery. A pass does not establish continuous remote availability or performance under load.

[설치 도우미로 설치하거나 업데이트](docs/Phone-Setup.md#한국어)한 뒤 앱을 처음 열 때 **모드 켜기** 또는 **나중에**를 선택하세요. 이후 **접속 정보**에서 설정을 바꿀 수 있습니다.

- [24시간 서버 모드](android/README.md#24시간-서버-모드)는 전원 없이 배터리가 10% 이하로 떨어지면 관리 대상 서비스 4개를 멈춥니다. 전원을 연결하면 실행 중이던 서비스만 다시 시작합니다. Android 배터리 최적화 예외와 CPU 절전 방지는 각각 선택할 수 있습니다.
- PRoot와 QEMU에 필요한 Termux 패키지 목록을 갱신했습니다. 이전 설치 도우미에서 파일을 찾지 못했다면 도우미를 업데이트하고 다시 시도하세요.
- 대시보드에서 배터리 소모 속도를 바탕으로 10%까지 남은 시간을 추정합니다. [24시간 배터리 시험](android/README.md#24시간-배터리-시험)은 전원을 분리하고 화면을 끈 상태에서 폰 내부의 서비스 상태를 기록합니다. 시험을 통과해도 원격에서 계속 접속할 수 있었는지나 부하가 걸릴 때의 성능은 알 수 없습니다.

## v2.0.0-alpha.7 · Automatic recovery and remembered browsers

[Install or update with JogakCloud Setup](docs/Phone-Setup.md#english). Keep the existing app installed to preserve its data.

- [Configure recovery](android/README.md#restart-after-reboot) for first unlock after reboot, app updates and unexpected service exits. Retries begin after 3.5 seconds and back off to five minutes.
- [Trust one Wi-Fi access point](android/README.md#restore-the-dashboard-on-trusted-wi-fi) to reopen HTTPS. Owner SSH requires separate approval. Additional networks and service ports stay out of recovery.
- A personal browser on that subnet can keep the original view or control role for up to 30 days after code sign-in. Sign out or revoke access to end it earlier.

[설치 도우미로 설치하거나 업데이트](docs/Phone-Setup.md#한국어)하세요. 데이터를 유지하려면 기존 앱을 삭제하지 마세요.

- [자동 복구](android/README.md#재부팅-후-자동-시작)에서 재부팅 후 첫 잠금 해제, 앱 업데이트, 서비스 오류 시 재시작을 설정합니다. 오류 시 재시도 간격은 3.5초부터 최대 5분까지 늘어납니다.
- [신뢰하는 Wi-Fi에서 대시보드 복구](android/README.md#신뢰하는-wi-fi에서-대시보드-복구)를 켜면 해당 액세스 포인트에서 HTTPS를 다시 엽니다. SSH는 별도 승인이 필요합니다. 추가 사설망과 서비스 포트는 자동 복구 대상에서 제외됩니다.
- 같은 서브넷의 개인 브라우저에서 코드 로그인 후 조회 또는 제어 권한을 최대 30일간 유지할 수 있습니다. 로그아웃하거나 접속 권한을 회수하면 즉시 종료됩니다.

## v2.0.0-alpha.6 · Wi-Fi dashboard

- Open the phone's HTTPS address on a trusted network. The default port is 18443. The owner can issue one-time codes for viewing or controlling services and revoke access from the dashboard.
- Allow one additional routed private IPv4 range for code sign-in. SSH and direct service ports keep their own access rules. The dashboard also shows available storage and device uptime.
- [Install or update with JogakCloud Setup](docs/Phone-Setup.md#english). See the [Wi-Fi guide](android/README.md#connecting-over-wi-fi) for certificate verification and session limits.

[설치 도우미로 설치하거나 업데이트](docs/Phone-Setup.md#한국어)한 뒤 [Wi-Fi 공유 설정](android/README.md#집-wi-fi에서-다른-기기로-접속하기)에서 HTTPS 포트를 선택하세요. 조회용 또는 서비스 제어용 일회용 코드를 발급하고 접속 권한을 회수할 수 있습니다. 추가로 허용한 사설망에서는 코드로만 로그인할 수 있습니다. 대시보드에는 저장 공간과 기기 가동 시간도 표시됩니다.

## v2.0.0-alpha.5 · Install from your phone

- Install [JogakCloud Setup](https://github.com/junegun/JogakCloud/releases/download/v2.0.0-alpha.5/JogakCloud-Setup-2.0.0-alpha.5-arm64.apk) on Android 10+ ARM64. Follow the [two installation prompts](docs/Phone-Setup.md#english). Setup downloads about 473 MB of pinned files, checks their hashes and verifies the complete app and its signer. Keep 3 GB free. Installation depends on the original hosts.
- The full app includes all four servers, backup and restore, terminal, SSH/SFTP, files, Compose, Linux userlands, development tools and VM experiments. The desktop CLI remains optional. Existing self-signed installations need their own signing key for updates.
- The [Korean guide](docs/Phone-Setup.md#한국어), English guide and read-only MCP now point to the same installer. Both READMEs show measured throughput by runtime, power source and host.

Android 10 이상 ARM64 폰에서 [설치 도우미](docs/Phone-Setup.md#한국어)를 연 뒤 전체 앱 설치를 승인하세요. 컴퓨터 없이 설치할 수 있습니다. 최초 설치에는 인터넷과 약 473 MB의 추가 다운로드가 필요합니다. 여유 공간 3 GB 이상을 권장합니다. 기존 앱과 서명이 다르면 삭제하지 말고 기존 키로 서명한 업데이트를 사용하세요.

## v2.0.0-alpha.4 · Installation and AI guidance

- [Install](docs/Quickstart.md#english) in a local virtual environment with `sh setup.sh`. Check computer prerequisites with `jogak doctor` or add `--device` to check one USB phone. Use `--json` for automation.
- [Set up MCP](docs/AI.md#english) with `sh setup.sh --mcp`. The optional local server offers bilingual guides and read-only diagnostics. Device queries are opt-in. See [agent instructions](AGENTS.md) and [documentation index](llms.txt).
- [Build and verify the phone app](docs/Phone-Setup.md#english) to keep data after disconnecting. The release contains source only. No phone update is required for the CLI setup tools.

### 한국어

- [처음 설치](docs/Quickstart.md#한국어)할 때 `sh setup.sh --lang ko`를 실행하세요. `jogak doctor`로 컴퓨터를 확인하고 `--device`를 붙이면 USB 폰도 검사합니다.
- [선택 사항인 MCP 서버](docs/AI.md#한국어)는 한·영 안내와 읽기 전용 진단을 제공합니다. 기기 조회는 직접 켜야 합니다.
- [폰 단독 설치와 확인](docs/Phone-Setup.md#한국어) 절차를 추가했습니다. 소스 전용 배포이며 CLI 설치 도우미는 폰 앱을 업데이트하지 않아도 사용할 수 있습니다.

## v2.0.0-alpha.3 · First public source candidate

**For local development on ARM64 Android.** This source package contains the CLI, shared dashboard, Android app sources, tests, build recipes and benchmark data. Build your own signed APK. No prebuilt APK, service payload, OS image, private key or device backup is included.

### Start here

- [Try a disposable Redis instance](README.md#try-redis-over-usb) without installing an Android app. Stopping it removes its data.
- [Build the phone app](android/README.md#build) to keep nginx, Redis, PostgreSQL and MySQL data on the phone. The app supports encrypted service backups and optional private-network access.
- [Pair an SSH key](android/STUDIO.md#english) to reach the owner dashboard, workspace, SFTP and installed Linux shells. The key grants full app access.

### Changes since the private alpha.2 build

- Updated English and Korean documentation and dashboard service icons.
- Mac launchers look for the checkout's virtual environment. The portable CLI builder uses Python 3 and includes only package code and the dashboard.
- Added public-source checks, packaging tests and a read-only CI workflow. Added [Redis measurements](benchmarks/RESULTS.md) on Android and macOS with a pinned image, PRoot, Docker and Compose.

### Limits

The app uses a shared Android UID. The four profiles implement a limited Compose subset. Android can terminate background services. The source candidate has host-side checks only. See [earlier device checks](android/README.md#device-checks) and [test scope](COMPARISON.md#english). Windows guests remain unverified. Binary redistribution depends on the [third-party review](THIRD_PARTY_NOTICES.md).

### 한국어

첫 공개 후보는 소스 전용입니다. Android 앱은 직접 빌드하며 서명 키와 외부 프로그램은 배포 파일에 포함하지 않습니다. USB 임시 서비스는 종료 시 데이터가 지워집니다. 폰 앱은 정상 종료 뒤에도 서비스 데이터를 보관합니다.

[Redis 실행 방식별 실측과 한계](benchmarks/RESULTS.md#한국어)를 추가했습니다. 기존 비공개 버전에서 한·영 사용 설명서, 서비스 아이콘, Mac 실행기, CLI 패키징과 자동 검사를 개선했습니다. alpha.3은 개발 컴퓨터에서 검증했습니다. 이전 버전의 실기기 시험 범위와 제한 사항은 [검증 기록](android/README.md#device-checks)을 참고하세요.
