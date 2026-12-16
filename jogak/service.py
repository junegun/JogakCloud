"""Foreground service lifecycle and per-profile authenticated sessions over USB."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import secrets
import select
import shlex
import socket
import subprocess
import time
from contextlib import contextmanager

from importlib import import_module

from .device import Device, _read
from .elf import Plan

# Known ARM64 variant of the official redis:8.0.4-alpine image.
IMAGE = "redis@sha256:55159ba0c16f0a9368b69f0d905d279f7dbeb2878ce87d33bf781f0eed59e8da"
SERVER = "/usr/local/bin/redis-server"

# No credentials in adb argv. The phone owns and waits for the child, independent
# of the Mac's signal handling. USB loss stops heartbeats even if adb hangs.
_SUPERVISOR = r"""
set -eu
IFS= read -r -t 10 secret
test "${#secret}" -eq 64
printf 'requirepass %s\n' "$secret" >redis.conf
unset secret
@SERVER@ ./redis.conf --bind 127.0.0.1 --port "$1" --dir "$PWD" \
    --daemonize no --save "" --appendonly no --maxmemory 32mb --loglevel notice \
    </dev/null >redis.log 2>&1 &
pid=$!
cleanup() {
    trap - EXIT HUP INT TERM
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    rm -f redis.conf
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    kill -0 "$pid" 2>/dev/null || break
    if grep -q "Ready to accept connections" redis.log; then
        echo "READY $pid"
        while IFS= read -r -t 15 pulse; do
            test "$pulse" = tick || exit 0
            kill -0 "$pid" 2>/dev/null || exit 1
        done
        exit 0
    fi
    sleep 0.1
done
echo 'Redis failed to bind or start. Try again with a new temporary port.' >&2
exit 1
"""


SERVICES = ("nginx", "redis", "postgres", "mysql")
CLIENTS = {"redis-cli": "redis", "psql": "postgres", "mysql": "mysql"}


def profile(name):
    if name not in SERVICES:
        raise ValueError("Unknown service")
    return None if name == "redis" else import_module("." + name, __package__)


@contextmanager
def session(cache: Path, name="redis"):
    """Serialize launches. Only the current user's active service has a client key."""
    if name not in SERVICES:
        raise ValueError("Unknown service")
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(cache / f"{name}.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"A JogakCloud {name} service is already running") from None
        path = cache / f"{name}-session.json"
        path.unlink(missing_ok=True)
        try:
            yield path
        finally:
            path.unlink(missing_ok=True)


def endpoint(cache: Path, name: str) -> dict:
    if name not in SERVICES:
        raise ValueError("Unknown service")
    try:
        with (cache / f"{name}.lock").open("rb") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return json.loads((cache / f"{name}-session.json").read_text())
    except FileNotFoundError:
        pass
    raise RuntimeError(f"No active JogakCloud {name}. Start jogak run {name} first.")


def client(cache: Path, args: list[str], name="redis") -> int:
    if args and args[0].startswith("-"):
        raise ValueError("Pass a query or command without connection flags")
    ep = endpoint(cache, name)
    if name != "redis":
        return profile(name).client(ep["port"], ep["password"], args)
    env = dict(os.environ, REDISCLI_AUTH=ep["password"])
    return subprocess.run(["redis-cli", "-h", "127.0.0.1", "-p", str(ep["port"]), *args],
                          env=env).returncode


@contextmanager
def forward(device: Device, remote: int):
    # adb chooses an available host port atomically. Do not reuse an existing mapping.
    port = int(_read(device.adb + ["forward", "tcp:0", f"tcp:{remote}"]))
    if not 1 <= port <= 65535:
        raise ValueError("Invalid USB port")
    try:
        yield port
    finally:
        entries = _read(device.adb + ["forward", "--list"]).splitlines()
        if any(entry.split()[1:] == [f"tcp:{port}", f"tcp:{remote}"] for entry in entries):
            _read(device.adb + ["forward", "--remove", f"tcp:{port}"])


def ping(port: int, password: str):
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.sendall(f"AUTH {password}\r\nPING\r\n".encode("ascii"))
        with sock.makefile("rb") as reply:
            if reply.readline(128) != b"+OK\r\n" or reply.readline(128) != b"+PONG\r\n":
                raise RuntimeError("Redis did not confirm the authenticated health check")


@contextmanager
def supervisor(device: Device, base: str, plan: Plan, cpu: int | None, remote: int, password: str, name="redis"):
    if name == "redis":
        script = _SUPERVISOR.replace("@SERVER@", shlex.join(plan.commands["redis-server"]))
    else:
        script = profile(name).script(plan)
    command = device.launch(base, ["sh", "-c", script, name, str(remote)], cpu, None)
    with subprocess.Popen(device.adb + ["shell", "-T", command], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, start_new_session=True) as process:
        try:
            process.stdin.write(password.encode("ascii") + b"\n")
            process.stdin.flush()
            if not select.select([process.stdout], [], [], 90)[0]:
                raise RuntimeError(f"Timed out waiting for {name} on the phone")
            status = process.stdout.readline(64).strip().split()
            if len(status) != 2 or status[0] != b"READY" or not status[1].isdigit():
                raise RuntimeError(f"{name} did not start on the phone")
            yield process, int(status[1])
        finally:
            try:
                process.stdin.close()
            except BrokenPipeError:
                pass
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError("USB supervisor did not confirm exit. Check the phone.") from None


def serve(device: Device, base: str, plan: Plan, cache: Path, cpu: int | None, seconds: int | None, name="redis"):
    if seconds is not None and seconds <= 0:
        raise ValueError("Use a positive timeout")
    remote = 40000 + secrets.randbelow(20000)
    password = secrets.token_hex(32)
    with session(cache, name) as path, supervisor(device, base, plan, cpu, remote, password, name) as (proc, pid):
        with forward(device, remote) as port:
            check = probe(name, port, password)
            data = {"port": port, "password": password, "pid": pid, "model": device.model,
                    "started": int(time.time()), "owner": os.getpid(), "check": check}
            tmp = path.with_suffix(".tmp." + secrets.token_hex(8))
            try:
                with os.fdopen(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
                    json.dump(data, f)
                tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)
            print(f"{name} ready · {device.model} PID {pid} · USB 127.0.0.1:{port} · {check}", flush=True)
            hint = {"redis": "jogak redis-cli PING", "postgres": "jogak psql 'SELECT 1'",
                    "mysql": "jogak mysql 'SELECT 1'", "nginx": f"http://127.0.0.1:{port}/"}
            print(f"{hint[name]} · Ctrl+C stops {name} and drops its data.", flush=True)
            end = time.monotonic() + seconds if seconds is not None else None
            while end is None or time.monotonic() < end:
                proc.stdin.write(b"tick\n")
                proc.stdin.flush()
                delay = 2 if end is None else min(2, max(0, end - time.monotonic()))
                try:
                    proc.wait(timeout=delay)
                except subprocess.TimeoutExpired:
                    continue
                raise RuntimeError(f"{name} or the USB connection stopped")

def probe(name, port, password):
    if name == "redis":
        ping(port, password)
        return "PONG"
    profile(name).probe(port, password)
    return "HTTP 200" if name == "nginx" else "SELECT 1"
