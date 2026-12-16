"""Stream encrypted service archives over a one-use, USB-authorized connection."""
from __future__ import annotations

from contextlib import closing
import getpass
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
import re
import stat
import subprocess
from tempfile import NamedTemporaryFile
import warnings

from .device import Device
from .phone import panel_address
from .service import forward

_MAGIC = b"JOGAKB01"
_ROUTES = {"backup": "save", "restore": "restore", "verify": "verify"}
_CALL = "content call --uri content://dev.jogak.cloud.panel --method archive"
_REPLY = re.compile(r"Result: Bundle\[\{ticket=([0-9a-f]{64})\}\]")
_BLOCK = 256 * 1024
_MAX = 257 << 30  # Android ArchiveTransport request limit, including the password prefix.


def _ticket(device: Device) -> str:
    try:
        reply = _REPLY.fullmatch(device.shell(_CALL, timeout=6).strip())
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        reply = None
    if not reply:
        raise RuntimeError("Could not authorize the archive transfer. Check the Android app and USB connection.")
    return reply.group(1)


def _prefix(password: str) -> bytes:
    try:
        encoded = password.encode("utf-8")
    except UnicodeError:
        raise ValueError("Use a valid Unicode password.") from None
    if len(password) < 12 or len(encoded) > 4096:
        raise ValueError("Use at least 12 characters and at most 4096 UTF-8 bytes.")
    return len(encoded).to_bytes(4, "big") + encoded


def _blocks(stream, remaining):
    while remaining:
        chunk = stream.read(min(remaining, _BLOCK))
        if not chunk:
            raise RuntimeError("Incomplete archive transfer.")
        remaining -= len(chunk)
        yield chunk


def _receive(response, output):
    if response.status != 200:
        raise RuntimeError("Archive request rejected. Check the app, archive and password.")
    length = response.getheader("Content-Length", "")
    if (not re.fullmatch(r"[0-9]{1,19}", length) or response.getheader("Transfer-Encoding")
            or response.getheader("Content-Type") != "application/octet-stream"):
        raise RuntimeError("Invalid archive response length.")
    if output is None:
        if int(length) != 2 or response.read(2) != b"{}":
            raise RuntimeError("The phone did not confirm the archive operation.")
        return
    if not 64 <= int(length) <= _MAX or response.read(len(_MAGIC)) != _MAGIC:
        raise RuntimeError("Invalid encrypted backup from the phone.")
    output.write(_MAGIC)
    for chunk in _blocks(response, int(length) - len(_MAGIC)):
        output.write(chunk)


def transfer(task: str, file: Path, password: str, model: str | None = None) -> None:
    """Run a caller-confirmed transfer. No prompts, no background jobs and no automatic retries."""
    if task not in _ROUTES:
        raise ValueError("Unknown archive command.")
    prefix = _prefix(password)
    file = Path(file)
    saving = task == "backup"
    if saving and os.path.lexists(file):
        raise FileExistsError("The backup destination already exists. Choose a new filename.")
    if not saving and not file.is_file():
        raise ValueError("Select an existing JogakCloud backup file.")
    # Keep the temporary file private and on the destination filesystem. Only publish
    # a complete backup via a no-replace hard link, even if another writer races us.
    with (NamedTemporaryFile(dir=file.parent, prefix=".jogak-") if saving else file.open("rb")) as stream:
        size = 0
        if not saving:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or not 64 <= info.st_size <= _MAX - len(prefix)
                    or stream.read(len(_MAGIC)) != _MAGIC):
                raise ValueError("Not a JogakCloud encrypted archive.")
            size = info.st_size
            stream.seek(0)
        device = Device.connect(model)
        remote, path = panel_address(device)
        with forward(device, remote) as port:
            headers = {"X-JogakCloud": "1", "Origin": f"http://127.0.0.1:{port}",
                       "Content-Type": "application/octet-stream",
                       "Content-Length": str(len(prefix) + size), "X-Jogak-Archive": _ticket(device)}
            # Direct loopback, no redirects or proxies. Never put secrets in URLs or argv.
            try:
                with closing(HTTPConnection("127.0.0.1", port, timeout=300)) as conn:
                    conn.set_debuglevel(0)
                    conn.request("POST", path + "archive/" + _ROUTES[task], prefix, headers)
                    for chunk in _blocks(stream, size):
                        conn.send(chunk)
                    _receive(conn.getresponse(), stream if saving else None)
            except (OSError, HTTPException, ValueError):
                raise RuntimeError("Archive transfer interrupted. Check USB and the app before retrying.") from None
            if saving:
                stream.flush()
                os.fsync(stream.fileno())
                os.link(stream.name, file)


def main(args) -> int:
    if args.task == "backup":
        if os.path.lexists(args.file):
            raise FileExistsError("The backup destination already exists. Choose a new filename.")
        print("The app briefly stops running services while creating the encrypted backup.")
    try:
        if args.task == "restore":
            print("Restoring replaces the Android app's current service data and disables Wi-Fi sharing.")
            if input("Type RESTORE to continue: ") != "RESTORE":
                print("Restore cancelled.")
                return 1
        # Fail closed if getpass cannot disable echo (e.g. stdin redirected without a TTY).
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Backup password (12+ characters): ")
            _prefix(password)
            if args.task == "backup" and getpass.getpass("Confirm password: ") != password:
                raise ValueError("Passwords do not match.")
    except (EOFError, getpass.GetPassWarning):
        raise RuntimeError("A private interactive terminal is required for this operation.") from None
    transfer(args.task, args.file, password, args.model)
    print({"backup": "Encrypted backup saved.", "verify": "Encrypted backup verified.",
           "restore": "Service data restored."}[args.task])
    return 0
