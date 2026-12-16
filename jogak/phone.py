"""Forward just the running Android app's private dashboard to this computer."""
from __future__ import annotations

from http.client import HTTPConnection, HTTPException
import json
import re
import subprocess
import time
import webbrowser

from .device import Device, _read
from .service import forward

_CALL = "content call --uri content://dev.jogak.cloud.panel --method panel"
_REPLY = re.compile(r"Result: Bundle\[\{url=http://127\.0\.0\.1:([1-9][0-9]{3,4})(/[0-9a-f]{64}/)\}\]")
_UNAVAILABLE = "Open the JogakCloud dashboard in the Android app and retry jogak phone."


def panel_address(device: Device) -> tuple[int, str]:
    # Accept one local dashboard path only. Never echo the provider reply or its diagnostics.
    try:
        match = _REPLY.fullmatch(device.shell(_CALL, timeout=6).strip())
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
        raise RuntimeError(_UNAVAILABLE) from None
    if not match or not 1024 <= int(match.group(1)) <= 65535:
        raise RuntimeError(_UNAVAILABLE)
    return int(match.group(1)), match.group(2)


def check_panel(port: int, path: str) -> None:
    # Bypass HTTP proxies and redirects. A successful adb forward alone does not imply
    # the app is still running on the other end.
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET", path + "status", headers={"X-JogakCloud": "1"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(_UNAVAILABLE)
        status = json.loads(response.read(65536))
        if not isinstance(status, dict) or status.get("standalone") is not True:
            raise RuntimeError(_UNAVAILABLE)
    except (OSError, HTTPException, ValueError):
        raise RuntimeError(_UNAVAILABLE) from None
    finally:
        conn.close()


def main(args) -> int:
    device = Device.connect(args.model)
    remote, path = panel_address(device)
    with forward(device, remote) as port:
        check_panel(port, path)
        url = f"http://127.0.0.1:{port}{path}#usb"
        print(f"JogakCloud · Android dashboard · {url}\n"
              "Keep this URL private. Service addresses are local to the phone.\n"
              "Ctrl+C closes only this USB tunnel.", flush=True)
        if not args.no_open:
            try:
                opened = webbrowser.open(url)
            except (webbrowser.Error, OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                opened = False
            if not opened:
                print("Open the address above in your browser.", flush=True)
        # Poll only the selected USB transport. Do not wake the app or resend its token.
        while True:
            time.sleep(3)
            if _read(device.adb + ["get-state"], timeout=5) != "device":
                raise RuntimeError("Phone disconnected. Reconnect USB and retry jogak phone.")
