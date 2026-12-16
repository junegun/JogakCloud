"""OpenSSH entry point for one-shot USB sessions and paired owner access."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from .device import Device
from .service import forward


_CALL = "content call --uri content://dev.jogak.cloud.panel --method ssh --arg "
_REPLY = re.compile(r"Result: Bundle\[\{ssh=([1-9][0-9]{3,4})\.([A-Za-z0-9+/]{68})\}\]")
_UNAVAILABLE = "SSH unavailable. Open the JogakCloud Android app and reconnect over authorized USB."
_SHELLS = ("android", "ubuntu", "debian", "alpine")


def register(tasks) -> None:
    from . import keys
    command = tasks.add_parser("ssh", help="open an SSH session over USB or paired Wi-Fi")
    keys.register(tasks, command)
    command.add_argument("--distro", choices=_SHELLS, default="android", help="choose an installed shell")
    command.add_argument("--tty", action="store_true", help="request a PTY even for a remote command")
    command.add_argument("command", nargs="?", help="optional quoted command to run on the phone")


def _key(encoded: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9+/]{68}", encoded):
        raise ValueError("Invalid SSH public key.")
    key = base64.b64decode(encoded, validate=True)
    # SSH wire format: string "ssh-ed25519", then exactly 32 public key bytes.
    if not key.startswith(b"\0\0\0\x0bssh-ed25519\0\0\0\x20") or len(key) != 51:
        raise ValueError("Expected an Ed25519 public key.")
    return key


def _identity(directory: Path) -> str:
    result = subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "JogakCloud", "-f", "owner"],
                            cwd=directory, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=15)
    if result.returncode:
        raise RuntimeError("Could not generate an SSH identity.")
    public = (directory / "owner.pub").read_text(encoding="ascii").split()
    if len(public) < 2 or public[0] != "ssh-ed25519":
        raise RuntimeError("Could not generate an SSH identity.")
    return base64.urlsafe_b64encode(_key(public[1])).decode("ascii")


def _address(reply: str) -> tuple[int, str]:
    if reply == "Result: Bundle[{ssh=busy}]":
        raise RuntimeError("A JogakCloud SSH session is already open.")
    if reply == "Result: Bundle[{ssh=missing}]":
        raise RuntimeError("Install the requested Linux environment in JogakCloud first.")
    match = _REPLY.fullmatch(reply)
    if not match or not 1024 <= int(match[1]) <= 65535:
        raise RuntimeError(_UNAVAILABLE)
    _key(match[2])
    return int(match[1]), match[2]


def _client(directory: Path, port: int, host: str, command: str | None, tty: bool) -> list[str]:
    _key(host)
    if not 1 <= port <= 65535:
        raise ValueError("Invalid local SSH port.")
    # Pin the public key received from the UID-restricted provider *before* TCP.
    with (directory / "pinned").open("x", encoding="ascii") as out:
        out.write(f"[127.0.0.1]:{port} ssh-ed25519 {host}\n")
    argv = ["ssh", "-F", os.devnull, "-i", "owner", "-p", str(port), "-tt" if tty else "-T"]
    for option in ("BatchMode=yes", "IdentitiesOnly=yes", "IdentityAgent=none",
                   "PreferredAuthentications=publickey", "ClearAllForwardings=yes",
                   "StrictHostKeyChecking=yes", "UserKnownHostsFile=pinned",
                   "GlobalKnownHostsFile=" + os.devnull, "UpdateHostKeys=no",
                   "HostKeyAlgorithms=ssh-ed25519", "ConnectTimeout=10",
                   "ServerAliveInterval=15", "ServerAliveCountMax=2"):
        argv.extend(["-o", option])
    argv.extend(["--", "jogak@127.0.0.1"])
    if command is not None:
        argv.append(command)
    return argv


def main(args) -> int:
    if getattr(args, "task", "ssh") != "ssh" or args.key:
        from . import keys
        return keys.main(args)
    if args.host is not None:
        raise ValueError("Use --key with --host for a paired Wi-Fi session.")
    if args.distro not in _SHELLS:
        raise ValueError("Unknown SSH environment.")
    device = Device.connect(args.model)
    tty = args.tty or (args.command is None and sys.stdin.isatty())
    with TemporaryDirectory(prefix="jogak-ssh-") as temp:
        folder = Path(temp)
        public = _identity(folder)
        try:
            try:
                reply = device.shell(_CALL + args.distro + "." + public, timeout=10).strip()
            except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
                raise RuntimeError(_UNAVAILABLE) from None
            remote, host = _address(reply)
            with forward(device, remote) as port:
                argv = _client(folder, port, host, args.command, tty)
                return subprocess.run(argv, cwd=folder).returncode
        finally:
            # Only the endpoint paired to this public key can be closed.
            # If USB has gone away, the server notices EOF or expires unclaimed.
            try:
                device.shell(_CALL + "close." + public, timeout=5)
            except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
                pass
