"""Local, read-only onboarding tools. The core CLI never imports the optional SDK."""
from __future__ import annotations

import json
import subprocess
import sys
from typing import Literal

from . import __release__, __version__, doctor, studio
from .service import SERVICES

_DOCS = f"https://github.com/junegun/JogakCloud/blob/v{__release__}/"
_SETUP_APK = (f"https://github.com/junegun/JogakCloud/releases/download/v{__release__}/"
              f"JogakCloud-Setup-{__release__}-arm64.apk")
_STATES = frozenset({"idle", "starting", "running", "stopping", "error"})
_GUIDES = {
    "usb": ("docs/Quickstart.md", {
        "en": [
            "From the source folder on macOS or Linux, run sh setup.sh with Python 3.10+ installed.",
            "Install Android SDK Platform-Tools. Connect one ARM64 phone and allow USB debugging on a trusted computer.",
            "Run .venv/bin/jogak doctor --device. Continue only after device_ready or a successful exit.",
            "Run .venv/bin/jogak run redis and wait for redis ready and PONG. The first run downloads an image.",
            "Keep USB connected. Ctrl+C stops the temporary server and deletes its data.",
        ],
        "ko": [
            "Python 3.10 이상이 있는 macOS 또는 Linux의 소스 폴더에서 sh setup.sh --lang ko를 실행하세요.",
            "Android SDK Platform-Tools를 설치하고 ARM64 폰 한 대를 연결한 뒤 신뢰하는 컴퓨터에서 USB 디버깅을 승인하세요.",
            ".venv/bin/jogak doctor --device --lang ko로 폰을 확인하세요. 성공한 뒤에만 진행하세요.",
            ".venv/bin/jogak run redis를 실행하고 redis ready와 PONG을 확인하세요. 처음에는 이미지를 내려받습니다.",
            "USB를 연결해 두세요. Ctrl+C로 임시 서버를 종료하면 데이터가 삭제됩니다.",
        ],
    }),
    "phone": ("docs/Phone-Setup.md", {
        "en": [
            "Use an ARM64 phone with Android 10+. Wi-Fi and 3 GB free are recommended. No computer or USB required.",
            "Back up existing data first. Self-builds use a different key. Never uninstall to resolve a signing mismatch.",
            f"Download and install JogakCloud Setup on the phone. {_SETUP_APK}",
            "Tap Start download. Setup retrieves and verifies files from Docker Hub, Alpine and Termux.",
            "Tap Install JogakCloud and confirm this second installation in Android. Open JogakCloud.",
            "Start nginx and open http://127.0.0.1:18081/health in the phone browser at the default port. Expect JogakCloud.",
            "Stopping services keeps their data. Uninstalling JogakCloud or clearing its storage deletes the data.",
        ],
        "ko": [
            "Android 10 이상 ARM64 폰을 사용하세요. Wi-Fi와 여유 공간 3 GB를 권장합니다. 컴퓨터나 USB는 필요 없습니다.",
            "기존 데이터가 있다면 먼저 백업하세요. 직접 빌드한 앱은 서명 키가 다릅니다. 서명이 다르면 기존 앱을 삭제하지 말고 중단하세요.",
            f"폰에서 JogakCloud Setup을 내려받아 설치하세요. {_SETUP_APK}",
            "다운로드 시작을 누르면 Setup이 Docker Hub, Alpine, Termux에서 파일을 받아 검증합니다.",
            "JogakCloud 설치를 누르고 Android에서 두 번째 설치를 승인한 뒤 JogakCloud를 여세요.",
            "nginx를 실행하고 폰 브라우저에서 기본 주소 http://127.0.0.1:18081/health를 여세요. JogakCloud가 보이면 성공입니다.",
            "정상 종료 시 데이터는 유지됩니다. JogakCloud를 삭제하거나 저장공간을 초기화하면 데이터가 지워집니다.",
        ],
    }),
}


def guide(goal: Literal["usb", "phone"], language: Literal["en", "ko"] = "en") -> dict[str, object]:
    """Get setup steps for disposable USB services or the persistent phone app, in English or Korean."""
    path, translations = _GUIDES[goal]
    result = {
        "version": __version__, "goal": goal, "language": language,
        "steps": translations[language], "data_survives_stop": goal == "phone",
        "guide_url": _DOCS + path + ("#한국어" if language == "ko" else "#english"),
    }
    if goal == "phone":
        result["setup_apk_url"] = _SETUP_APK
    return result


def _app_status() -> dict[str, object]:
    """Read the app's reported service states on one USB phone. No credentials or addresses are returned."""
    try:
        with studio.paired(None) as owner:
            data = owner.call()
        rows = data.get("services") if isinstance(data, dict) and data.get("standalone") is True else None
        if isinstance(rows, list) and len(rows) == len(SERVICES):
            services = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                name, state = row.get("name"), row.get("state")
                if name in SERVICES and isinstance(state, str) and state in _STATES:
                    services[name] = state
            if len(services) == len(SERVICES):
                return {"status": "available", "services": services}
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        pass
    return {"status": "unavailable", "services": {},
            "next_step": "Check jogak_device and open the JogakCloud phone app."}


def make_server(*, device=False):
    try:
        from mcp.server import MCPServer
        from mcp.types import ToolAnnotations
    except ImportError:
        raise RuntimeError("MCP support requires the optional SDK. Run sh setup.sh --mcp in the source folder.") from None

    server = MCPServer(
        "JogakCloud", version=__version__, log_level="WARNING",
        instructions="Read-only setup guidance. Use jogak_guide with goal usb or phone. "
                     "Commands are suggestions for the user. Never request secrets or private dashboard links.",
    )
    local = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    server.tool(name="jogak_guide", annotations=local)(guide)

    @server.tool(annotations=local)
    def jogak_doctor() -> dict[str, object]:
        """Check host USB prerequisites without running ADB or opening a phone connection."""
        return doctor.report()

    @server.resource("jogak://setup/en", mime_type="application/json")
    def english() -> str:
        """English USB and phone installation instructions."""
        return json.dumps([guide("usb"), guide("phone")], ensure_ascii=False)

    @server.resource("jogak://setup/ko", mime_type="application/json")
    def korean() -> str:
        """USB 임시 서비스와 폰 앱 설치 안내."""
        return json.dumps([guide("usb", "ko"), guide("phone", "ko")], ensure_ascii=False)

    if device:
        usb = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)

        @server.tool(annotations=usb)
        def jogak_device() -> dict[str, object]:
            """Check ADB USB authorization and ARM64 support. Returns no device identifiers."""
            return doctor.report(check_device=True)

        server.tool(name="jogak_status", annotations=usb)(_app_status)
    return server


def client_config(*, device=False) -> dict[str, object]:
    # Keep the venv interpreter path. Resolving its symlink would bypass the installed SDK.
    args = ["-I", "-m", "jogak", "mcp"]
    if device:
        args.append("--device")
    return {"mcpServers": {"jogakcloud": {"command": sys.executable, "args": args}}}


def main(args) -> int:
    if args.print_config:
        print(json.dumps(client_config(device=args.device), ensure_ascii=False, indent=2))
    else:
        make_server(device=args.device).run(transport="stdio")
    return 0
