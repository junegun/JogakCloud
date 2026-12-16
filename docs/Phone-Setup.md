# JogakCloud on your phone · 폰에 앱 설치하기

[한국어](#한국어) · [English](#english) · [USB quickstart](Quickstart.md)

## 한국어

**케이블을 뽑은 뒤에도 폰에서 서버를 실행하려면 이 방법을 선택하세요.** 현재 배포본은 소스만 제공합니다. 컴퓨터에서 APK를 직접 빌드한 뒤 폰에 설치합니다. 잠깐 Redis만 써보려면 [USB 빠른 시작](Quickstart.md)을 이용하세요.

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

## English

**Choose this path to run services after unplugging the phone.** This release includes source code. Build and sign the APK on your computer, then install it on the phone. For a temporary Redis test, use the [USB quickstart](Quickstart.md).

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
