"""Authenticated USB management of the standalone APK's private workspace."""
from __future__ import annotations

from contextlib import closing, contextmanager
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import time

from .device import Device
from .phone import panel_address
from .service import forward

PACKAGES = ("ubuntu", "debian", "alpine", "python", "node", "java", "windows")


def register(tasks):
    task = tasks.add_parser("install", help="install an offline distribution or language runtime")
    task.add_argument("name", choices=PACKAGES)
    tasks.add_parser("catalog", help="show distributions, apps and the ARM64 boot test")
    tasks.add_parser("probe", help="boot the bundled 192 MiB ARM64 UEFI test, without a Windows image")
    task = tasks.add_parser("compose", help="start bundled services with Compose image and depends_on fields")
    task.add_argument("-f", "--file", type=Path, default=Path("compose.yaml"))
    task.add_argument("action", choices=("up",))
    task.add_argument("-d", "--detach", action="store_true", help="services always run in the background")


class Owner:
    def __init__(self, port: int, path: str):
        self.port, self._path = port, path

    def call(self, route="", **kwargs):
        body = json.dumps(kwargs, ensure_ascii=False).encode("utf-8") if route else None
        headers = {"X-JogakCloud": "1", "Origin": f"http://127.0.0.1:{self.port}",
                   "Content-Type": "application/json"}
        try:
            with closing(HTTPConnection("127.0.0.1", self.port, timeout=25)) as conn:
                conn.set_debuglevel(0)
                conn.request("POST" if route else "GET", self._path+("studio/"+route if route else "status"),
                             body, headers)
                r = conn.getresponse()
                data = json.loads(r.read(4*1024*1024))
                if not isinstance(data, dict):
                    raise ValueError()
        except (OSError, HTTPException, ValueError):
            raise RuntimeError("JogakCloud did not respond. Check the app and USB connection.") from None
        if r.status != 200:
            code = data.get("error")
            if code not in ("busy", "invalid", "missing", "exists", "unsafe", "io", "limit"):
                code = "unavailable"
            raise RuntimeError(f"JogakCloud request rejected ({code}).")
        if not route and not isinstance(data.get("studio"), dict):
            raise RuntimeError("Open the updated JogakCloud APK on the phone.")
        return data


@contextmanager
def paired(model):
    device = Device.connect(model)
    remote, path = panel_address(device)
    with forward(device, remote) as port:
        yield Owner(port, path)


def execute(owner, args):
    if args.task == "catalog":
        print(json.dumps(owner.call()["studio"], indent=2))
        return 0
    if args.task == "compose":
        with args.file.open("rb") as stream:
            raw = stream.read(8193)
        if len(raw) > 8192:
            raise ValueError("Compose file exceeds 8 KiB")
        names = owner.call("compose", yaml=raw.decode("utf-8"))["services"]
    elif args.task == "install":
        owner.call("install", name=args.name)
    else:
        owner.call("probe")
    deadline = time.monotonic()+120
    while time.monotonic() < deadline:
        data = owner.call()
        studio = data["studio"]
        if args.task == "compose":
            states = {r["name"]:r["state"] for r in data["services"]}
            if any(states[k]=="error" for k in names):
                raise RuntimeError("A service failed. Check the dashboard.")
            if all(states[k]=="running" for k in names):
                print("Running:", ", ".join(names))
                return 0
        elif args.task == "install":
            if not studio["installing"]:
                packages = studio["distros"]+studio["apps"]
                for item in packages:
                    if args.name == item["name"] and item["installed"] and not studio["installError"]:
                        if args.name == "windows":
                            print(f"Installed the x64 host ({item['version']}). Windows Server media is separate.")
                        else:
                            print(f"Installed {args.name} {item['version']}")
                        return 0
                raise RuntimeError("Installation failed. Check storage in the Android app.")
        else:
            win = studio["windows"]
            if win["probe"] != "running":
                print(json.dumps(win))
                return 0 if win["probe"] == "passed" and win["uefi"] else 1
        time.sleep(0.45)
    raise RuntimeError("Timed out waiting for the app. Check progress on the phone.")


def main(args):
    with paired(args.model) as owner:
        return execute(owner, args)
