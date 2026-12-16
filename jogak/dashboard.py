"""Local web manager. Only its own subprocesses can be stopped here."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from importlib.resources import files
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import webbrowser
import zipfile

from .device import Device
from .service import SERVICES, endpoint

# No serial numbers, application inventory, process list or account data.
_READINGS = """getprop ro.build.version.release
grep -E '^Mem(Total|Available):' /proc/meminfo
dumpsys battery | grep -E '^  (level|temperature):'"""


def command():
    entry = Path(sys.argv[0]).resolve()
    if entry.is_file() and zipfile.is_zipfile(entry):
        return [sys.executable, str(entry)]
    return [sys.executable, "-B", "-m", "jogak"]


def readings(model):
    phone = Device.connect(model)
    lines = phone.shell(_READINGS, timeout=5).splitlines()
    values = {}
    for line in lines[1:]:
        match = re.fullmatch(r"\s*(\w+):\s*(-?\d+)(?: kB)?\s*", line)
        if match:
            values[match[1]] = int(match[2])
    return {"model": phone.model, "android": lines[0] if lines else "", **values}


class Manager:
    def __init__(self, args):
        self.cache = args.cache.resolve()
        self.model, self.cpu = args.model, args.cpu
        self.lock = threading.RLock()
        self.children = {}
        self.stopping = set()
        self.errors = {}
        self.phone = None
        self.sampled = 0
        self.closed = False

    def _refresh(self):
        if time.monotonic() - self.sampled < 6 and self.sampled:
            return
        try:
            self.phone = readings(self.model)
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired):
            self.phone = None
        self.sampled = time.monotonic()

    def _state(self, name):
        child = self.children.get(name)
        if child and child.poll() is not None:
            if child.returncode not in (0, 130, -signal.SIGINT):
                self.errors[name] = "실행을 확인하지 못했습니다. 터미널의 오류를 확인하세요."
            self.stopping.discard(name)
            del self.children[name]
            child = None
        row = {"name": name, "state": "idle", "owned": False}
        if name in self.stopping:
            row["state"] = "stopping"
            return row
        try:
            ep = endpoint(self.cache, name)
        except (OSError, RuntimeError, ValueError):
            if child:
                row.update(state="starting", owned=True)
            elif name in self.errors:
                row.update(state="error", error=self.errors[name])
            return row
        # Only return display fields. Never return the password, config or logs.
        row.update(state="running", owned=bool(child and child.pid == ep.get("owner")))
        row.update({k: ep.get(k) for k in ("port", "model", "started", "pid", "check")})
        return row

    def status(self):
        with self.lock:
            self._refresh()
            return {"phone": self.phone, "services": [self._state(s) for s in SERVICES]}

    def action(self, name, verb):
        if name not in SERVICES or verb not in ("start", "stop"):
            raise ValueError("Unknown service action")
        with self.lock:
            if self.closed:
                raise ValueError("Dashboard is closing")
            row = self._state(name)
            if verb == "start":
                if row["state"] not in ("idle", "error"):
                    raise ValueError("Service is busy")
                self._refresh()
                if not self.phone:
                    raise ValueError("Connect one authorized USB phone")
                args = command() + ["--cache", str(self.cache), "--model", self.phone["model"]]
                if self.cpu is not None:
                    args += ["--cpu", str(self.cpu)]
                self.children[name] = subprocess.Popen(args + ["run", name],
                    start_new_session=True, stdin=subprocess.DEVNULL)
                self.errors.pop(name, None)
            else:
                if not row["owned"] or row["state"] != "running":
                    raise ValueError("Stop only running services started here")
                self.stopping.add(name)
                self.children[name].send_signal(signal.SIGINT)

    def close(self):
        with self.lock:
            self.closed = True
            children = list(self.children.items())
            for name, proc in children:
                if name not in self.stopping and proc.poll() is None:
                    proc.send_signal(signal.SIGINT)
        for name, proc in children:
            try:
                proc.wait(timeout=35)
            except subprocess.TimeoutExpired:
                print(f"Check {name} shutdown on your USB device", file=sys.stderr)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # The private dashboard path is never logged in HTTP access logs.

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def respond(self, code, obj, html=False):
        data = obj.encode() if html else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         f"script-src 'nonce-{self.server.nonce}'; connect-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self, write):
        srv = self.server
        host = f"127.0.0.1:{srv.server_port}"
        if (self.headers.get("Host") != host or not self.path.startswith(srv.prefix)
                or self.headers.get("Origin", "" if write else "http://" + host) != "http://" + host):
            return self.respond(403, {"error": "Forbidden"})
        route = self.path[len(srv.prefix):]
        if not write and not route:
            return self.respond(200, srv.page, html=True)
        if self.headers.get("X-JogakCloud") != "1":
            return self.respond(403, {"error": "Forbidden"})
        if not write and route == "status":
            return self.respond(200, srv.manager.status())
        if write and route.count("/") == 1:
            verb, name = route.split("/")
            try:
                srv.manager.action(name, verb)
            except (ValueError, OSError):
                return self.respond(409, {"error": "상태가 변경됐습니다. USB와 실행 상태를 확인하세요."})
            return self.respond(202, {"accepted": True})
        self.respond(404, {"error": "Unknown route"})

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)


def server(manager):
    html = files("jogak").joinpath("dashboard.html").read_text(encoding="utf8")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.manager = manager
    httpd.prefix = "/" + secrets.token_urlsafe(32) + "/"
    httpd.nonce = secrets.token_hex(16)
    httpd.page = html.replace("@SCRIPT_NONCE@", httpd.nonce)
    return httpd


def main(args):
    manager = Manager(args)
    with server(manager) as srv:
        url = f"http://127.0.0.1:{srv.server_port}{srv.prefix}"
        print(f"JogakCloud dashboard · {url}\nCtrl+C stops services launched from this window.", flush=True)
        try:
            if not args.no_open:
                webbrowser.open(url)
            srv.serve_forever(poll_interval=.25)
        finally:
            manager.close()
    return 0
