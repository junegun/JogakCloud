"""Local prerequisites for disposable Redis. Only --device invokes ADB."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys

from .device import _read, select_usb


# Keep all output independent of device-provided text, program paths and stderr.
_STEPS = {
    "unsupported_os": (
        "Use a macOS or Linux computer for the USB CLI.",
        "USB 명령은 macOS 또는 Linux 컴퓨터에서 실행하세요."),
    "python_too_old": (
        "Install Python 3.10 or newer and recreate the virtual environment.",
        "Python 3.10 이상을 설치하고 가상 환경을 다시 만드세요."),
    "adb_missing": (
        "Install Android SDK Platform-Tools, add adb to PATH and rerun jogak doctor.",
        "Android SDK Platform-Tools를 설치하고 adb를 PATH에 추가한 뒤 jogak doctor를 다시 실행하세요."),
    "host_ready": (
        "Connect one ARM64 phone by USB and run jogak doctor --device.",
        "ARM64 폰 한 대를 USB로 연결한 뒤 jogak doctor --device --lang ko를 실행하세요."),
    "adb_error": (
        "Check adb devices -l locally and reconnect the phone before retrying.",
        "컴퓨터에서 adb devices -l 결과를 확인하고 폰을 다시 연결한 뒤 재시도하세요."),
    "adb_timeout": (
        "ADB timed out. Unlock the phone, check the cable and retry.",
        "ADB 응답 시간이 초과됐습니다. 폰의 잠금을 풀고 케이블을 확인한 뒤 재시도하세요."),
    "no_usb": (
        "Connect one phone with a data cable and enable USB debugging in Developer options.",
        "데이터 케이블로 폰 한 대를 연결하고 개발자 옵션에서 USB 디버깅을 켜세요."),
    "unauthorized": (
        "Unlock the phone and approve USB debugging only for a trusted computer.",
        "폰의 잠금을 풀고 신뢰하는 컴퓨터에만 USB 디버깅을 허용하세요."),
    "offline": (
        "The USB device is offline. Reconnect it and check the debugging prompt on the phone.",
        "USB 기기가 오프라인입니다. 다시 연결한 뒤 폰에서 디버깅 승인 창을 확인하세요."),
    "multiple_usb": (
        "Leave only the intended authorized USB phone connected and try again.",
        "사용할 폰 한 대만 USB로 연결하고 다시 실행하세요."),
    "transport_unavailable": (
        "Update Android SDK Platform-Tools and check USB access permissions.",
        "Android SDK Platform-Tools를 업데이트하고 USB 접근 권한을 확인하세요."),
    "abi_unavailable": (
        "Unlock and reconnect the phone to retry the Android CPU check.",
        "폰의 잠금을 풀고 다시 연결한 뒤 Android CPU 검사를 재시도하세요."),
    "arm64_required": (
        "Use a phone whose Android system supports arm64-v8a.",
        "Android 시스템에서 arm64-v8a를 지원하는 폰을 사용하세요."),
    "device_ready": (
        "Try jogak run redis with USB connected. Stopping the temporary service deletes its data.",
        "USB를 연결한 채 jogak run redis를 실행하세요. 임시 서비스를 종료하면 데이터가 삭제됩니다."),
}


def _check_usb(result: dict) -> str:
    listing = _read(["adb", "devices", "-l"])
    states = [fields[1] for line in listing.splitlines()
              if len(fields := line.split()) >= 3 and any(x.startswith("usb:") for x in fields)]
    count = result["authorized_usb"] = states.count("device")
    if count > 1:
        return "multiple_usb"
    if not count:
        for status in ("unauthorized", "offline"):
            if status in states:
                return status
        return "transport_unavailable" if states else "no_usb"
    try:
        transport = select_usb(listing)
    except ValueError:
        return "transport_unavailable"
    abi = _read(["adb", "-t", transport, "shell", "-T", "getprop", "ro.product.cpu.abilist"])
    if not abi:
        return "abi_unavailable"
    result["arm64"] = "arm64-v8a" in abi.split(",")
    return "device_ready" if result["arm64"] else "arm64_required"


def report(*, check_device: bool = False) -> dict:
    """Check the selected scope without downloading an image or starting a service."""
    result = {
        "schema_version": 1,
        "scope": "device" if check_device else "host",
        "platform": {"darwin": "macos", "linux": "linux"}.get(sys.platform, "unsupported"),
        "python": ".".join(map(str, sys.version_info[:3])),
        "adb": shutil.which("adb") is not None,
        "redis_cli": shutil.which("redis-cli") is not None,
        "authorized_usb": None,
        "arm64": None,
    }
    if result["platform"] == "unsupported":
        status = "unsupported_os"
    elif sys.version_info < (3, 10):
        status = "python_too_old"
    elif not result["adb"]:
        status = "adb_missing"
    elif not check_device:
        status = "host_ready"
    else:
        try:
            status = _check_usb(result)
        except subprocess.TimeoutExpired:
            status = "adb_timeout"
        except (OSError, RuntimeError, UnicodeError):
            status = "adb_error"
    result.update(ready=status in ("host_ready", "device_ready"),
                  status=status, next_step=_STEPS[status][0])
    return result


def main(args) -> int:
    result = report(check_device=args.device)
    if args.json:
        print(json.dumps(result))
    else:
        ko = args.lang == "ko"
        found, missing = ("설치됨", "찾을 수 없음") if ko else ("found", "missing")
        optional = "선택 사항" if ko else "optional"
        print(f"JogakCloud · {result['platform']} · Python {result['python']}")
        print(f"adb · {found if result['adb'] else missing}")
        print(f"redis-cli ({optional}) · {found if result['redis_cli'] else missing}")
        if result["authorized_usb"] is not None:
            print("승인된 USB 폰" if ko else "Authorized USB phones", "·", result["authorized_usb"])
        if result["arm64"] is not None:
            yes, no = ("지원함", "지원하지 않음") if ko else ("supported", "unsupported")
            print("arm64-v8a ·", yes if result["arm64"] else no)
        print(_STEPS[result["status"]][int(ko)])
    return 0 if result["ready"] else 1
