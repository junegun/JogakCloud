# JogakCloud on your phone · 폰에 앱 설치하기

[한국어](#한국어) · [English](#english) · [직접 빌드](#개발자용-직접-빌드) · [Build from source](#build-from-source)

## 한국어

**[JogakCloud Setup APK 다운로드](https://github.com/junegun/JogakCloud/releases/download/v2.0.0-alpha.8/JogakCloud-Setup-2.0.0-alpha.8-arm64.apk)** · [릴리스와 체크섬](https://github.com/junegun/JogakCloud/releases/tag/v2.0.0-alpha.8)

**Android 10 이상 ARM64 폰**에서 진행하세요. 설치 도우미가 약 473 MB를 추가로 내려받습니다. Wi-Fi와 여유 공간 3 GB 이상을 권장합니다. 컴퓨터, USB, ADB, CLI, 별도 빌드 도구가 필요 없습니다. 기존 [실기기 기록](../android/README.md#device-checks)은 Android 15와 4 KiB 메모리 페이지를 사용하는 Z 플립5 기준입니다. 16 KiB 기기에서의 동작은 확인되지 않았습니다.

**기존 앱이 있다면** 먼저 [서비스 데이터 백업과 검증](../android/README.md#암호화-백업과-복원)을 마치고 작업 파일도 따로 복사하세요. 백업 중에는 서버가 잠시 멈춥니다. 직접 빌드한 앱과 공개판은 [서명 키](https://developer.android.com/studio/publish/app-signing)가 달라 서로 덮어쓸 수 없습니다. 서명이 다르거나 더 최신 버전이 설치돼 있으면 중단하세요. **앱 삭제나 저장공간 초기화 시 데이터가 지워집니다.**

**공개판 alpha.5, alpha.6, alpha.7에서 업데이트** · 기존 JogakCloud는 그대로 두세요. alpha.7에서 업데이트 직후 서비스를 자동으로 재개하려면 먼저 **설정 → 자동 복구 → 앱 업데이트 후 자동 시작**을 켜세요. 재부팅 설정과 별개입니다. 위의 alpha.8 설치 도우미를 설치하거나 업데이트하세요. 아래 순서대로 파일을 받은 뒤 Android에서 JogakCloud 업데이트를 승인하세요. 앱 업데이트 중에는 서비스 연결이 끊어질 수 있습니다. 앱을 다시 열고 서비스 상태와 [자동 복구 설정](../android/README.md#재부팅-후-자동-시작)을 확인하세요. [Wi-Fi 공유](../android/README.md#집-wi-fi에서-다른-기기로-접속하기)는 필요할 때 다시 켜세요. Wi-Fi 자동 복구는 기본으로 꺼져 있습니다.

설치와 업데이트는 원본 배포처에 의존합니다. 특정 버전의 파일이 내려가면 다운로드가 중단될 수 있습니다. 그때는 [공식 릴리스](https://github.com/junegun/JogakCloud/releases)에 새 도우미가 있는지 확인하세요. 이미 설치한 앱은 실행할 때마다 원본을 다시 받지 않습니다.

### 설치하고 첫 서버 실행하기

Android에서 설치를 두 번 승인합니다. 첫 번째는 설치 도우미, 두 번째는 서버를 실행하는 앱입니다.

1. **설치 도우미** · 위의 APK를 폰에서 열고 **JogakCloud Setup**(`dev.jogak.cloud.setup`) 설치를 승인한 뒤 여세요.
2. **파일 받기** · **다운로드 시작**을 누르고 완료될 때까지 화면을 열어 두세요. Setup이 Docker Hub, Alpine, Termux에서 필요한 파일을 HTTPS로 내려받고 SHA-256 해시를 대조합니다. 폰에서 만든 APK의 서명도 검사합니다. 원본 서버에 연결할 수 없거나 검증에 실패하면 네트워크와 여유 공간을 확인한 뒤 **다시 시도**를 누르세요.
3. **앱 설치** · **설치 권한 설정**이 표시되면 Android에서 출처가 **JogakCloud Setup**인지 확인한 뒤 이 앱의 설치 권한을 허용하고 돌아오세요. **JogakCloud 설치**를 누르고 Android에서 **JogakCloud**(`dev.jogak.cloud`) 설치를 승인하세요.
4. **동작 확인** · **JogakCloud 열기**를 누르세요. 24시간 서버 모드 안내가 뜨면 **나중에**를 선택해도 됩니다. nginx 옆의 **실행**을 누르세요. 폰 브라우저에서 `http://127.0.0.1:18081/health`를 열어 `JogakCloud`가 보이면 성공입니다. 포트를 변경했다면 대시보드에 표시된 포트를 사용하세요.

화면이 꺼진 상태에서 서버를 사용하려면 **접속 정보 → [24시간 서버 모드](../android/README.md#24시간-서버-모드)**를 열어 보세요. 이 모드에서는 외부 전원 없이 배터리가 10% 이하가 되면 네 서비스를 멈춥니다. 전원을 연결하면 실행 중이던 서비스만 다시 시작합니다. Android 배터리 최적화 예외와 CPU 절전 방지는 별도 선택 사항입니다. 배터리가 더 빨리 닳을 수 있고 Android가 앱을 중단할 수 있습니다.

설치가 끝나면 **JogakCloud**를 열어 서버를 관리하세요. 설치 도우미의 설치 권한을 끄거나 **JogakCloud Setup**만 삭제해도 됩니다. [Android 설치 권한](https://developer.android.com/distribute/marketing-tools/alternative-distribution)은 출처별로 적용됩니다. 기기 정책이 설치를 차단하면 진행을 멈추세요. Windows 설치 파일과 제품 키는 포함되지 않습니다.

[앱 설정과 데이터](../android/README.md#한국어) · [SSH와 파일 관리](../android/STUDIO.md#한국어) · [USB 임시 테스트](Quickstart.md#한국어)

## English

**[Download JogakCloud Setup APK](https://github.com/junegun/JogakCloud/releases/download/v2.0.0-alpha.8/JogakCloud-Setup-2.0.0-alpha.8-arm64.apk)** · [Release and checksums](https://github.com/junegun/JogakCloud/releases/tag/v2.0.0-alpha.8)

Use an **ARM64 phone running Android 10 or newer**. Setup downloads about 473 MB of additional files. We recommend Wi-Fi and at least 3 GB of free space. No computer, USB connection, ADB, CLI or build tools are required. [Earlier device checks](../android/README.md#device-checks) used a Z Flip5 with Android 15 and 4 KiB memory pages. Compatibility with 16 KiB devices is unverified.

**Already installed?** [Back up and verify service data](../android/README.md#backup-and-restore) and copy workspace files separately. Backups briefly pause services. Self-built apps and the public release use different [signing keys](https://developer.android.com/studio/publish/app-signing). Stop if the signature differs or a newer version is installed. **Uninstalling the app or clearing its storage erases your data.**

**Upgrading from public alpha.5, alpha.6 or alpha.7?** Keep JogakCloud installed. On alpha.7, enable **Settings → Auto-recovery → Restart after an app update** before updating if you want the services to resume automatically. The reboot preference is separate. Install or update Setup using the alpha.8 APK above, download the files as described below and confirm the JogakCloud update in Android. Connections can drop during the update. Reopen the app, check your services and [recovery settings](../android/README.md#restart-after-reboot) and re-enable [Wi-Fi sharing](../android/README.md#connecting-over-wi-fi) if needed. Wi-Fi recovery is off by default.

Installation and updates depend on upstream availability. If a pinned file disappears, check the [official releases](https://github.com/junegun/JogakCloud/releases) for a newer installer. After installation, launching the server app does not repeat the download.

### Install and start your first server

Android asks you to confirm two installations. The first is the installer. The second is the server app.

1. **Install Setup.** Open the downloaded APK on your phone, confirm installation of **JogakCloud Setup** (`dev.jogak.cloud.setup`) and open it.
2. **Get the files.** Tap **Start download** and keep the screen open until this step finishes. Setup downloads the required files over HTTPS from Docker Hub, Alpine and Termux. It checks the SHA-256 hashes and verifies the signature of the APK assembled on the phone. If a source is unavailable or verification fails, check your network and available storage, then tap **Retry**.
3. **Install the app.** If you see **Open install settings**, check that the source is **JogakCloud Setup**, allow installation from this app and return to Setup. Tap **Install JogakCloud** and confirm the installation of **JogakCloud** (`dev.jogak.cloud`) in Android.
4. **Check nginx.** Tap **Open JogakCloud**. If asked about 24-hour server mode, you can choose **Not now**. Tap **Start** next to nginx. Open `http://127.0.0.1:18081/health` in the phone’s browser. Expect `JogakCloud`. If you changed the port, use the one shown on your dashboard.

To run with the screen off, open **Connections → [24-hour server mode](../android/README.md#24-hour-server-mode)**. When enabled, the app pauses the four services at 10% battery or less while unplugged. Connecting power restarts only those that were running. Android battery exemptions and keeping the CPU awake are separate options. They can increase battery drain, and Android can still stop the app.

Use **JogakCloud** to manage your services. Once installation is complete, you can revoke the installer’s permission or remove **JogakCloud Setup**. Keep **JogakCloud** installed. [Android installation permissions](https://developer.android.com/distribute/marketing-tools/alternative-distribution) apply separately to each source. Stop if device policy blocks installation. Windows media and product keys are not included.

[App settings and data](../android/README.md#english) · [SSH and files](../android/STUDIO.md#english) · [Temporary USB test](Quickstart.md#english)

## 개발자용 직접 빌드

직접 서명하려는 경우에만 아래 단계를 따르세요. Setup으로 설치를 마쳤다면 여기서 끝입니다.

### 1. 컴퓨터 준비

macOS 또는 Linux에서 소스 폴더를 열고 [빠른 시작](Quickstart.md)의 `.venv`를 준비하세요. 아래 명령은 `android/`가 보이는 저장소 최상위에서 실행합니다. 빌드 중에는 폰을 연결하지 않아도 됩니다.

- Python 3.10 이상, **Go 1.26 이상**, JDK 17, curl, clang, LLVM의 `ld.lld`와 `lld-link`가 필요합니다. 컴파일러는 ARM64 Linux와 Windows 대상 코드를 모두 생성할 수 있어야 합니다. 빌드에 펌웨어 시험 프로그램이 포함되기 때문입니다.
- Android SDK Manager에서 **SDK Platform 35**, **SDK Build-Tools 35.0.0**, **Platform-Tools**를 설치하세요. 개별 버전이 안 보이면 **Show Package Details**를 켭니다.
- `JAVA_HOME`은 JDK 17 폴더, `ANDROID_HOME`은 SDK 폴더로 지정하세요. 아래 두 줄은 Apple Silicon Mac에서 Homebrew JDK 17과 기본 SDK 경로를 쓰는 예시입니다. 설치 위치가 다르면 두 경로를 바꾸세요.

```sh
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
export ANDROID_HOME="$HOME/Library/Android/sdk"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH"
go version
javac -version
adb version
```

### 2. APK 빌드

```sh
.venv/bin/python -B android/build.py
```

첫 빌드에서는 인터넷에서 패키지와 Go 모듈을 내려받습니다. 서명 검증이 끝나고 마지막 줄에 **`android/build/JogakCloud.apk` 경로와 파일 크기**가 나오면 성공입니다. 빌드가 실패했다면 이전 APK가 남아 있어도 설치를 멈추세요.

**업데이트용 서명 키를 보관하세요.** 처음 만든 `android/.local/device.jks`와 `android/.local/sign.pass`를 안전하게 백업하세요. Git, 이슈, AI 대화에 올리지 마세요.

### 3. 설치할 폰 확인

테스트용 ARM64 폰 한 대를 데이터 케이블로 연결하고, 신뢰하는 이 컴퓨터에만 USB 디버깅을 허용하세요.

```sh
adb devices -l
adb -d shell getprop ro.product.cpu.abilist
adb -d shell getprop ro.build.version.sdk
adb -d shell pm list packages dev.jogak.cloud
```

대상 폰의 상태가 `device`이고 ABI 목록에 `arm64-v8a`가 있으며 API가 **29 이상**인지 확인하세요. 이는 빌드의 최소 조건입니다. [실기기 기록](../android/README.md#device-checks)은 Android 15, 4 KiB 페이지의 Z 플립5 기준입니다. 마지막 명령에 `package:dev.jogak.cloud`가 나오면 아래 업데이트 안내를 먼저 읽으세요.

**신규 설치**일 때만 실행하고 `Success`를 확인하세요.

```sh
adb -d install android/build/JogakCloud.apk
```

### 4. 케이블을 뽑고 확인

1. 폰에서 **JogakCloud** 앱을 열고 **nginx → 실행**을 누르세요. **실행 중**이 뜨면 USB를 뽑으세요.
2. **폰의 브라우저**에서 `http://127.0.0.1:18081/health`를 여세요. 기본 포트에서 `JogakCloud`가 보이면 성공입니다. 포트를 바꿨다면 대시보드에 표시된 포트를 쓰세요. Wi-Fi 공유와 SSH는 꺼둬도 됩니다.
3. 폰에서 **종료**를 누르면 해당 서버가 멈춥니다. Android의 절전 정책도 실행을 중단할 수 있습니다. 컴퓨터로 관리하려면 USB를 다시 연결하고 `.venv/bin/jogak phone`을 실행하세요. 표시된 비공개 주소는 공유하지 마세요.

**업데이트** 전에는 [서비스 백업과 검증](../android/README.md#암호화-백업과-복원)을 마치고 작업 파일을 따로 복사하세요. 백업 중에는 서버가 잠시 멈춥니다. 같은 키로 서명한 호환 버전만 `adb -d install -r android/build/JogakCloud.apk`로 설치하세요. 서명 오류가 나면 원래 키를 확인하세요. 앱 삭제 또는 저장공간 초기화 시 앱 데이터가 지워집니다.

[서비스와 설정](../android/README.md#한국어) · [SSH와 파일 관리](../android/STUDIO.md#한국어) · [APK 재배포 전 확인](../THIRD_PARTY_NOTICES.md)

## Build from source

Use these steps if you want to sign your own build. Skip this section if you installed JogakCloud with Setup.

### 1. Prepare the computer

On macOS or Linux, set up the `.venv` from the [quickstart](Quickstart.md). Run all commands from the source directory containing `android/`. You can build with the phone disconnected.

- Install Python 3.10+, **Go 1.26+**, JDK 17, curl, clang and LLVM's `ld.lld` and `lld-link`. The build includes a firmware test program, so clang needs both ARM64 Linux and Windows targets.
- In Android SDK Manager install **SDK Platform 35**, **SDK Build-Tools 35.0.0** and **Platform-Tools**. Enable **Show Package Details** to select a specific version.
- Set `JAVA_HOME` to your JDK 17 directory and `ANDROID_HOME` to your SDK directory. The first two lines below use Homebrew JDK 17 and the default SDK location on an Apple Silicon Mac. Replace both paths to match your installation.

```sh
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
export ANDROID_HOME="$HOME/Library/Android/sdk"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH"
go version
javac -version
adb version
```

### 2. Build the APK

```sh
.venv/bin/python -B android/build.py
```

The first build downloads packages and Go modules. After verifying the signature, the builder prints the **path to `android/build/JogakCloud.apk` and its size** on the last line. If the build fails, stop there even if an older APK is present.

**Keep your signing identity for updates.** Securely back up both generated files, `android/.local/device.jks` and `android/.local/sign.pass`. Keep them out of Git, issue reports and AI chats.

### 3. Check the target phone

Connect one ARM64 test phone with a USB data cable. Authorize USB debugging only for your trusted computer.

```sh
adb devices -l
adb -d shell getprop ro.product.cpu.abilist
adb -d shell getprop ro.build.version.sdk
adb -d shell pm list packages dev.jogak.cloud
```

Look for the intended phone in state `device`, `arm64-v8a` in the ABI list and **API 29 or higher**. These are minimum build requirements. [Device checks](../android/README.md#device-checks) cover a Z Flip5 running Android 15 with 4 KiB pages. If the final command shows `package:dev.jogak.cloud`, read the update instructions below first.

For a **fresh installation** only, run this command and look for `Success`.

```sh
adb -d install android/build/JogakCloud.apk
```

### 4. Verify after disconnecting

1. Open **JogakCloud** on the phone. Tap **Start** next to nginx. Wait for **Running**, then unplug USB.
2. In **the phone's browser**, open `http://127.0.0.1:18081/health`. Expect `JogakCloud`. If you changed the default port, use the port on the dashboard. Wi-Fi sharing and SSH can stay off.
3. Tap **Stop** to stop the service. Android power policies can also stop it. To manage the app from your computer, reconnect USB and run `.venv/bin/jogak phone`. Keep the displayed URL private.

**Before updating**, [back up and verify service data](../android/README.md#backup-and-restore) and copy workspace files separately. Backups briefly pause services. Use `adb -d install -r android/build/JogakCloud.apk` only for a compatible build signed with the original key. If signatures differ, locate the original signing files. Uninstalling or clearing app storage erases app data.

[Services and settings](../android/README.md#english) · [SSH and files](../android/STUDIO.md#english) · [Before redistributing an APK](../THIRD_PARTY_NOTICES.md)
