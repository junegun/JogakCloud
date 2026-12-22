# JogakCloud 2.0.0-alpha.8 · Android

[한국어](#한국어) · [English](#english) · [APK 설치 및 기본 사용법 / APK setup](README.md)

## 한국어

[배터리 시험용 서비스 준비](#배터리-시험용-서비스-준비)에서 네 서비스를 한 번에 시작하는 방법을 확인하세요.

### 어디서 시작하나요?

폰에서 JogakCloud를 엽니다. 화면을 쓰기 어렵다면 USB 디버깅을 승인한 컴퓨터에서 같은 버전의 CLI와 ADB로 `jogak phone`을 실행하세요. **터미널**, **파일**, **앱**, **Compose**, **실험실**은 폰 앱, USB 대시보드, 소유자 키로 연결한 SSH 터널에서 표시됩니다. Wi-Fi 공유 링크는 이 도구에 접근할 수 없습니다. USB 대시보드 주소는 비공개로 관리하세요.

**셸은 JogakCloud 서버와 Android 앱 UID를 공유합니다.** 명령으로 앱 내부 데이터와 접속 키를 읽거나 바꿀 수 있습니다. 신뢰하는 명령과 코드만 실행하세요. PRoot의 `root` 표시는 Linux 환경 안에서만 유효합니다. 폰의 Android 권한은 그대로 유지됩니다.

### Ubuntu 설치와 웹 터미널

1. **앱 → Linux 환경 → Ubuntu → 설치**를 누릅니다. APK에 포함된 ARM64 파일을 앱 전용 저장공간에 풀기 때문에 오프라인 설치가 가능합니다. Ubuntu 24.04.5 LTS, Debian 12, Alpine 3.22.8을 각각 설치할 수 있습니다.
2. **터미널 열기**를 누릅니다. **터미널** 탭에서 설치한 환경을 고르고 **세션 시작**을 눌러도 됩니다. Ubuntu에서 아래 명령을 한 줄씩 입력하고 **전송** 또는 Enter를 누르세요.

   ```sh
   cat /etc/os-release
   uname -m
   pwd
   ```

3. 작업 폴더와 셸 변수는 열린 세션 안에서 유지됩니다. 실행 중인 명령에 중단 신호를 보내려면 **Ctrl+C**를 누릅니다. 다른 환경으로 바꾸려면 **세션 종료** 후 선택하세요. 웹 터미널은 입력한 내용을 화면에 표시합니다. 대화형 프로그램은 USB SSH로 사용하는 편이 좋습니다.

세 환경은 PRoot로 Android의 Linux 커널을 사용합니다. `/etc/os-release`는 배포판을, `uname -r`은 폰의 커널을 보여 줍니다. 각 환경의 파일 변경 사항은 세션을 닫거나 앱을 다시 시작해도 남습니다. 세 환경에서 모두 `/workspace`를 통해 같은 작업 파일에 접근할 수 있습니다.

### 개발 도구와 USB SSH

**앱 → 개발 도구**에서 Python 3.12.16, Node.js 24.24.0, Java 17.0.19를 설치할 수 있습니다. 이 도구의 실행 대상은 **Android** 셸입니다. **터미널**에서 Android를 선택하고 설치한 도구에 해당하는 명령을 실행하세요.

```sh
python3 --version
node --version
java -version
```

컴퓨터에서는 아래 CLI 명령으로 목록을 확인하거나 필요한 항목만 설치할 수 있습니다. 설치 이름은 `ubuntu`, `debian`, `alpine`, `python`, `node`, `java`입니다.

```sh
jogak catalog
jogak install ubuntu
jogak install python
```

**터미널 → SSH 및 키**에서 선택한 셸의 접속 명령을 복사하세요. 컴퓨터에 ADB와 OpenSSH의 `ssh`, `ssh-keygen`이 필요합니다. 아래에서 원하는 명령 하나를 실행합니다.

```sh
jogak ssh
jogak ssh --distro ubuntu
```

첫 명령은 Android 셸을, 두 번째 명령은 설치된 Ubuntu 셸을 엽니다. 세션마다 임시 키를 만들고 USB로 호스트 키를 확인합니다. USB 모드에서 SSH는 키 인증만 사용하며 폰의 루프백 주소에서만 연결을 받습니다. USB를 유지하고 사용 후 `exit`를 입력하세요.

### Wi-Fi에서 소유자 키로 접속하기

1. 신뢰하는 컴퓨터와 폰을 같은 사설 Wi-Fi에 연결하세요. 폰에서 앱을 열고 USB 디버깅을 승인한 컴퓨터에서 `jogak key pair`를 한 번 실행합니다. 폰에 공개키 하나를 등록하고 폰의 SSH 호스트 키를 컴퓨터에 저장합니다. 이때 Wi-Fi SSH도 켜집니다.
2. 폰이나 `jogak phone`에서 **터미널 → SSH 및 키** 또는 **파일 → SSH 키**를 열면 소유자 키 지문과 접속 주소를 볼 수 있습니다. **키 소유자는 앱의 셸, 서버 데이터, 전체 대시보드에 접근할 수 있습니다.** 개인키와 브라우저 주소를 공유하지 마세요.
3. 이제 USB 없이 아래 명령 중 하나로 접속하세요. Linux 환경은 먼저 설치하세요. SSH를 켠 뒤 새로 설치했다면 껐다 켜서 목록을 갱신하세요.

```sh
jogak ssh --key
jogak ssh --key --distro ubuntu
jogak ssh --key --distro debian
jogak ssh --key --distro alpine
jogak files
jogak sftp
```

- `jogak files`는 SSH 터널로 브라우저에서 **파일** 탭을 엽니다. Mac에서 `JogakCloud Files.command`를 더블 클릭해도 됩니다. 터미널에서 Ctrl+C를 누르면 해당 터널만 닫힙니다. 큰 파일은 OpenSSH의 SFTP로 작업 폴더에 전송하세요.
- 컴퓨터의 기본 개인키는 `~/.config/jogak/keys/id_ed25519`입니다. 암호문구 없이 저장하므로 디렉터리 권한 0700과 파일 권한 0600을 유지하세요. 기존 Ed25519 개인키는 `jogak key pair --identity PATH`로 지정합니다. 키를 교체하려면 먼저 기존 등록을 해제하세요.
- 같은 사설 Wi-Fi 서브넷에서만 TCP 18222로 접속할 수 있습니다. 비밀번호 로그인은 지원하지 않습니다. 기본 설정에서는 네트워크 변경이나 재시작 후 폰에서 다시 켜거나 USB로 `jogak key on`을 실행하세요. 새 주소는 `jogak key status`로 갱신하거나 접속 명령에 `--host PRIVATE_IP`를 붙입니다.
- USB에서 `jogak key off`로 연결을 끄거나 `jogak key revoke`로 폰의 공개키 등록까지 해제합니다. 컴퓨터의 키 파일은 유지됩니다. 폰과 USB 대시보드에서도 제어할 수 있습니다. 서비스 백업에는 SSH 키, 작업 파일, Linux 환경, 가상 디스크가 포함되지 않습니다.

**Wi-Fi SSH 자동 복구 · alpha.7** · [신뢰하는 Wi-Fi에서 대시보드 복구](README.md#신뢰하는-wi-fi에서-대시보드-복구)를 먼저 설정하세요. 같은 Wi-Fi에서 소유자 키를 등록한 다음 **설정 → 자동 복구 → Wi-Fi SSH 자동 복구**를 켜면 현재 SSH가 꺼져 있어도 등록된 키로 접속할 수 있게 됩니다. 신뢰한 액세스 포인트와 서브넷이 일치할 때만 다시 엽니다. 재부팅 후에는 첫 잠금 해제와 앱 시작이 필요합니다.

**SSH를 끄거나 키를 해제하면 SSH 자동 복구도 꺼집니다.** HTTPS 로그인이나 기억한 브라우저는 SSH 권한을 주지 않습니다. 반대로 대시보드에서 브라우저 권한을 회수해도 SSH 키는 유효합니다.

### 파일 관리와 보존 범위

- **파일 → 새 폴더** 또는 **새 파일**로 작업 항목을 만듭니다. 파일 이름을 누르면 UTF-8 텍스트를 편집할 수 있습니다. 연필 아이콘으로 이름을 바꾸고 휴지통 아이콘으로 삭제합니다. 삭제는 영구적이며 폴더는 비어 있어야 합니다.
- USB 또는 SSH로 연결한 브라우저에서 **업로드**와 **다운로드**를 사용하면 바이너리도 전송할 수 있습니다. 편집과 전송은 파일당 최대 2 MiB입니다. 이름은 255바이트 이하여야 하며 점으로 시작하는 숨김 항목, 경로 구분자, 심볼릭 링크는 지원하지 않습니다.
- **백업·복원은 nginx, Redis, PostgreSQL, MySQL의 서비스 데이터와 접속 키만 포함합니다.** 작업 폴더와 배포판의 파일은 별도로 보관하세요. 중요한 파일은 미리 `/workspace`로 복사하여 컴퓨터로 내려받으세요. 앱 삭제나 저장공간 초기화 시 앱 내부 파일도 삭제됩니다.

### Compose로 서비스 실행

**Compose → 예제 불러오기**로 시작하거나 아래 내용을 편집한 뒤 **서비스 시작**을 누르세요. 컴퓨터에서는 같은 내용을 `compose.yaml`로 저장하고 아래 CLI 명령을 실행합니다.

```yaml
services:
  web:
    image: nginx
    depends_on: [db, cache]
  db:
    image: postgres
  cache:
    image: redis:8.0.4-alpine
```

```sh
jogak compose -f compose.yaml up -d
```

- UTF-8 기준 최대 8 KiB의 `services` 목록을 읽습니다. 서비스 이름 앞에는 공백 두 칸, 필수 항목 `image`와 선택 항목 `depends_on` 앞에는 네 칸을 사용하세요. 탭, 중복 이름, 동일 이미지의 여러 인스턴스는 허용되지 않습니다.
- `depends_on`에는 같은 파일에 선언한 서비스 이름을 적습니다. 위 예제는 `db`와 `cache`를 먼저 시작한 뒤 `web`을 시작합니다. 한 줄 목록 또는 아래처럼 각 항목 앞을 공백 여섯 칸으로 들여쓴 목록을 사용하세요. 순환 참조, 선언하지 않은 서비스, 상태 확인 조건은 지원하지 않습니다.

```yaml
    depends_on:
      - db
      - cache
```

- 앱에 포함된 `nginx:1.28.3-alpine`, `redis:8.0.4-alpine`, `postgres:16.16-alpine`, `mysql:8.4.13`을 사용합니다. 태그를 생략할 수 있습니다. 외부 이미지 다운로드, 빌드, 포트 변경, 볼륨, 환경 변수는 지원하지 않습니다.
- 앱의 기존 데이터와 포트를 그대로 사용합니다. 목록에 없는 서비스는 현재 상태를 유지합니다. 종료는 **서비스 → 종료**에서 개별적으로 합니다.

### 배터리 시험용 서비스 준비

[24시간 서버 모드](README.md#24시간-서버-모드)를 켜세요. 폰에서 직접 네 서비스를 시작하거나 위 예제의 `services` 아래에 아래 항목을 `cache`와 같은 깊이로 추가하세요.

```yaml
  sql:
    image: mysql
```

USB 디버깅이 승인된 컴퓨터에서 전체 파일을 저장한 폴더로 이동해 실행합니다.

```sh
jogak compose -f compose.yaml up -d
jogak phone
```

네 서비스가 모두 실행 중인지 확인한 뒤 **전원 설정 → 24시간 배터리 시험 → 시험 준비**를 누르세요. Ctrl+C로 USB 대시보드를 닫고 케이블과 충전기를 분리한 다음 화면을 끄세요. 시험 기록은 폰에 남습니다. [측정 방법과 통과 조건](README.md#24시간-배터리-시험)을 확인하세요.

### 실험실

**실험실 → QEMU 펌웨어 시험 → 시험 실행** 또는 컴퓨터에서 `jogak probe`를 사용하세요. ARM64 가상 머신에 메모리 192 MiB를 할당하고 QEMU 소프트웨어 에뮬레이션으로 최대 30초간 UEFI를 부팅합니다. 읽기 전용 시험 이미지를 사용하며 가상 머신의 네트워크는 꺼져 있습니다. 메모리가 부족하면 시험을 시작하지 않습니다.

성공은 ARM64 UEFI 시험 프로그램이 실행됐다는 뜻입니다. KVM 접근 여부는 별도 항목입니다. 이 시험으로 Windows 호환성이나 성능을 판단할 수 없습니다.

### Windows Server x64 실행 준비 · 실험 기능

`jogak install windows`는 QEMU 실행기와 펌웨어만 설치합니다. USB에서 `jogak windows check`를 실행하면 192 MiB의 빈 가상 PC를 일시 정지 상태로 초기화하고 CPU와 미디어, 메모리, 저장공간을 점검합니다. **이 결과는 Windows 부팅이나 메모장 실행을 검증하지 않습니다.**

1. 직접 사용할 권한이 있는 BIOS 부팅 가능 Windows Server x64 DVD ISO를 준비하세요. [Microsoft 평가판 안내](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-server-2025)를 확인하세요. 이미지와 제품 키는 앱에 포함되지 않습니다.
2. 같은 Wi-Fi에서 `jogak sftp`로 접속하고 `put "/path/to/server.iso" WindowsServer.iso`로 작업 폴더 최상위에 올리세요. 웹 파일 관리자의 전송 제한은 2 MiB입니다.
3. USB로 `jogak windows check`를 다시 실행하세요. ISO 형식 검사는 출처를 보증하지 않습니다. 신뢰할 수 있는 SHA-256 값이 있으면 `jogak windows boot --sha256 HASH`에서 HASH를 64자리 값으로 교체하세요. 해시 검사를 생략하는 명령은 `jogak windows boot`입니다.
4. 자동 설치 기능은 없습니다. USB 연결을 유지한 채 QEMU 모니터에서 `sendkey ret`로 Enter를 보내고 `screendump frame.ppm`으로 화면을 저장하세요. 출력된 작업 폴더 하위 경로에서 SFTP로 화면을 받습니다. 그래픽 환경을 쓰려면 설치 메뉴의 Desktop Experience 옵션을 선택하세요. 종료 요청은 `system_powerdown`입니다. `quit`은 강제로 전원을 끕니다. 설치 완료 후에는 `jogak windows boot --disk`를 사용하세요.

가상 머신은 네트워크가 꺼진 소프트웨어 에뮬레이션으로 동작합니다. 사용하는 만큼 저장공간을 차지하는 48 GiB 전용 디스크와 2 GiB 메모리를 설정했습니다. JogakCloud는 부팅 전에 폰의 가용 메모리가 3 GiB 이상이고 디스크가 커질 수 있는 남은 용량에 더해 1 GiB가 비어 있는지 확인합니다. 이 조건을 만족해도 Android가 메모리 부족으로 앱을 종료할 수 있습니다. 중요한 작업이 실행 중인 폰에서 무리하게 부팅하지 마세요.

## English

[Prepare all four services for the battery test](#prepare-services-for-the-battery-test) with Compose.

### Where to start

Open JogakCloud on the phone. If the display is unavailable, use a computer already authorized for USB debugging. Install ADB and the matching CLI, then run `jogak phone`. **Terminal**, **Files**, **Apps**, **Compose** and **Lab** appear in the phone app, on the USB dashboard and over a paired owner SSH tunnel. The Wi-Fi sharing link cannot access these tools. Keep the USB dashboard URL private.

**The shells and servers share the app’s Android UID.** Commands can read or change app data and credentials. Run only trusted code. PRoot presents a simulated `root` identity within the Linux environment. Android permissions stay unchanged.

### Install Ubuntu and use the web terminal

1. Select **Apps → Linux environments → Ubuntu → Install**. The app unpacks bundled ARM64 files into private storage and can install offline. Ubuntu 24.04.5 LTS, Debian 12 and Alpine 3.22.8 can be installed separately.
2. Choose **Open terminal**. You can also select an installed environment under **Terminal** and press **Start session**. In Ubuntu, enter each line below and press **Send** or Enter.

   ```sh
   cat /etc/os-release
   uname -m
   pwd
   ```

3. A session retains the working directory and shell variables. Press **Ctrl+C** to interrupt a running command. Use **End session** before switching environments. The web terminal displays your input. Use USB SSH for interactive programs.

All three environments run through PRoot on Android’s Linux kernel. Check `/etc/os-release` for the distribution and `uname -r` for the phone’s kernel. Changes to each environment’s files persist across sessions and app restarts. All three share the same files at `/workspace`.

### Developer tools and USB SSH

Install Python 3.12.16, Node.js 24.24.0 or Java 17.0.19 under **Apps → Developer tools**. Select **Android** in **Terminal** to use these host runtimes. Run the command for each tool you installed.

```sh
python3 --version
node --version
java -version
```

On the computer, you can inspect the catalog and install selected packages. The supported names are `ubuntu`, `debian`, `alpine`, `python`, `node` and `java`.

```sh
jogak catalog
jogak install ubuntu
jogak install python
```

Choose **Terminal → SSH & keys** to copy the command for the selected shell. The computer needs ADB, OpenSSH’s `ssh` client and `ssh-keygen`. Run one of these commands.

```sh
jogak ssh
jogak ssh --distro ubuntu
```

The first opens an Android shell. The second opens an installed Ubuntu environment. Each session creates a temporary key and verifies the host key over USB. In USB mode, SSH accepts key authentication only and listens on the phone’s loopback interface. Keep USB connected and type `exit` when finished.

### Sign in over Wi-Fi with an owner key

Connect the phone and a trusted computer to the same private Wi-Fi subnet. With the app open, use authorized USB debugging and run `jogak key pair` once. This registers one public key on the phone, pins the SSH host key on the computer and enables Wi-Fi SSH. Check the owner fingerprint under **Terminal → SSH & keys** or **Files → SSH key**. **The key grants access to the app shell, server data and full owner dashboard.** Keep the private key and the browser URL secret.

You can now disconnect USB and run any of these commands. Install Linux environments before using them. If you install another one later, turn Wi-Fi SSH off and on to refresh the list.

```sh
jogak ssh --key
jogak ssh --key --distro ubuntu
jogak ssh --key --distro debian
jogak ssh --key --distro alpine
jogak files
jogak sftp
```

- `jogak files` or the Mac launcher `JogakCloud Files.command` opens **Files** in a browser through an SSH tunnel. Ctrl+C closes this tunnel. Use OpenSSH SFTP for larger transfers to the workspace.
- The default private key at `~/.config/jogak/keys/id_ed25519` has no passphrase. Keep the directory at 0700 and the key at 0600. To use an existing unencrypted Ed25519 key, run `jogak key pair --identity PATH`. Revoke the current registration before switching keys.
- TCP port 18222 accepts public-key login on the local private Wi-Fi subnet only. By default, after a restart or network change you must enable SSH on the phone or run `jogak key on` over USB. Use `jogak key status` over USB to refresh the address, or add `--host PRIVATE_IP` to the connection command.
- Over USB, `jogak key off` stops access. `jogak key revoke` also removes the phone's public-key registration and keeps local files. You can also control access on the phone or USB dashboard. Service backups exclude SSH keys, workspace files, Linux environments and VM disks.

**Wi-Fi SSH recovery · alpha.7** · First [enable dashboard recovery on trusted Wi-Fi](README.md#restore-the-dashboard-on-trusted-wi-fi). With the owner key paired and the phone on that network, enable **Settings → Auto-recovery → Restore Wi-Fi SSH**. This opens SSH for the paired key even if SSH was off. It reopens only when the trusted access point and subnet match. After a reboot, the phone must be unlocked once and JogakCloud must start.

**Stopping Wi-Fi SSH or revoking the key cancels SSH recovery.** A remembered HTTPS login grants no SSH access. Revoking browser access leaves the paired SSH key valid.

### Files and backup scope

- Choose **Files → New folder** or **New file**. Open a file by name to edit UTF-8 text. Use the pencil to rename and the trash icon to delete. Deletion is permanent. Folders must be empty.
- **Upload** and **Download** in the USB or SSH browser also support binary files. Editing and transfer are limited to 2 MiB per file. Names can be up to 255 bytes. The file manager excludes leading dots, path separators and symbolic links.
- **Backup covers only the data and credentials of nginx, Redis, PostgreSQL and MySQL.** Keep separate copies of the workspace and distribution files. Copy important files to `/workspace` and download them to your computer before clearing storage or uninstalling the app. Either action removes app-private files.

### Start services with Compose

Select **Compose → Load example**, or edit the following example and press **Start services**. On the computer, save the same content as `compose.yaml` and use the CLI command below.

```yaml
services:
  web:
    image: nginx
    depends_on: [db, cache]
  db:
    image: postgres
  cache:
    image: redis:8.0.4-alpine
```

```sh
jogak compose -f compose.yaml up -d
```

- This subset accepts a UTF-8 document up to 8 KiB containing a `services` map. Indent service names with two spaces and the required `image` and optional `depends_on` fields with four. Tabs, duplicate service names and repeated images are rejected.
- Reference declared service names in `depends_on`. Here the launcher starts `db` and `cache` before `web`. Use the inline list above or indent each item by six spaces as shown below. Cycles, undeclared services and health conditions are unsupported.

```yaml
    depends_on:
      - db
      - cache
```

- Available images are `nginx:1.28.3-alpine`, `redis:8.0.4-alpine`, `postgres:16.16-alpine` and `mysql:8.4.13`. Tags are optional. External image pulls, builds, port remapping, volumes and environment fields are unsupported.
- The launcher reuses the app’s data and ports. Omitted services keep their current state. Use **Services → Stop** to stop individual services.

### Prepare services for the battery test

Enable [24-hour server mode](README.md#24-hour-server-mode). Start all four services on the phone, or add this entry under `services` in the example above, aligned with `cache`.

```yaml
  sql:
    image: mysql
```

On a computer authorized for USB debugging, run these commands from the folder containing the complete file.

```sh
jogak compose -f compose.yaml up -d
jogak phone
```

Check that all four services are running, then choose **Power settings → 24-hour battery test → Prepare test**. Close the USB viewer with Ctrl+C, disconnect both USB and charging power, then turn the screen off. The phone keeps the test record. See [what the test measures and how it passes](README.md#24-hour-battery-test).

### Lab

Choose **Lab → QEMU firmware test → Run test**, or run `jogak probe` on the computer. QEMU uses software emulation to boot ARM64 UEFI for up to 30 seconds with 192 MiB of guest RAM, a read-only test image and networking disabled. The app skips the test when available memory is too low.

A pass means the ARM64 UEFI test program ran. The dashboard reports KVM access separately. The firmware test cannot establish Windows compatibility or performance.

### Prepare an x64 Windows Server VM · experimental

`jogak install windows` installs the QEMU host and firmware only. Run `jogak windows check` over USB to initialize a paused, empty 192 MiB PC and inspect its CPU, media and phone resources. **This test cannot establish that Windows or Notepad runs.**

1. Provide a trusted, BIOS-bootable x64 Windows Server DVD ISO you are entitled to use. See the [Microsoft evaluation instructions](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-server-2025). The app contains no Windows image or product key.
2. Use `jogak sftp` over Wi-Fi and enter `put "/path/to/server.iso" WindowsServer.iso` to put the ISO at the workspace root. The web file manager has a 2 MiB transfer limit.
3. Run `jogak windows check` over USB again. Format checks cannot verify authenticity. With a trusted SHA-256 digest, substitute its 64 hex digits for HASH in `jogak windows boot --sha256 HASH`. The plain `jogak windows boot` command skips the digest check.
4. Installation is manual. Keep USB connected. At the QEMU monitor, use `sendkey ret` for Enter and `screendump frame.ppm` to capture a screen. Retrieve it over SFTP from the printed workspace subfolder. Select Desktop Experience for the graphical desktop. Request shutdown with `system_powerdown`. The `quit` command forces power off. Once installation is complete, use `jogak windows boot --disk`.

This profile uses software emulation, a private 48 GiB sparse disk, 2 GiB of guest memory and no guest network. Before boot, JogakCloud checks for 3 GiB of available RAM and enough free storage for the remaining disk growth plus 1 GiB. These are local safeguards. Android can still terminate apps under memory pressure. Avoid booting while the phone handles important workloads.
