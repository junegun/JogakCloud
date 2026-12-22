# Security and data boundaries

[한국어](#한국어) · [App guide](android/README.md#english) · [Owner keys](android/STUDIO.md#english)

JogakCloud is an experimental development tool. Use a dedicated device, trusted inputs and disposable test data. No version has a production support or security update guarantee. Fixes target the latest source revision.

| Entry point | Access and limits |
|---|---|
| `jogak run`, `jogak dashboard` | Runs selected programs with ADB shell privileges. A digest checks bytes against a pin. It cannot make untrusted software safe. Stopping a temporary service deletes its data. |
| Phone app, USB dashboard and owner SSH tunnel | Shells, tools and servers share one app identity. A shell can read and alter databases, credentials and application files. PRoot and workspace restrictions do not isolate a shell user. Treat a private URL like a password. |
| Wi-Fi SSH on TCP 18222 | Pair one Ed25519 key on a trusted computer over authorized USB. The host key is pinned there. The CLI creates an unencrypted private key restricted to your OS account. Anyone with the key on the allowed network can use the owner dashboard, shell and SFTP. |
| [Local MCP](docs/AI.md#english) | Setup guides and host checks by default. With `--device`, the client can check USB readiness and read the app's reported service states. Status uses a temporary loopback forward. Only trust clients that may receive these results. Keep generated configuration paths private. |
| Optional LAN sharing | The HTTPS dashboard accepts one-time codes for read-only access or service control. An optional routed IPv4 range applies only to code sign-in. The private control link still grants service control to anyone who can use it on the local subnet. Verify the certificate fingerprint over a trusted channel. Direct service ports have separate controls and may carry plaintext. Avoid public Wi-Fi, router port forwarding and internet exposure. |

Keep USB debugging limited to trusted computers. Keep `~/.config/jogak/keys`, `~/.cache/jogak`, `android/.local`, backup files and console URLs private. Commit no signing material. Losing the APK signing key prevents compatible updates signed with that identity.

If a key is lost, revoke it on the phone or via `jogak key revoke` over trusted USB. This leaves the computer's key files intact. `jogak key off` stops access while retaining the registration. Disable all Wi-Fi sharing if a link leaks. Treat exposed database credentials and backups as compromised. Verification of a backup uses separate storage. A live restore overwrites active service data. Back up the workspace and distribution files separately.

## Optional recovery and power settings

- [24-hour server mode](android/README.md#24-hour-server-mode) can resume paused services when you reconnect power. Only the owner can change power settings or start a battery test. Android battery exemptions require approval on the phone. Disabling the mode leaves Android exemptions in place.
- [Dashboard recovery](android/README.md#restore-the-dashboard-on-trusted-wi-fi) and [owner SSH recovery](android/STUDIO.md#sign-in-over-wi-fi-with-an-owner-key) require separate approval. Either can open a listener immediately. Recovery excludes extra routed networks and direct service ports. Switching access points, losing permission or losing the Wi-Fi match suspends recovery.
- Only enable precise and background location if you want Wi-Fi recognition while the app is in the background. Android Location must be on. The app keeps a local fingerprint of the SSID, BSSID and IPv4 subnet for network matching. It collects no GPS coordinates. Network identifiers can be imitated. Verify the HTTPS fingerprint on the phone or over trusted USB and protect the pinned SSH key.
- A remembered browser holds a bearer cookie for up to 30 days (`Secure`, `HttpOnly`, `SameSite=Strict`). The phone stores a token hash bound to the trusted network, issue time and role. Anyone using that browser on the trusted subnet can exercise the same role. Use a view code whenever possible. Avoid remembering shared devices.
- **Sign out** removes the current login. **Revoke access** clears codes and browser sessions, including remembered ones, and rotates the private link. **Forget all browsers** works while dashboard sharing is offline. **Turn off all Wi-Fi sharing** closes listeners, forgets Wi-Fi and browser grants and cancels both network recovery options. Revoke a compromised SSH key separately.

## Reporting

Use **Security → Report a vulnerability** when private reporting is available on GitHub. [GitHub's reporting guide](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately) explains the process. If the button is unavailable, open a public issue asking only for a private contact channel. Keep sensitive details private until a channel is available. Include version, environment, affected feature and impact in the private report. Remove keys, tokens, personal data, full URLs and device identifiers.

## 한국어

개발용 기기에서 신뢰하는 코드와 테스트 데이터만 사용하세요. 최신 소스 위주로 수정하며 운영 환경 지원이나 보안 업데이트 기간을 보장하지 않습니다.

- [로컬 MCP](docs/AI.md#한국어)는 기본적으로 설치 안내와 컴퓨터 진단을 제공합니다. `--device`를 추가하면 USB 준비 상태와 앱 서비스 상태를 조회할 수 있습니다. 상태 확인 중에만 임시 로컬 포트를 사용합니다. 신뢰하는 클라이언트에서만 사용하고 설정 파일의 개인 경로는 공개하지 마세요.
- USB 임시 실행은 ADB 셸 권한을 사용합니다. 이미지 해시가 맞더라도 실행할 코드를 신뢰할 수 있는지 별도로 확인하세요.
- 서버와 터미널은 앱 권한을 공유합니다. SSH 소유자 키는 셸과 전체 대시보드 접근 권한을 줍니다. SFTP의 폴더 제한이나 PRoot로 셸 사용자를 격리할 수 없습니다.
- TCP 18222의 Wi-Fi SSH와 일반 HTTPS 공유는 별도 기능입니다. HTTPS 대시보드에서는 일회용 코드로 조회 또는 서비스 제어 권한을 부여합니다. 추가 사설망은 코드 로그인에만 적용됩니다. 같은 서브넷의 비공개 제어 링크 소유자도 서비스 시작과 종료가 가능합니다. 개별 서비스 포트에는 HTTPS가 적용되지 않습니다. 사설망에서만 사용하고 공유기에서 외부로 포트를 열지 마세요.
- 기본 개인키는 컴퓨터에 암호문구 없이 저장됩니다. 키가 유출되면 폰 또는 신뢰하는 USB에서 `jogak key revoke`로 등록을 해제하세요. `jogak key off`는 등록을 유지하면서 연결을 끕니다. 키·서명 파일·접속 URL·백업·로그를 게시하지 마세요.
- [24시간 서버 모드](android/README.md#24시간-서버-모드)에서 전원을 다시 연결하면 배터리 보호를 위해 멈춘 서비스가 다시 시작될 수 있습니다. 전원 설정 변경과 배터리 시험 시작은 소유자만 할 수 있습니다. Android 배터리 최적화 예외는 폰에서 직접 승인해야 하며 모드를 꺼도 유지됩니다.
- [대시보드 복구](android/README.md#신뢰하는-wi-fi에서-대시보드-복구)와 [소유자 SSH 복구](android/STUDIO.md#wi-fi에서-소유자-키로-접속하기)를 각각 승인하면 포트가 바로 열릴 수 있습니다. 추가 사설망과 서비스 포트는 자동 복구에서 제외됩니다. 액세스 포인트가 바뀌거나 네트워크 식별 권한을 잃거나 지문이 다르면 복구를 보류합니다.
- 백그라운드에서도 Wi-Fi 식별이 필요할 때만 Android에서 위치를 켜고 정확한 위치와 백그라운드 위치를 허용하세요. 앱은 Wi-Fi 식별용으로 SSID·BSSID·IPv4 서브넷을 조합한 지문만 폰에 저장하며 GPS 좌표는 수집하지 않습니다. 네트워크 식별자는 위조될 수 있으므로 폰 또는 승인된 USB에서 HTTPS 인증서 지문을 대조하고 SSH 키를 보호하세요.
- 기억한 브라우저는 최대 30일간 인증 쿠키(`Secure`, `HttpOnly`, `SameSite=Strict`)를 보관합니다. 폰은 신뢰한 네트워크와 발급 시각, 권한에 연결된 토큰 해시를 저장합니다. 같은 서브넷에서 해당 브라우저를 쓰는 사람은 같은 권한을 행사할 수 있습니다. 가능하면 조회 코드를 쓰고 공용 기기에서는 로그인 유지를 선택하지 마세요.
- **로그아웃**은 현재 로그인만 종료합니다. **접속 권한 회수**는 모든 코드와 기억한 브라우저를 포함한 로그인을 취소하고 비공개 링크를 교체합니다. 공유가 끊겼다면 **기억한 브라우저 모두 삭제**를 사용하세요. **Wi-Fi 공유 모두 끄기**는 모든 Wi-Fi 접속을 닫고 신뢰한 네트워크와 기억한 브라우저를 지우며 대시보드·SSH 자동 복구를 해제합니다. 유출된 SSH 키는 따로 해제하세요.
- 보안 문제는 GitHub의 **Security → Report a vulnerability**로 제보하세요. 버튼이 없으면 내용은 공개하지 말고 비공개 연락 수단만 요청하세요.
