# First Redis over USB · USB로 Redis 처음 실행하기

[한국어](#한국어) · [English](#english) · [Android app](Phone-Setup.md) · [AI / MCP](AI.md)

## 한국어

**목표는 폰에서 Redis를 실행하고 컴퓨터 터미널에서 `PONG`을 확인하는 것입니다.** 루팅, APK, Docker 설치 없이 테스트할 수 있습니다. 이 방식은 USB 연결이 필요하며 종료 시 데이터가 삭제됩니다.

**폰에 데이터를 보관하려면** [폰에서 Setup APK 설치](Phone-Setup.md#한국어)로 이동하세요. 아래 컴퓨터 설정은 건너뛰어도 됩니다.

### 1. 컴퓨터에 설치

macOS 또는 Linux 컴퓨터에 [Python 3.10 이상](https://www.python.org/downloads/), [venv와 pip](https://docs.python.org/ko/3/library/venv.html), [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)를 준비하세요. 첫 설치와 Redis 다운로드에는 인터넷이 필요합니다.

**Git을 쓴다면** 터미널에서 최신 소스를 복사하고 새 폴더로 이동하세요.

```sh
git clone --depth 1 https://github.com/junegun/JogakCloud.git
cd JogakCloud
```

**ZIP을 받았다면** 위 두 줄은 건너뛰세요. [릴리스](https://github.com/junegun/JogakCloud/releases)의 소스 ZIP을 풀고 `setup.sh`가 있는 폴더에서 터미널을 여세요. CLI 설치 스크립트는 `v2.0.0-alpha.4`부터 포함됩니다.

```sh
sh setup.sh --lang ko
```

설치 프로그램은 이 폴더의 `.venv`에만 CLI를 설치합니다. 시스템 Python을 변경하거나 폰에 접속하지 않습니다. `JogakCloud` 버전과 컴퓨터 검사 결과가 나오면 아래 명령을 같은 폴더에서 실행하세요.

### 2. 폰 한 대 연결

1. 여분의 ARM64 안드로이드 폰에서 [개발자 옵션](https://developer.android.com/studio/debug/dev-options)을 여세요. 메뉴가 숨겨져 있다면 설정에서 **빌드 번호**를 7번 누르세요. 갤럭시에서는 **휴대전화 정보 → 소프트웨어 정보**에 있습니다.
2. **개발자 옵션 → USB 디버깅**을 켜고 데이터 케이블로 연결하세요. 잠금을 풀고 본인이 신뢰하는 컴퓨터에만 디버깅을 허용하세요.
3. 컴퓨터에서 아래 명령을 실행하세요. **승인된 USB 폰 1대**와 **arm64-v8a 지원**을 확인하세요. 승인 창이 이때 뜨면 허용한 뒤 명령을 한 번 더 실행하세요.

```sh
./.venv/bin/jogak doctor --device --lang ko
```

### 3. 실행하고 확인

```sh
.venv/bin/jogak run redis
```

`redis ready`와 `PONG`이 보이면 성공입니다. 시작할 때 자동으로 확인하므로 `redis-cli`는 선택 사항입니다. 사용하는 동안 터미널과 USB 연결을 유지하세요. **Ctrl+C로 종료하면 이번 Redis 데이터가 삭제됩니다.** 종료가 끝나면 케이블을 빼세요.

브라우저로 조작하려면 위 시험을 마치고 `.venv/bin/jogak dashboard`를 실행하세요. 브라우저 탭을 닫아도 서버는 유지됩니다. 대시보드에서 시작한 서비스는 해당 터미널에서 Ctrl+C로 종료하세요. 표시된 주소는 비공개로 보관하세요.

| 막힌 곳 | 해결 방법 |
|---|---|
| `python3`, `venv`, `pip`가 없음 | `python3 --version`을 확인하세요. Debian·Ubuntu에서는 패키지 관리자로 `python3-venv`, `python3-pip`를 설치하세요. 기존 `.venv`의 Python이 3.10 미만이거나 pip가 없으면 새 폴더에 소스를 풀고 설치를 다시 실행하세요. |
| `adb`가 없음 | Platform-Tools를 풀고 `adb`가 있는 폴더를 PATH에 추가하세요. 예를 들어 홈 폴더에 풀었다면 `export PATH="$HOME/platform-tools:$PATH"`를 실행하고 `adb version`으로 확인하세요. |
| 폰이 안 보임 | 데이터 케이블, 폰의 잠금과 승인 창을 확인하세요. 사용할 폰 한 대만 연결하고 2단계 검사를 반복하세요. |

[다른 서비스](USB.md#한국어) · [AI 도구 연결](AI.md) · MCP도 설치하려면 `sh setup.sh --lang ko --mcp`를 실행하세요.

## English

**Run Redis on your phone and look for `PONG` on your computer.** No root, APK or Docker installation is required. Keep USB connected. Stopping this service deletes its data.

**To keep data on the phone**, [install the Setup APK on Android](Phone-Setup.md#english) and skip the computer setup below.

### 1. Install on your computer

Use macOS or Linux with [Python 3.10+](https://www.python.org/downloads/), [venv and pip](https://docs.python.org/3/library/venv.html) and [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools). Allow internet access for setup and the first Redis download.

**Using Git?** Copy the latest source and enter the new folder.

```sh
git clone --depth 1 https://github.com/junegun/JogakCloud.git
cd JogakCloud
```

**Downloaded a ZIP?** Skip both commands above. Extract the [release source ZIP](https://github.com/junegun/JogakCloud/releases) and open a terminal in the folder containing `setup.sh`. The CLI setup script first shipped in `v2.0.0-alpha.4`.

```sh
sh setup.sh
```

Setup installs the CLI in this folder's `.venv`. It leaves system Python alone and does not contact your phone. Look for the JogakCloud version and host check results. Run the remaining commands in this folder.

### 2. Connect one phone

1. On a spare ARM64 Android phone, open [Developer options](https://developer.android.com/studio/debug/dev-options). If hidden, tap **Build number** seven times in Settings. On Galaxy phones, look under **About phone → Software information**.
2. Enable **Developer options → USB debugging**. Use a data cable. Unlock the phone and authorize only your trusted computer.
3. Run this check on your computer. Look for **one authorized USB phone** and **arm64-v8a supported**. If the prompt appears now, approve it and repeat the check.

```sh
./.venv/bin/jogak doctor --device --lang en
```

### 3. Start and verify

```sh
.venv/bin/jogak run redis
```

Look for `redis ready` and `PONG`. The startup check runs automatically, so `redis-cli` is optional. Leave the terminal open and USB connected. **Ctrl+C stops Redis and deletes this session's data.** Wait for the command to finish before unplugging.

For browser controls, finish the test above and run `.venv/bin/jogak dashboard`. Keep the displayed URL private. Closing the tab leaves services running. Ctrl+C in the dashboard terminal stops the services it started.

| Problem | Next step |
|---|---|
| Missing `python3`, `venv` or `pip` | Check `python3 --version`. On Debian or Ubuntu, install `python3-venv` and `python3-pip` with your package manager. If an existing `.venv` uses Python below 3.10 or lacks pip, unpack the source in a fresh folder and run setup there. |
| Missing `adb` | Extract Platform-Tools and add the folder containing `adb` to PATH. If you extracted it in your home directory, run `export PATH="$HOME/platform-tools:$PATH"` and check `adb version`. |
| No phone detected | Check the data cable, unlock prompt and debugging authorization. Leave one phone connected and repeat step 2. |

[Other services](USB.md#english) · [AI clients](AI.md) · To include MCP support, run `sh setup.sh --mcp`.
