# JogakCloud for Android · 2.0.0-alpha.8

[터미널과 앱 설치, SSH, 파일, Compose, 실험실](STUDIO.md#한국어) · [Shells, SSH, files, apps, Compose and the ARM64 lab](STUDIO.md#english)

[English](#english) · [한국어](#한국어)

## 한국어

[24시간 서버 모드](#24시간-서버-모드)와 [배터리 시험](#24시간-배터리-시험)은 사용자가 직접 켤 수 있습니다.

**[JogakCloud Setup APK 다운로드](https://github.com/junegun/JogakCloud/releases/download/v2.0.0-alpha.8/JogakCloud-Setup-2.0.0-alpha.8-arm64.apk)** · [폰에서 설치하고 확인하기](../docs/Phone-Setup.md#한국어)

Android 10 이상 ARM64 폰에 **JogakCloud Setup**을 설치하세요. **다운로드 시작**을 누르면 설치에 필요한 파일을 받아 검증합니다. **JogakCloud 설치**를 누르고 Android에서 승인한 뒤 [시작하기](#시작하기)로 이동하세요. 컴퓨터나 USB 연결은 필요 없습니다.

직접 빌드한 앱은 서명 키가 달라 이 방식으로 업데이트할 수 없습니다. 기존 앱을 삭제하면 저장한 데이터가 사라집니다.

### 직접 빌드하기

개발자가 직접 서명하려면 소스를 내려받아 저장소 최상위 폴더에서 빌드하세요. 개발용 기기와 테스트 데이터를 권장합니다.

1. Python 3.10 이상, Go 1.26 이상, JDK 17, Android SDK 플랫폼 35와 빌드 도구 35.0.0, curl, clang, ld.lld, lld-link를 준비하세요. `JAVA_HOME`과 `ANDROID_HOME`을 설정하고 도구를 PATH에 추가합니다. macOS에서는 설치된 stable Rust의 링커도 탐색합니다.
2. 처음에는 네트워크로 이미지 레이어와 배포판, 패키지, Go 모듈을 내려받습니다. 빌드 스크립트는 `android/.local`에 로컬 서명 키와 암호 파일을 생성합니다. 업데이트에 필요하므로 별도로 안전하게 보관하고 공유하지 마세요.
3. 실행할 폰 한 대만 USB 디버깅을 승인한 상태에서 다음 명령을 사용합니다. 마지막 명령은 기기에 앱을 설치합니다. 다른 서명으로 설치된 앱은 별도 백업과 호환성 확인 없이 삭제하지 마세요.

```sh
python3 -B android/build.py
adb devices -l
adb install android/build/JogakCloud.apk
```

새 빌드의 패키지 이름은 `dev.jogak.cloud`입니다. 동일 키로 서명한 호환 버전 업데이트에는 `adb install -r android/build/JogakCloud.apk`를 사용할 수 있습니다. CLI 설치는 [저장소 안내](../README.ko.md)를 참고하세요. [외부 패키지 관련 고지](../THIRD_PARTY_NOTICES.md)를 확인하기 전까지는 빌드한 APK를 개인 시험용으로만 사용하세요.

### 설치 도우미 빌드

일반 설치는 [폰 설치 안내](../docs/Phone-Setup.md#한국어)를 따르세요. 도우미 자체를 수정하는 경우 위의 빌드 도구를 준비한 뒤 `python3 -B android/setup_build.py`를 실행합니다. 전체 앱과 도우미를 같은 키로 서명하고, 원본 캐시에서 APK를 재구성해 바이트 단위로 대조합니다. 공개용 키와 개인용 빌드 키를 분리하세요. [개발자용 세부 절차](#build-the-installer)

### Wi-Fi SSH와 파일 관리자

USB로 연결하고 `jogak key pair`를 한 번 실행하면 같은 사설 Wi-Fi에서 `jogak ssh --key`, `jogak files`, `jogak sftp`를 쓸 수 있습니다. [소유자 키 관리와 Windows Server 실행 준비](STUDIO.md#한국어)를 확인하세요.

### 시작하기

1. ARM64 Android 폰에서 서명된 JogakCloud APK를 설치한 뒤 앱 아이콘을 한 번 엽니다. 앱을 열면 폰에서 대시보드가 시작됩니다. 이 버전은 Galaxy Z Flip5, Android 15, 4 KiB 메모리 페이지 환경을 대상으로 합니다.
2. 상단의 **한국어** 또는 **EN**을 선택합니다. 원하는 서비스 옆의 **실행**을 누릅니다. SQL 서버는 처음 실행할 때 데이터베이스를 준비합니다.
3. 폰 하단의 **접속 정보**에서 주소와 로그인 정보를 확인합니다. 비밀번호는 앱에만 표시되며 웹 상태 API에 포함되지 않습니다. 기본 접속 범위는 폰 내부입니다.
4. 화면을 닫아도 포그라운드 서비스가 서버를 관리합니다. 개별 종료는 각 행의 **종료**, 대시보드까지 닫으려면 앱의 **모두 종료**를 누릅니다.

JogakCloud는 Android의 기존 Linux 커널에서 ARM64 서버 프로그램을 직접 실행합니다. 별도의 배포판이나 가상 머신을 설치하지 않습니다. 대시보드 상단에 폰의 Android 버전과 실제 커널 버전이 표시됩니다. 시험한 Z 플립5는 Android 15, Linux 5.15.153, ARM64입니다.

### 데이터와 연결

| 서비스 | 폰 내부 접속 주소 | 저장 방식 |
|---|---|---|
| nginx | http://127.0.0.1:18081 | 앱 전용 www 폴더의 시작 페이지를 보존합니다. |
| Redis | 127.0.0.1:16381 | AOF를 약 1초마다 동기화합니다. 정상 종료 시 RDB도 저장합니다. |
| PostgreSQL | 127.0.0.1:15433 | postgres DB, postgres 계정, 앱 전용 데이터 디렉터리, SCRAM 인증 |
| MySQL | 127.0.0.1:13308 | jogak DB, jogak 계정, 앱 전용 InnoDB 데이터, TLS 필수 |

기존 PC용 `jogak run`은 매번 임시 서비스를 띄웁니다. APK가 관리하는 서비스는 별개입니다. APK의 저장 경로는 앱 내부의 `files/services/<서비스>`이며 정상 종료와 같은 서명의 앱 업데이트 후 재사용합니다. 다른 앱의 DB를 가져오지 않습니다. **앱 삭제나 저장공간 초기화 시 데이터가 삭제됩니다.** 자동 백업은 꺼져 있습니다. 갑작스러운 전원 차단으로 마지막 쓰기가 손실될 수 있습니다.

폰 화면을 쓸 수 없고 이 컴퓨터의 USB 디버깅이 이미 승인돼 있다면 앱을 열어 둔 채 Mac에서 `jogak phone`을 실행하세요. 컴퓨터 브라우저로 대시보드만 연결됩니다. 주소에 포함된 임시 인증 문자열을 공유하지 마세요. 이 연결을 Ctrl+C로 닫아도 폰에서 실행 중인 서비스는 계속 동작합니다. `jogak dashboard`는 기존 컴퓨터용 임시 서비스 화면입니다.

### 집 Wi-Fi에서 다른 기기로 접속하기

**alpha.6부터** 다른 기기의 브라우저에서 폰의 HTTPS 주소를 열고 일회용 코드로 로그인할 수 있습니다. 조회만 필요하면 조회 코드를 발급하세요.

1. 신뢰할 수 있는 Wi-Fi에 폰을 연결하세요. 폰 또는 승인된 컴퓨터의 `jogak phone`에서 **대시보드 공유**를 누릅니다. **설정 → Wi-Fi 공유**에서도 열 수 있습니다.
2. HTTPS 포트는 기본 `18443`입니다. 사용 중이지 않은 1024~65535 포트를 지정할 수 있습니다. 앱 관리 포트 17861, 18222와 앱의 서비스 포트는 제외됩니다. **추가 사설망**을 비우고 **HTTPS로 대시보드 공유 → 켜기**를 선택하세요. 홈 화면에서 로그인 주소를 복사합니다.
3. **조회 코드 발급 → 코드 보기**를 누릅니다. 다른 기기에서 `https://폰의IP:18443/`처럼 표시된 주소를 열고, 브라우저의 자체 서명 인증서 SHA-256 지문이 폰 또는 USB 화면과 일치하는지 확인한 다음 8자리 코드를 입력하세요. 지문을 확인할 수 없다면 USB를 사용하세요. **제어 코드 발급**은 네 서비스의 시작과 종료까지 허용합니다. 두 권한 모두 터미널, 파일, 백업, 공유 설정에 접근할 수 없습니다.
4. 코드는 5분 동안 한 번만 유효합니다. 새 코드를 발급하거나 5회 틀리면 이전 코드가 무효가 됩니다. 기본 로그인은 같은 브라우저와 IP에서 최대 8시간 유지됩니다. 기억한 브라우저를 포함해 동시 로그인은 8개까지입니다.

**다른 사설망에서 접속** · 두 망 사이에 이미 라우팅이 되고 방화벽이 접속을 허용해야 합니다. 공유를 켜기 전 **추가 사설망**에 예를 들어 `192.168.2.25/32`로 한 기기만 또는 `192.168.2.0/24`로 한 망을 허용할 수 있습니다. 사설 IPv4 대역 하나만 지원합니다(`/16`~`/32`). 이 허용 범위는 HTTPS 코드 로그인에만 적용됩니다. 외부 인터넷 포트 포워딩은 하지 마세요.

**공유 종료** · Wi-Fi 연결이 끊기거나 앱 서비스가 재시작되거나 서비스 포트 공유를 바꾸면 일반 로그인이 종료되고 비공개 제어 링크가 바뀝니다. 기억한 브라우저는 유지됩니다. 대시보드만 끄면 이미 열린 서비스 포트와 SSH는 유지될 수 있습니다. **Wi-Fi 공유 모두 끄기**는 로컬 서비스를 유지한 채 모든 Wi-Fi 접속을 닫습니다. 일부 서비스는 평문으로 통신하므로 필요할 때만 공유하세요.

### 24시간 서버 모드

처음 앱을 열 때 **모드 켜기**를 누르거나 나중에 **접속 정보 → 24시간 서버 모드**에서 설정하세요. 소유자 대시보드의 **전원 설정**에서도 모드와 CPU 절전 방지를 켜고 끌 수 있습니다. Android의 절전 예외는 폰에서 직접 승인해야 합니다.

| 설정 | 사용 방법과 영향 |
|---|---|
| Android 배터리 최적화 예외 | 폰 앱에서 **배터리 최적화 예외 요청**을 누르고 Android에서 허용하면 대기 중 네트워크 제한을 줄일 수 있습니다. 확인 창 대신 목록이 열리면 JogakCloud를 선택하세요. |
| 삼성 자동 절전 예외 | **설정 → 배터리 → 백그라운드 앱 사용 제한 → 자동 절전 예외 앱 → +**에서 JogakCloud를 추가하세요. 일부 버전에서는 **디바이스 케어** 아래에 배터리 메뉴가 있습니다. |
| CPU 절전 방지 | 화면이 꺼져도 CPU가 동작하도록 요청합니다. 잠금은 90초 후 만료되며, 관리 대상 서비스가 시작·실행·종료 중일 때만 약 45초마다 갱신합니다. 배터리 소모와 발열이 크게 늘 수 있습니다. |

전원이 연결되지 않은 상태에서 배터리가 **10% 이하**가 되면 nginx, Redis, PostgreSQL, MySQL을 멈춥니다. 전원을 연결하면 실행 중이던 서비스만 다시 시작합니다. 서버 모드를 끄면 배터리 보호와 CPU 절전 방지가 해제되고 진행 중인 시험이 취소됩니다. 전원이 연결되지 않아도 일시 중지된 서비스가 재시작됩니다. Android에서 직접 변경한 설정은 유지됩니다.

전원을 분리한 뒤 10분 이상 지나고 배터리 잔량이 2%p 이상 줄면 현재 소모 속도로 **10%까지 남은 시간**을 추정합니다. 부하가 달라지면 예상 시간도 바뀝니다. 절전 예외를 허용해도 Android가 앱을 중단할 수 있습니다.

### 24시간 배터리 시험

1. 배터리를 10% 넘게 충전한 뒤 24시간 서버 모드를 켜세요. nginx, Redis, PostgreSQL, MySQL을 모두 시작하세요. [Compose로 네 서비스 준비하기](STUDIO.md#배터리-시험용-서비스-준비)
2. 소유자 대시보드에서 **전원 설정 → 24시간 배터리 시험 → 시험 준비**를 누르세요. 새 시험을 준비하면 이전 결과를 덮어씁니다.
3. USB 케이블을 뽑고 무선 충전기에서도 내린 뒤 화면을 끄세요. 폰이 전원 없이 비대화형 상태로 15초간 유지되면 첫 정상 측정부터 시간을 셉니다. 대시보드를 닫아도 기록은 계속됩니다. 진행 상황을 확인하려고 화면을 켜거나 전원을 다시 연결하면 시험이 중단됩니다.
4. 시험이 끝난 뒤 같은 화면에서 경과 시간, 측정 횟수, 최장 측정 간격, 배터리 변화와 중단 사유를 확인하세요. **시험 취소**는 서비스 실행을 유지한 채 시험만 끝냅니다.

폰에서 네 서비스 프로세스가 실행 중인지 확인하고, 약 1분마다 nginx의 `GET /health` 응답이 HTTP 200인지, Redis의 `PING` 응답이 `PONG`인지 확인합니다. 신뢰하는 Wi-Fi에서 대시보드나 SSH 자동 복구를 설정했다면 해당 접속 포트가 대기 중인지도 확인합니다. 복구가 켜진 포트만 검사하므로 시험 중에는 복구 설정을 유지하세요.

**통과 조건은 중단 없이 24시간을 채우는 것입니다.** 서비스나 응답 확인 실패, 공유 포트 중단, 배터리 10% 도달, 앱 재시작 또는 **120초를 넘는 측정 공백**이 발생하면 실패합니다. 이 시험만으로는 24시간 내내 다른 기기에서 접속할 수 있었는지, 실제 요청이 몰릴 때 어느 정도 처리하는지, 두 SQL 서버가 쿼리를 처리했는지 알 수 없습니다.

### 재부팅 후 자동 시작

폰이나 소유자 대시보드의 **설정 → 자동 복구**를 여세요. Wi-Fi 공유용 조회·제어 코드로는 설정을 바꿀 수 없습니다.

- **재부팅 후 자동 시작**은 새 설치에서 꺼져 있습니다. 켜면 재부팅 후 처음 잠금을 해제할 때 대시보드와 이전에 실행 중이던 서비스를 다시 시작합니다. 화면이 고장 났다면 재부팅 전에 잠금 해제 방법을 확보하세요.
- **앱 업데이트 후 자동 시작**은 JogakCloud를 업데이트했을 때 적용됩니다. alpha.7부터 재부팅 설정과 별도로 저장됩니다. 업데이트 직후 자동으로 시작하려면 업데이트 전에 이 옵션을 켜세요. 꺼져 있으면 업데이트 후 앱을 직접 여세요.
- **서비스 오류 시 자동 재시작**은 기본으로 켜져 있습니다. 앱이 실행되는 동안 서비스가 예기치 않게 종료되면 재시작을 시도합니다. 오류 감지 후 첫 대기 시간은 3.5초이며 이후 112초까지 두 배씩 늘고 다음부터는 5분입니다. 직접 중지한 서비스는 꺼진 채로 유지됩니다.

Android에서 강제 종료했다면 직접 앱을 다시 여세요. 절전·메모리·온도 제한 때문에 시작이 늦어지거나 실패할 수 있습니다. USB로 `jogak phone`을 열어 서비스 상태와 재시작 시도 횟수를 확인할 수 있습니다.

### 신뢰하는 Wi-Fi에서 대시보드 복구

**Wi-Fi 자동 복구는 기본으로 꺼져 있습니다.** 위치 권한을 거절해도 로컬 서버를 사용할 수 있습니다. 앱은 GPS 좌표를 수집하지 않습니다. Wi-Fi 식별용으로 네트워크 이름(SSID), 액세스 포인트 주소(BSSID), IPv4 서브넷을 조합한 지문만 폰에 저장합니다.

1. 신뢰하는 Wi-Fi에 연결하고 Android에서 위치를 켜세요. 폰 앱의 **접속 정보 → Wi-Fi 식별 권한**에서 먼저 앱 사용 중에 정확한 위치를 허용하세요. 이어서 **앱 설정 → 권한 → 위치 → 항상 허용**을 선택해 백그라운드에서도 공유기를 식별할 수 있게 하세요.
2. **설정 → 자동 복구 → 신뢰하는 Wi-Fi에서 대시보드 복구**를 켜세요. 승인 즉시 저장된 포트에서 HTTPS 대시보드가 열립니다. 다른 액세스 포인트로 옮기거나 지문을 확인할 수 없으면 복구를 보류합니다. 원래 Wi-Fi에 돌아오면 새 주소를 확인하세요. 추가 사설망과 개별 서비스 포트는 자동으로 복구하지 않습니다. [Wi-Fi SSH 자동 복구](STUDIO.md#wi-fi에서-소유자-키로-접속하기)는 키 등록 후 별도로 켭니다.
3. **개인 기기에서만** 첫 코드 로그인 시 **이 브라우저에서 30일간 로그인 유지**를 선택하세요. 신뢰한 Wi-Fi의 같은 서브넷에서만 기존 조회 또는 제어 권한을 최대 30일간 유지합니다. 브라우저 기기의 IP는 바뀌어도 됩니다. 폰 주소가 바뀌거나 쿠키가 사라지면 새 코드가 필요합니다. 추가 사설망에서는 이 옵션이 표시되지 않습니다.

**로그아웃**은 현재 브라우저의 권한을 없앱니다. **접속 권한 회수**는 공유를 유지하면서 모든 로그인과 미사용 코드를 취소하고 비공개 제어 링크를 바꿉니다. 연결이 끊겼을 때는 **기억한 브라우저 모두 삭제**를 사용하세요. 신뢰 Wi-Fi 삭제, 대시보드 공유 끄기, **모두 종료** 또는 실제 백업 복원 시 저장된 브라우저 권한과 대시보드·SSH 자동 복구도 해제됩니다. 열린 연결까지 모두 닫으려면 **Wi-Fi 공유 모두 끄기**를 누르세요.

### 암호화 백업과 복원

폰에서는 앱 하단의 **백업·복원**에서 **암호화 백업 만들기** 또는 **백업에서 복원하기**를 선택합니다. 파일 선택기에서 위치를 지정하고 12자 이상의 암호를 입력합니다. 저장 위치를 지정한 뒤 취소하거나 작업에 실패하면 빈 파일이나 불완전한 파일이 남을 수 있습니다. 성공 메시지와 검증 결과를 확인하세요.

Mac의 승인된 USB 연결로도 같은 파일을 사용할 수 있습니다. 실행 중인 앱과 0.6.0 이상의 CLI가 필요합니다. 새 파일명을 쓰세요.

```sh
jogak backup ./snapshot.jogak
jogak verify ./snapshot.jogak
```

- `verify`는 폰의 별도 임시 폴더에 시험 복원합니다. 실제 서버 데이터는 바뀌지 않습니다. 폰에 백업과 복원본을 함께 저장할 여유 공간이 필요합니다.
- 실제 복원은 `jogak restore ./snapshot.jogak`을 실행하고 `RESTORE`를 입력합니다. **네 서비스의 현재 데이터와 접속 비밀번호가 백업 내용으로 교체됩니다.** 먼저 최신 백업을 다른 이름으로 만든 뒤 호환되는 버전에서 본인의 신뢰할 수 있는 파일만 복원하세요.
- 백업과 실제 복원 중에는 JogakCloud 서버가 잠시 멈춥니다. 작업이 끝나면 직전에 실행 중이던 서버를 재시작합니다. 백업에는 웹 파일, Redis 저장 파일, 두 DB의 데이터와 서비스 접속 키가 포함됩니다. 공유 설정, 부팅 설정, SSH 키, 작업 폴더, 배포판, VM 디스크 및 다른 앱의 파일은 제외됩니다.
- 암호는 복구할 수 없습니다. `.jogak` 파일과 암호를 분리해 폰 밖에도 보관하세요. 파일은 AES-256-GCM으로 암호화하며 PBKDF2-HMAC-SHA256을 60만 회 사용합니다.

## English

[24-hour server mode](#24-hour-server-mode) and the [battery test](#24-hour-battery-test) are optional.

**[Download JogakCloud Setup APK](https://github.com/junegun/JogakCloud/releases/download/v2.0.0-alpha.8/JogakCloud-Setup-2.0.0-alpha.8-arm64.apk)** · [Phone setup and verification](../docs/Phone-Setup.md#english)

Install **JogakCloud Setup** on an ARM64 phone with Android 10 or newer. Tap **Start download** and wait for verification. Choose **Install JogakCloud**, confirm in Android and continue to [Getting started](#getting-started). No computer or USB connection is required.

Self-signed builds use a different key and cannot be updated through Setup. Uninstalling the existing app erases its data. Developers can [build and sign their own APK](#build). The [companion CLI](../README.md#try-redis-over-usb) is optional.

### Build the installer

Use the [phone instructions](../docs/Phone-Setup.md#english) for regular installs. Developers can use the [full build prerequisites](#build) and run the following from the checkout root.

```sh
python3 -B android/setup_build.py
```

This signs both apps with the local developer key and checks reconstruction using the cache. Add `--online-check` for a second pass with fresh upstream downloads. Pass `--signing-dir` with an existing private directory containing owner-only `device.jks` and `sign.pass` to select a separate signing identity. Keep this directory outside the repository and back it up privately. A lost key prevents compatible updates.

The installer is `android/build/JogakCloud-Setup.apk`. The much larger `android/build/JogakCloud.apk` is the reference for the byte comparison. Keep the reference APK, host input list, caches and keys private. The [package builder](setup_build.py) includes a SHA-256 pin for XZ for Java. The [map generator](phone_inputs.py) rejects unaccounted server, distro and catalog payloads. The installer checks each source before decoding, the final APK hash, package, version and signing certificate, and then requests Android's installation confirmation.

### Wi-Fi SSH and files

Run `jogak key pair` once over USB, then use `jogak ssh --key`, `jogak files` or `jogak sftp` on the same private Wi-Fi subnet. See the [owner key and Windows Server guide](STUDIO.md#english).

### Getting started

1. Install the signed APK and open JogakCloud once. The phone hosts the dashboard and all four services. This build targets ARM64, with a Galaxy Z Flip5 running Android 15 and 4 KiB memory pages as the test device.
2. Choose **EN** or **한국어**. Select **Start** for each service you want. The SQL servers initialize a fresh database on first launch.
3. Tap **Connections** on the phone to view local addresses and passwords. By default only clients on this phone can connect. The web status API never returns database passwords.
4. The foreground service manages the processes while the UI is in the background. Use the individual **Stop** controls or **Stop all** to close the dashboard too. Android can still stop processes due to power or memory constraints.

The app runs ARM64 server programs on Android's existing Linux kernel. You can find the exact version in the dashboard header. Our Galaxy Z Flip5 runs Android 15 with Linux 5.15.153. Installation requires no additional distribution or virtual machine.

| Service | On-device address | Storage |
|---|---|---|
| nginx | http://127.0.0.1:18081 | Retains the app-private www directory |
| Redis | 127.0.0.1:16381 | AOF, fsync every second, RDB at graceful shutdown |
| PostgreSQL | 127.0.0.1:15433 | PostgreSQL 16 cluster, user and database postgres, SCRAM |
| MySQL | 127.0.0.1:13308 | InnoDB, user and database jogak, TLS required |

The APK keeps data in its own `files/services/<name>` across normal restarts and compatible updates signed with the same key. It does not import other apps' data. **Uninstalling the APK or clearing app storage deletes this data.** Automatic Android backups are disabled. A sudden power loss can lose recent writes.

Optional USB access from a trusted computer with USB debugging authorized is available through `jogak phone`. This forwards only the app dashboard. Keep its private URL to yourself. Ctrl+C disconnects the viewer and leaves services on the phone. The existing Mac commands `jogak run` and `jogak dashboard` still manage disposable sessions.

### Connecting over Wi-Fi

**Starting with alpha.6**, open the phone’s HTTPS address in another browser and sign in with a one-time code. Choose a view code for monitoring.

1. Connect the phone to trusted Wi-Fi. Choose **Share dashboard** on the phone or in the authorized USB viewer (`jogak phone`). This opens **Settings → Wi-Fi sharing**.
2. Use the default HTTPS port `18443` or another free port from 1024 to 65535, excluding 17861, 18222 and the app’s service ports. Leave the extra network empty, enable **Share dashboard over HTTPS** and copy the address from the home screen.
3. Select **New view code → Show code**. On another device open the displayed URL, such as `https://PHONE_IP:18443/`. Compare the self-signed certificate's SHA-256 fingerprint with the value on the phone or the trusted USB viewer before entering the eight digits. Use USB if you cannot verify it. A **New control code** also grants start and stop access to the four services. Neither role grants terminal, file, backup or sharing access.
4. Codes expire after five minutes, one use, five errors or a replacement code. Ordinary sessions last up to eight hours in the same browser at its original IP address. The eight-session limit includes remembered browsers.

**Routed networks** · First check that routing and firewall rules already permit traffic. Before enabling sharing enter one extra private IPv4 range (`/16` through `/32`). Use `192.168.2.25/32` for a single device or `192.168.2.0/24` for a subnet. This permission is limited to HTTPS code sign-in. Avoid internet port forwarding.

**Stop sharing** · A Wi-Fi disconnect, app service restart or change to shared service ports ends ordinary sessions and rotates the private control link. Remembered browsers retain access. Turning off only the dashboard can leave existing service ports and SSH open. **Turn off all Wi-Fi sharing** closes all Wi-Fi access and leaves local services running. Some services can transmit plaintext. Share only what you need.

### 24-hour server mode

Tap **Enable mode** on first launch or revisit **Connections → 24-hour server mode** in the phone app. You can also switch the mode and CPU wake lock on or off from **Power settings** in the owner dashboard. Approve Android exemptions on the phone itself.

| Option | What to do and what changes |
|---|---|
| Android battery optimization exemption | Tap **Request battery exemption** in the phone app and approve the Android prompt to reduce network restrictions during idle periods. If a list opens, select JogakCloud. |
| Samsung auto-sleep | In **Settings → Battery → Background usage limits → Never sleeping apps → +**, add JogakCloud. On some versions, Battery is under **Device care**. |
| Keep CPU awake | Request CPU time while the screen is off. The partial wake lock expires after 90 seconds. JogakCloud renews it about every 45 seconds only while a managed service is starting, running or stopping. Battery drain and heat can increase significantly. |

At **10% or less** while unplugged, JogakCloud stops nginx, Redis, PostgreSQL and MySQL. Connecting power restarts only the services that were running. Disabling this mode turns off the safeguard and wake lock, cancels any active test and resumes paused services even on battery. Android settings you changed stay in effect.

Once the phone has run on battery for at least 10 minutes and the level has fallen by at least two percentage points, the dashboard estimates **time to the 10% cutoff** at the observed drain rate. A change in workload can change that estimate. Android can still stop the app even with an exemption.

### 24-hour battery test

1. Charge above 10%, enable 24-hour server mode and start nginx, Redis, PostgreSQL and MySQL. You can [prepare all four services with Compose](STUDIO.md#prepare-services-for-the-battery-test).
2. In the owner dashboard, choose **Power settings → 24-hour battery test → Prepare test**. Preparing a new test replaces the previous result.
3. Disconnect USB, remove the phone from any wireless charger and turn the screen off. After 15 seconds continuously unplugged and noninteractive, the first healthy sample starts the clock. Recording continues with the dashboard closed. Waking the screen to check progress or reconnecting power ends the test early.
4. After the test, return to the same panel for elapsed time, sample count, longest gap, battery levels and any failure reason. **Cancel test** ends the test and leaves services running.

JogakCloud checks that all four processes are running on the phone. About once a minute it checks for HTTP 200 from nginx `GET /health` and a `PONG` response to Redis `PING`. If you configured trusted Wi-Fi recovery for the dashboard or SSH, the test also checks the corresponding local listeners. Keep recovery settings unchanged during the test. Only listeners with recovery enabled are checked.

**A pass requires 24 uninterrupted hours.** A failed check, loss of a required listener, reaching the 10% cutoff, an app restart or a sampling gap **longer than 120 seconds** fails the run. These local samples cannot establish continuous access from another device, performance under active load or SQL query success.

### Restart after reboot

Open **Settings → Auto-recovery** on the phone or owner dashboard. Wi-Fi view and control codes cannot change these settings.

- **Restart after reboot** is off on new installs. Turn it on to resume the dashboard and previously running services after the first unlock. If the screen is broken, make sure you can unlock the phone before rebooting.
- **Restart after an app update** applies when Android updates JogakCloud. Since alpha.7 this setting is independent of the reboot preference. Enable it before updating for automatic startup. If it is off, open the app yourself after updating.
- **Restart failed services** is on by default. While JogakCloud is running, it retries services that exit unexpectedly. The delay after detection starts at 3.5 seconds, doubles through 112 seconds and then stays at five minutes. Services you stop manually stay off.

Reopen the app yourself after an Android force stop. Power, memory and thermal limits can delay or prevent startup. Check service status and restart attempts over USB with `jogak phone`.

### Restore the dashboard on trusted Wi-Fi

**Wi-Fi recovery is off by default.** Local services work if you decline location access. JogakCloud does not collect GPS coordinates. For Wi-Fi identification it stores only a fingerprint of the network name (SSID), access point address (BSSID) and IPv4 subnet on the phone.

1. Connect to trusted Wi-Fi and switch on Location in Android. On the phone tap **Connections → Wi-Fi identification**. First allow precise location while using the app. Then choose **App settings → Permissions → Location → Allow all the time** for background access.
2. Enable **Settings → Auto-recovery → Restore the dashboard on trusted Wi-Fi**. Approval opens HTTPS on the saved port immediately. Recovery pauses on a different access point or when identification is unavailable. Check the current address after reconnecting. Additional private networks and direct service ports stay out of recovery. [Restore Wi-Fi SSH](STUDIO.md#sign-in-over-wi-fi-with-an-owner-key) separately after pairing a key.
3. **On a personal device only**, select **Stay signed in for 30 days** at code sign-in. The browser keeps the original view or control role for up to 30 days on the trusted Wi-Fi subnet, even if the client IP changes. A different phone address or a lost cookie requires a new code. Routed clients do not get this option.

**Sign out** removes access for this browser. **Revoke access** ends all sessions, cancels unused codes and rotates the private control link while keeping sharing active. When disconnected, use **Forget all browsers**. Forgetting trusted Wi-Fi, disabling dashboard sharing, using **Stop all** or performing a live restore clears remembered browsers and cancels both HTTPS and SSH recovery. Choose **Turn off all Wi-Fi sharing** to close current connections too.

### Backup and restore

Tap **Backup** in the bottom bar of the Android app. Select **Create encrypted backup** or **Restore from backup**, choose a file and enter a passphrase of at least 12 characters. Cancelling after choosing a destination or an interrupted transfer can leave an empty or incomplete file. Check for success and verify before relying on it.

With an authorized USB computer, an open Android app and CLI 0.6.0 or later, choose a fresh destination and run the following commands.

```sh
jogak backup ./snapshot.jogak
jogak verify ./snapshot.jogak
```

- Verification restores into a temporary directory on the phone and leaves the running data intact. Leave enough room for the archive and the extracted files.
- To replace the live data, run `jogak restore ./snapshot.jogak` and type `RESTORE`. **This replaces the data and credentials of all four services.** Back up the current state under a different name first. Restore only your own trusted files with compatible engine versions.
- Backup and live restore pause the app's servers and restart the previously running ones. The archive contains website files, Redis persistence files, both database clusters and service keys. It excludes SSH keys, the workspace, Linux distributions, VM disks, other apps, startup preferences and Wi-Fi settings.
- The archive uses AES-256-GCM and PBKDF2-HMAC-SHA256 with 600,000 iterations. Keep an off-device copy and store the passphrase separately. Lost passphrases cannot be recovered.

### Build

Start with a checkout of the source release. The first build needs internet access to retrieve pinned packages, image layers and Go modules. Run from the repository root and use a dedicated development phone. You do not need a phone to build the APK.

From the repository root, use Python 3.10+, Go 1.26+, JDK 17, Android SDK platform and build tools 35.0.0, curl, clang, ld.lld and lld-link. Set JAVA_HOME and ANDROID_HOME for your system. The build also searches for the linkers bundled with stable Rust on macOS. Go compiles a small SSH server and PTY bridge for Android. The Windows ARM64 cross-target in clang compiles the freestanding EFI test.

```sh
python3 -B android/build.py
```

To install your build on one authorized phone, check the device list and run the install command.

```sh
adb devices -l
adb install android/build/JogakCloud.apk
```

For compatible updates signed with the same local key, use `adb install -r android/build/JogakCloud.apk`. A build signed by another key will not update the existing app. Uninstalling it erases its private data.

The build downloads digest-verified official ARM64 image layers when needed and packages executables in the signed APK's native library directory. The APK needs no Docker daemon, Mac, Termux installation or root. The output is `android/build/JogakCloud.apk`. Back up the private local signing material in `android/.local` securely for updates. Never commit or distribute it. Use `--test` for a private debuggable development build only. Use `--reuse-runtime` only for UI work when the runtime inputs have not changed.

Android-specific startup and data files are in `src/dev/jogak/cloud`. Services share one app UID and do not provide Docker-style isolation. Avoid production data and untrusted input. Before any public redistribution, review all upstream binary licenses and corresponding source obligations for this exact build.

### Device checks

**2026-12-22 · alpha.8 public build** · The host ran Setup’s assembler against 99 fresh downloads. The resulting APK matched the signed reference byte for byte. On an Android 15 ARM64 emulator, we installed the signed APKs over alpha.7 via ADB and verified both installed hashes. A workspace file survived with automatic restart on and off. With only reboot recovery enabled, we opened the app manually after updating. With update recovery enabled, nginx resumed without opening the app.

Simulating a drop to 10% on battery stopped all four services and released the CPU wake lock. Restoring power brought all four back. The Ubuntu 24.04.5 ARM64 shell and the QEMU ARM64 UEFI probe both ran. A separate Galaxy Z Flip5 developer build recorded seven samples over 5 min 36 s on battery with the screen off. Waking the screen ended that test. This short run cannot establish 24-hour endurance.

**2026-12-22 · alpha.8 공개판** · 컴퓨터에서 설치 도우미의 조립 코드를 실행해 원본 99개를 새로 내려받았습니다. 조립한 APK는 서명된 기준 파일과 바이트 단위로 일치했습니다. Android 15 ARM64 에뮬레이터에서 ADB로 두 앱을 alpha.7에서 업데이트하고 설치된 파일의 해시를 확인했습니다. 재부팅 자동 시작만 켠 경우에는 업데이트 후 앱을 직접 열었습니다. 앱 업데이트 후 자동 시작도 켠 경우에는 nginx가 자동으로 복구됐습니다. 두 경우 모두 작업 폴더의 파일이 유지됐습니다.

에뮬레이터에서 배터리 잔량을 10%로 설정하자 네 서비스가 중지되고 CPU 절전 방지가 해제됐습니다. 외부 전원을 복원하자 네 서비스가 모두 재시작됐습니다. Ubuntu 24.04.5 ARM64 셸 실행과 QEMU ARM64 UEFI 부팅도 확인했습니다. 별도 개발판을 설치한 Galaxy Z Flip5에서는 전원을 빼고 화면을 끈 상태에서 5분 36초 동안 7회 측정했습니다. 화면이 켜지면서 시험이 종료돼 24시간 지속 여부는 확인하지 못했습니다.

**2026-12-17 · alpha.7 public installer** · On an Android 15 ARM64 emulator, we updated the public alpha.6 Setup and used it to download 99 inputs for alpha.7. The system installer updated the existing server app. Its SHA-256 matched the signed reference. The workspace file survived, nginx resumed automatically, and the three previously stopped services stayed off. After starting those services, we rebooted the emulator. All four resumed without opening the app and the file still matched. Wi-Fi sharing remained off.

**2026-12-17 · alpha.7 공개 설치 도우미** · Android 15 ARM64 에뮬레이터에서 공개 alpha.6 설치 도우미를 업데이트하고 원본 99개를 내려받았습니다. Android 설치 창에서 기존 서버 앱을 업데이트한 뒤 설치된 APK의 SHA-256이 서명된 원본과 일치했습니다. 작업 폴더 파일이 유지됐고 nginx가 자동으로 시작됐습니다. 중지 상태가 유지된 나머지 세 서비스를 켠 뒤 에뮬레이터를 재부팅했습니다. 앱을 열지 않아도 서비스 4개가 모두 다시 실행됐고 파일 내용도 같았습니다. Wi-Fi 공유는 계속 꺼져 있었습니다.

**2026-12-17 · alpha.7 development build** · A Galaxy Z Flip5 on Android 15 received a same-key update from alpha.6 after a verified encrypted backup. JogakCloud started automatically on package replacement. The four services were stopped for the file comparison. Hashes matched for all readable files in the workspace, three distributions and four service directories. Three restricted entries were compared by metadata only. The four services were then started for the reboot test.

After a clean service stop that retained the desired running set, the phone rebooted once on USB power without a PIN or a manual app launch. The saved viewer cookie worked over certificate-pinned Wi-Fi HTTPS about 90 seconds after the reboot request. Within 94 seconds the boot receiver had restored all four services and existing-key SSH. nginx health, Redis PING and authenticated PostgreSQL and MySQL `SELECT 1` checks passed. Logging out prevented reuse of the saved cookie. Additional networks and service ports stayed closed. On an ARM64 emulator we also checked service recovery after an update, Wi-Fi loss and reconnection, nginx process exit and manual stop. This run did not simulate a power cut, a system upgrade, a PIN-protected boot or 30 days of elapsed time.

**2026-12-17 · alpha.7 개발판** · Android 15가 설치된 Z 플립5에서 암호화 백업을 검증한 후 기존 키로 서명한 alpha.7을 alpha.6 위에 설치했습니다. 앱 교체 직후 JogakCloud가 자동으로 시작됐습니다. 파일 비교 중에는 서버 4개를 중지했습니다. 작업 폴더와 배포판 3개, 서비스 4개의 디렉터리에서 읽을 수 있는 파일은 해시가 일치했습니다. 읽기가 제한된 3개 항목은 메타데이터만 대조했습니다. 비교 후 서버 4개를 다시 실행했습니다.

실행할 서비스 목록을 유지한 채 정상 종료한 뒤 USB 전원으로 폰을 한 번 재부팅했습니다. 잠금 PIN이 없는 상태에서 앱을 직접 열지 않았습니다. 재부팅 요청 약 90초 후 기존 조회용 쿠키로 Wi-Fi HTTPS 응답을 받았고 인증서를 대조했습니다. 94초 안에 부팅 이벤트로 서버 4개와 기존 키 SSH까지 복구됐습니다. nginx 상태 확인, Redis PING, PostgreSQL과 MySQL의 인증 후 `SELECT 1`을 통과했습니다. 로그아웃한 쿠키의 재사용은 차단됐습니다. 추가 사설망이나 서비스 포트는 열리지 않았습니다. ARM64 에뮬레이터에서는 앱 업데이트 후 서비스 복구, Wi-Fi 단절과 재연결, nginx 프로세스 종료와 수동 중지를 확인했습니다. 갑작스러운 전원 차단, OS 업그레이드, PIN이 있는 기기의 부팅과 실제 30일 경과는 이번 시험에 포함하지 않았습니다.

**2026-12-17 · alpha.6** · On an Android 15 ARM64 emulator with 4 KiB pages, Setup downloaded 99 inputs and updated the public alpha.5 app through the Android installer. The installed APK matched the reference SHA-256. A workspace file survived the update. Sharing stayed off. All four services ran together with nginx HTTP 200, Redis PONG and TCP connections to PostgreSQL and MySQL.

**2026-12-17 · alpha.6** · Android 15 ARM64 에뮬레이터(4 KiB 페이지)에서 설치 도우미가 원본 99개를 내려받고 Android 설치 창을 통해 공개 alpha.5를 업데이트했습니다. 설치된 APK의 SHA-256이 빌드 원본과 일치했습니다. 작업 폴더의 테스트 파일이 보존됐고 공유는 꺼진 상태를 유지했습니다. 네 서비스를 동시에 실행해 nginx HTTP 200, Redis PONG, PostgreSQL과 MySQL의 TCP 연결을 확인했습니다.

**2026-12-17 · Wi-Fi dashboard preview** · A privately signed build on a Galaxy Z Flip5 running Android 15 served the HTTPS dashboard to a Mac on the same Wi-Fi. Checks covered certificate matching, both access levels, code reuse rejection, logout and revocation. Chromium showed all four services running. The additional subnet rules passed host tests. A routed second network remains untested.

**2026-12-17 · Wi-Fi 대시보드 시험판** · 개인 키로 서명한 시험판을 Android 15가 설치된 Z 플립5에서 실행했습니다. 같은 Wi-Fi의 Mac에서 인증서 지문 대조, 조회·제어 권한, 코드 재사용 차단, 로그아웃과 접속 권한 회수를 확인했습니다. Chromium에 네 서비스 모두 실행 중으로 표시됐습니다. 추가 사설망 허용 규칙은 개발 컴퓨터에서 테스트했으며 두 망 사이의 실제 접속은 확인하지 않았습니다.

**2026-12-17 · alpha.5** · The signed Setup APK ran on a clean Android 15 ARM64 emulator with 4 KiB pages. Setup fetched 99 upstream inputs and opened the system installer. The installed APK matched the reference SHA-256. All four services ran together. The nginx health check returned HTTP 200 and the authenticated Redis check returned PONG. PostgreSQL and MySQL passed TCP checks. This run used the emulator only.

**2026-12-17 · alpha.5** · Android 15 ARM64 가상 기기에서 한국어 설치 도우미로 원본 99개를 내려받고 Android 설치 창에서 전체 앱을 설치했습니다. 설치된 APK의 SHA-256이 원본과 일치했습니다. 네 서비스가 동시에 실행되는 상태에서 nginx HTTP 200, Redis PONG, PostgreSQL과 MySQL의 TCP 연결을 확인했습니다. 이 시험은 가상 기기에서만 진행했습니다.

**2026-12-16** · Physical device results below are from earlier private builds. The alpha.4 APK was built and checked on the host using cached runtime packages. The alpha.4 MCP status check used the existing alpha.2 phone app. The update check kept identical Linux distribution inputs. Export important files before changing distribution versions. The app does not migrate existing distribution trees to new sets of packaged ELF files.

아래 실기기 기록은 이전 비공개 버전의 결과입니다. alpha.4 APK는 개발 컴퓨터에서 캐시한 런타임으로 빌드하고 검사했습니다. alpha.4 MCP 상태 조회에는 폰에 설치된 기존 alpha.2 앱을 사용했습니다. 기존 Linux 이미지와 같은 버전으로 업데이트했을 때만 유지 여부를 확인했습니다. 배포판 버전을 변경하기 전에 작업 파일을 따로 보관하세요. 기존 설치의 실행 파일 연결을 새 버전으로 자동 변환하지 않습니다.

- 2.0.0-alpha.2 · Galaxy Z Flip5, Android 15. The saved Ed25519 key survived an APK update. Wi-Fi SSH reached Android, Ubuntu, Debian and Alpine. Both SFTP and the browser file manager transferred and retrieved binary files byte for byte. QEMU initialized a paused x86-64 PC with no guest media. Windows Server and Notepad remain untested.
- 2.0.0-alpha.1 · Galaxy Z Flip5, Android 15, Linux 5.15.153. Ubuntu 24.04.5 LTS, Debian 12 and Alpine 3.22.8 opened through key-paired USB SSH. Python 3.12.16, Node.js 24.24.0 and OpenJDK 17.0.19 each ran a program in the Android shell. Linux environments survived an APK update.
- QEMU 11.1.4 booted bundled EDK II firmware and an ARM64 EFI application using software emulation in 6.378 seconds on the final build. The VM had one virtual CPU, 192 MiB of guest memory, no network and a read-only disk. Success requires the firmware to run the test program and print its marker. This does not measure Windows performance or demonstrate Windows compatibility.
- USB 웹 터미널의 Android와 Ubuntu에서 대화형 세션과 Ctrl+C를 확인했습니다. 작업 폴더에서 한글 파일 생성·조회·수정·이름 변경·삭제와 경로 이탈 차단을 시험했습니다. alpha.1의 웹 관리 기능은 폰과 USB에서만 열 수 있습니다. 고장 난 폰 화면 대신 Mac에서 시험했습니다.

- 0.6.0 on the Z Flip5 served the HTTPS dashboard and nginx to a Mac on Wi-Fi. The client verified the certificate fingerprint. Remote startup, sharing and backup changes were rejected. Database ports stayed private. Android registered the boot receiver and granted its permission. The device blocked a simulated boot broadcast from ADB. No physical reboot was performed.
- The USB test created a roughly 149 MB encrypted archive, restored it into a disposable directory and rejected an incorrect password. No active database was replaced. The test file was discarded. The Android file picker and a live in-place restore remain untested on this device.
- 0.6.0에서 같은 Wi-Fi의 Mac으로 HTTPS 대시보드와 nginx 접속을 확인했습니다. DB 포트는 공유하지 않았습니다. 부팅 권한과 수신기 등록은 확인했지만 모의 부팅 신호는 Android가 차단했습니다. USB에서 약 149 MB를 암호화 백업하고 별도 폴더에 시험 복원했습니다. 잘못된 암호를 거부했고 임시 파일은 정리했습니다. 폰 파일 선택기와 현재 데이터를 덮어쓰는 복원은 실기기에서 시험하지 않았습니다.

- Galaxy Z Flip5 SM-F731N, Android 15, API 35. The standalone app ran four servers under its own Android UID. After the viewer and service USB forwards were removed, all four continued running. The physical cable was left in place for an unrelated active workload. No overnight, reboot or forced power-loss test was performed.
- nginx returned HTTP 200. Redis, PostgreSQL and Oracle MySQL returned the same test value after a full app update and cold start. Test rows, tables and keys were removed. A final non-debuggable, signed build was installed over the same data and all four servers started again.
- Korean and English views were checked via the phone-hosted dashboard in a browser. The phone display was unavailable for a visual check of the native activity.
- 앱의 서버 네 개는 Mac의 JogakCloud용 USB 포트를 닫은 뒤에도 같은 폰 앱 UID로 실행됐습니다. 물리적 케이블 분리, 재부팅, 장시간 절전과 갑작스러운 전원 차단은 시험하지 않았습니다. 서버 동작과 두 언어의 화면은 폰에서 제공한 웹 대시보드로 확인했습니다.
- 이번 검증에 사용한 데이터는 앱 업데이트와 재시작 뒤에도 유지됐고, 테스트 키와 테이블만 삭제했습니다. 서명된 최종 APK로 교체한 뒤에도 네 서버의 동시 기동을 확인했습니다.

### Binary inputs

The distribution image digests are in `distro_runtime.py`. The build uses Termux's Android binaries for PRoot, Node.js and QEMU. Alpine Linux supplies Python, OpenJDK and ARM firmware. Exact package versions and hashes are recorded in `*.lock.json`. The build checks digests before packaging. SSH dependencies and their licenses are in `ssh/`. A first build needs access to the upstream archives and the Go module registry. See the [binary release checklist](../THIRD_PARTY_NOTICES.md).

The build includes selected files from official ARM64 images. The pinned manifest identifiers are defined in `jogak/nginx.py`, `jogak/service.py`, `jogak/postgres.py`, and `jogak/mysql.py`. The Android PostgreSQL build adds a small compatibility library and an in-package native launcher. The Oracle MySQL build substitutes the matching loader, libc and libm from the [Termux glibc build](https://github.com/termux/glibc-packages/tree/main/gpkg/glibc). The package digest is pinned in `android/mysql_runtime.py`. No Termux app is required. The complete APK is assembled for personal use. The source ZIP contains JogakCloud code and build recipes. The upstream projects host their own sources.
