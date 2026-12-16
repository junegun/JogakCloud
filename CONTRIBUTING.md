# Contributing to JogakCloud

[한국어](#한국어) · [Security](SECURITY.md) · [Technical comparison](COMPARISON.md#english)

Use source changes and test fixtures in pull requests. Omit compiled binaries, credentials, personal logs, backup data and live device screenshots. Report security issues [privately](SECURITY.md#reporting). For ordinary bugs, include the CLI and app versions, mode, phone model, Android version, host toolchain and a short reproduction using synthetic data.

## Local checks

Run in a standalone checkout with Python 3.10+, Node.js and Bash. The unit suite uses local fixtures and loopback. It needs neither a phone nor registry access. Missing Node.js skips browser logic tests. The source checker reads the **Git index**, so stage intended changes before using it. Its path and pattern checks supplement manual review.

```sh
python3 -B -Werror -m unittest discover -s tests -v
python3 benchmarks/summarize.py
python3 tools/check_source.py
mkdir -p build
python3 tools/build_zipapp.py ./build/jogak
```

To test the optional [MCP integration](docs/AI.md#english), run `sh setup.sh --mcp` and `.venv/bin/python -I tools/check_mcp.py`. Installation downloads dependencies. The check starts two local stdio clients with an empty PATH and exercises both tool sets without a phone.

For SSH tests, install Go 1.26+ and OpenSSH clients. The first run downloads pinned modules. The tests create temporary keys and listen on loopback.

```sh
(cd android/ssh && go mod download && go mod verify && go vet ./...)
python3 -B android/ssh/smoke.py
python3 -B android/ssh/keyed_smoke.py
```

For Android changes, [build locally](android/README.md#build). With JDK 17 and Android SDK 35 configured, run `python3 tools/check_android.py` to compile app resources and exercise the Java tests against your private APK. No device is required. The default workflow checks the CLI, dashboard logic and Go endpoint. Android builds and device tests remain separate.

## Project map

- [CLI and shared dashboard](jogak/) · image digest checks, layer extraction, ELF dependency planning, service profiles, USB, SSH and UI.
- [Android service](android/src/dev/jogak/cloud/) · process management, phone storage, access control, backups and Linux environments.
- [SSH endpoint](android/ssh/) · host and owner key handling, PTYs, SFTP and dashboard forwarding.
- [Device evidence](android/README.md#device-checks) · [benchmark data](benchmarks/) · [external packages](THIRD_PARTY_NOTICES.md).

## Useful next work

1. Test an additional ARM64 device and a 16 KiB page environment. Record build inputs and results before widening support claims.
2. Verify backup recovery and first-unlock startup on a spare device with synthetic databases. Include failure cases and recovery steps.
3. Design a migration check for changes to the distribution ELF links. Preserve user files and document rollback.
4. Before offering an APK, collect notices and corresponding sources for the exact components and resolve redistribution questions.

Keep visible text in English and Korean. Explain any new network listeners, credential storage or changes to data lifetime. Include upstream provenance for third-party work and identify what you actually tested.

## 한국어

저장소 최상위에서 위 명령을 실행하세요. Python과 Node.js로 폰 없이 기본 테스트를 실행합니다. Go와 OpenSSH가 있으면 로컬 SSH·PTY·SFTP 검증도 가능합니다. `tools/check_source.py`는 Git에 스테이징된 파일을 확인합니다. Android는 [별도 빌드](android/README.md#직접-빌드하기) 후 `python3 tools/check_android.py`로 검사하세요.

일반 버그는 버전, 실행 방식, 폰 모델과 Android 버전, 개발 환경, 예시 데이터로 재현한 절차를 알려주세요. [보안 문제는 비공개로 제보](SECURITY.md#한국어)하세요. 화면 문구는 한·영 양쪽에 반영하고 권한, 포트, 인증 정보, 데이터 수명에 미치는 영향을 적어주세요.

추가 기기와 16 KiB 페이지 검증, 여분 기기에서의 재부팅 및 백업 복구 시험, 배포판 업데이트 시 사용자 파일 보존, APK 외부 구성요소별 고지와 소스 정리가 우선 과제입니다.
