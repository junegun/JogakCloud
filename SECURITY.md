# Security and data boundaries

[한국어](#한국어) · [App guide](android/README.md#english) · [Owner keys](android/STUDIO.md#english)

JogakCloud is an experimental development tool. Use a dedicated device, trusted inputs and disposable test data. No version has a production support or security update guarantee. Fixes target the latest source revision.

| Entry point | Access and limits |
|---|---|
| `jogak run`, `jogak dashboard` | Runs selected programs with ADB shell privileges. A digest checks bytes against a pin. It cannot make untrusted software safe. Stopping a temporary service deletes its data. |
| Phone app, USB dashboard and owner SSH tunnel | Shells, tools and servers share one app identity. A shell can read and alter databases, credentials and application files. PRoot and workspace restrictions do not isolate a shell user. Treat a private URL like a password. |
| Wi-Fi SSH on TCP 18222 | Pair one Ed25519 key on a trusted computer over authorized USB. The host key is pinned there. The CLI creates an unencrypted private key restricted to your OS account. Anyone with the key on the allowed network can use the owner dashboard, shell and SFTP. |
| [Local MCP](docs/AI.md#english) | Setup guides and host checks by default. With `--device`, the client can check USB readiness and read the app's reported service states. Status uses a temporary loopback forward. Only trust clients that may receive these results. Keep generated configuration paths private. |
| Optional LAN sharing | Development builds offer read-only or service control codes on the HTTPS root URL. An optional routed IPv4 range applies only to code sign-in. The private control link still grants service control to anyone who can use it on the local subnet. Verify the certificate fingerprint over a trusted channel. Direct service ports have separate controls and may carry plaintext. Avoid public Wi-Fi, router port forwarding and internet exposure. |

Keep USB debugging limited to trusted computers. Keep `~/.config/jogak/keys`, `~/.cache/jogak`, `android/.local`, backup files and console URLs private. Commit no signing material. Losing the APK signing key prevents compatible updates signed with that identity.

If a key is lost, revoke it on the phone or via `jogak key revoke` over trusted USB. This leaves the computer's key files intact. `jogak key off` stops access while retaining the registration. Disable all Wi-Fi sharing if a link leaks. Treat exposed database credentials and backups as compromised. Verification of a backup uses separate storage. A live restore overwrites active service data. Back up the workspace and distribution files separately.

## Reporting

Use **Security → Report a vulnerability** when private reporting is available on GitHub. [GitHub's reporting guide](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately) explains the process. If the button is unavailable, open a public issue asking only for a private contact channel. Keep sensitive details private until a channel is available. Include version, environment, affected feature and impact in the private report. Remove keys, tokens, personal data, full URLs and device identifiers.

## 한국어

개발용 기기에서 신뢰하는 코드와 테스트 데이터만 사용하세요. 최신 소스 위주로 수정하며 운영 환경 지원이나 보안 업데이트 기간을 보장하지 않습니다.

- [로컬 MCP](docs/AI.md#한국어)는 기본적으로 설치 안내와 컴퓨터 진단을 제공합니다. `--device`를 추가하면 USB 준비 상태와 앱 서비스 상태를 조회할 수 있습니다. 상태 확인 중에만 임시 로컬 포트를 사용합니다. 신뢰하는 클라이언트에서만 사용하고 설정 파일의 개인 경로는 공개하지 마세요.
- USB 임시 실행은 ADB 셸 권한을 사용합니다. 이미지 해시가 맞더라도 실행할 코드를 신뢰할 수 있는지 별도로 확인하세요.
- 서버와 터미널은 앱 권한을 공유합니다. SSH 소유자 키는 셸과 전체 대시보드 접근 권한을 줍니다. SFTP의 폴더 제한이나 PRoot로 셸 사용자를 격리할 수 없습니다.
- TCP 18222의 Wi-Fi SSH와 일반 HTTPS 공유는 별도 기능입니다. 개발판의 기본 HTTPS 주소에서는 일회용 코드로 조회 또는 서비스 제어 권한을 부여합니다. 추가 사설망은 코드 로그인에만 적용됩니다. 같은 서브넷의 비공개 제어 링크 소유자도 서비스 시작과 종료가 가능합니다. 개별 서비스 포트에는 HTTPS가 적용되지 않습니다. 사설망에서만 사용하고 공유기에서 외부로 포트를 열지 마세요.
- 기본 개인키는 컴퓨터에 암호문구 없이 저장됩니다. 키가 유출되면 폰 또는 신뢰하는 USB에서 `jogak key revoke`로 등록을 해제하세요. `jogak key off`는 등록을 유지하면서 연결을 끕니다. 키·서명 파일·접속 URL·백업·로그를 게시하지 마세요.
- 보안 문제는 GitHub의 **Security → Report a vulnerability**로 제보하세요. 버튼이 없으면 내용은 공개하지 말고 비공개 연락 수단만 요청하세요.
