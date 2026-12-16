# AI assistants and MCP · AI와 MCP

[한국어](#한국어) · [English](#english) · [AGENTS.md](../AGENTS.md) · [llms.txt](../llms.txt) · [MCP tools](#tools)

## 한국어

**저장소를 읽을 수 있는 AI에는 추가 설치 없이 아래 문장을 전달하세요.** 컴퓨터의 설치 상태까지 자동으로 확인하려면 로컬 MCP 서버를 연결하세요.

> https://github.com/junegun/JogakCloud 의 AGENTS.md와 docs/Phone-Setup.md를 읽고, 폰에서 Setup APK를 받아 JogakCloud를 설치하는 순서와 확인 방법을 한국어로 알려 줘. 기존 앱에 데이터가 있으면 먼저 주의할 점을 설명해 줘. 설치나 설정 변경은 아직 하지 마.

[폰에 앱을 설치](Phone-Setup.md#한국어)할 때는 컴퓨터나 MCP가 필요 없습니다. MCP를 이미 연결했다면 `jogak_guide`에 `goal=phone`, `language=ko`를 지정해 다운로드 주소와 단계를 확인하세요. `jogak_doctor`는 컴퓨터에서 USB 테스트를 준비할 때 사용합니다.

### 1. MCP 설치

[소스 받기와 준비물](Quickstart.md#한국어)을 확인한 뒤 `setup.sh`가 있는 폴더에서 실행하세요. 기존 CLI 설치에 MCP를 추가할 때도 같은 명령을 사용합니다.

```sh
sh setup.sh --mcp --lang ko
.venv/bin/jogak mcp --print-config
```

### 2. 컴퓨터의 AI 앱에 등록

다음 중 **한 가지**만 선택하세요. 설정은 이 컴퓨터에서 실행되는 stdio 클라이언트용입니다.

- **JSON을 쓰는 앱**에서는 [로컬 서버 설정](https://modelcontextprotocol.io/docs/develop/connect-local-servers)을 열고 위 출력의 `mcpServers` 아래 `jogakcloud` 항목을 합치세요. 다른 서버 설정은 유지하세요. 설정 파일이 비어 있으면 출력 전체를 사용하면 됩니다.
- **[Codex CLI](https://developers.openai.com/codex/mcp/)**에서는 같은 폴더에서 다음 명령으로 등록하세요. JSON을 추가로 넣을 필요는 없습니다.

```sh
codex mcp add jogakcloud -- "$PWD/.venv/bin/python" -I -m jogak mcp
```

앱을 다시 시작하거나 서버를 다시 연결하세요. **서버를 별도 터미널에서 켜 둘 필요가 없습니다.** AI 앱이 서버를 시작합니다. 설정에는 이 컴퓨터의 절대 경로가 들어갑니다. 다른 사람에게 공유하지 마세요.

### 3. 동작 확인

> jogak_doctor를 호출해 설치 준비 상태를 확인하고 jogak_guide를 goal=usb, language=ko로 호출해 다음 한 단계만 알려 줘.

기본 도구 두 개가 보이고 `host_ready` 또는 `adb_missing` 같은 진단 코드가 나오면 연결된 것입니다. 이 결과는 컴퓨터만 확인합니다. 폰 단독 설치 안내는 `goal=phone`으로 요청하세요.

**선택 사항인 폰 조회**에는 ADB와 승인한 USB 폰이 필요합니다. `.venv/bin/jogak mcp --device --print-config`의 출력으로 기존 항목을 바꾸거나 Codex의 기존 명령 인자 끝에 `--device`를 넣고 다시 연결하세요. 두 도구가 추가됩니다. `jogak_device`는 승인 상태와 ARM64 지원 여부를 확인합니다. `jogak_status`는 폰 앱이 보고하는 네 서비스 상태만 반환합니다. 앱의 비공개 주소는 제공하지 않습니다. 조회 권한을 끄려면 `--device`를 빼고 다시 연결하세요.

- `adb_missing`이면 AI 앱이 실행하는 환경의 PATH를 확인하세요. GUI 앱과 터미널의 PATH가 다를 수 있습니다.
- `unavailable`이면 폰에서 JogakCloud 앱을 열고 USB 연결을 확인하세요. 임시 CLI 서비스는 이 조회에 나오지 않습니다.
- 폴더를 옮겼다면 새 폴더에서 설치하고 설정을 다시 생성하세요. 연결을 해제하려면 앱에서 해당 서버 항목만 삭제하세요. Codex에서는 `codex mcp remove jogakcloud`를 사용합니다.

## English

**An assistant with repository access can use this prompt without MCP.** Add the optional local server to let the assistant check the computer directly.

> Read AGENTS.md and docs/Phone-Setup.md in https://github.com/junegun/JogakCloud. Explain how to install JogakCloud from the Setup APK on my phone and verify it. Tell me how to protect any data in an existing installation first. Leave my computer and phone unchanged.

[Phone setup](Phone-Setup.md#english) needs no computer or MCP server. If MCP is already connected, ask `jogak_guide` for `goal=phone`, `language=en` to get the download URL and steps. Use `jogak_doctor` when preparing the computer for USB tests.

### 1. Install MCP support

[Get the source and prerequisites](Quickstart.md#english). Run these commands in the folder containing `setup.sh`. They also work for an existing local installation.

```sh
sh setup.sh --mcp
.venv/bin/jogak mcp --print-config
```

### 2. Register one local stdio client

- **JSON clients** — follow the [local server guide](https://modelcontextprotocol.io/docs/develop/connect-local-servers). Merge the printed `jogakcloud` entry under `mcpServers`, preserving existing entries. Use the entire output for an empty file.
- **[Codex CLI](https://developers.openai.com/codex/mcp/)** — run the following command in the same folder. Skip the JSON step.

```sh
codex mcp add jogakcloud -- "$PWD/.venv/bin/python" -I -m jogak mcp
```

Restart the client or reconnect the server. The client launches the process. Keep the generated configuration private because it contains an absolute local path.

### 3. Verify the connection

> Call jogak_doctor and jogak_guide with goal=usb and language=en. Explain only my next step.

Two tools plus a host report such as `host_ready` or `adb_missing` confirm the connection. Ask for `goal=phone` to learn about persistent storage.

**Optional USB queries** require ADB and one authorized phone. Replace the entry with the output of `.venv/bin/jogak mcp --device --print-config` or append `--device` to the existing Codex server arguments. Reconnect to expose two more tools. Remove the flag and reconnect to disable them.

- For `adb_missing`, check PATH in the environment used by the AI client. GUI apps and terminals may differ.
- For `unavailable`, open the phone app and verify USB authorization. Disposable CLI services are outside the app status report.
- If the project moves, reinstall in the new location and regenerate the client entry. Remove only that entry to disconnect, or use `codex mcp remove jogakcloud`.

## Tools

| Tool | Mode | Input | Output |
|---|---|---|---|
| `jogak_guide` | Default | `{"goal":"usb","language":"ko"}` | Choose `usb` or `phone`, and `ko` or `en` (default). Returns ordered steps, data lifetime and guide URL. The phone guide also returns `setup_apk_url`. |
| `jogak_doctor` | Default | `{}` | Host readiness for disposable USB Redis. No ADB invocation. |
| `jogak_device` | `--device` | `{}` | USB count, authorization and ARM64 readiness. |
| `jogak_status` | `--device` | `{}` | App-reported service states or `unavailable`. This does not probe database health. |

Two JSON resources are available at `jogak://setup/en` and `jogak://setup/ko`. For shell automation use `.venv/bin/jogak doctor --json` or `.venv/bin/jogak doctor --device --json`. Parse stdout even on exit 1. A ready check returns 0. An example host report follows.

```json
{"schema_version":1,"scope":"host","platform":"macos","python":"3.13.2","adb":true,"redis_cli":false,"authorized_usb":null,"arm64":null,"ready":true,"status":"host_ready","next_step":"Connect one ARM64 phone by USB and run jogak doctor --device."}
```

The [Python MCP SDK](https://pypi.org/project/mcp/2.3.0/) runs locally over standard input and output. The optional status check briefly forwards the app panel to loopback and filters the reply to service names and states. There is no tool for arbitrary shell commands, app installation, service changes, file contents or keys. Your AI client can share returned diagnostics with its model provider. Review the [security notes](../SECURITY.md) before granting access.

MCP 서버는 로컬 표준 입출력을 사용합니다. 선택 사항인 앱 상태 조회는 일시적으로 로컬 포트를 연결하고 네 서비스의 이름과 상태만 전달합니다. 셸 실행, 앱 설치, 서비스 변경, 파일 및 키 조회 기능은 제공하지 않습니다. AI 클라이언트가 진단 결과를 모델 제공자에게 전송할 수 있습니다. [보안 안내](../SECURITY.md#한국어)를 확인하세요.
