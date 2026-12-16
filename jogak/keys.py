"""USB-attested owner keys. Only the Ed25519 public key is sent to Android."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import selectors
import socket
import stat
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
import time
import webbrowser

from .device import Device
from .phone import check_panel
from .ssh import _identity, _key

_CALL = "content call --uri content://dev.jogak.cloud.panel --method key --arg "
_PUBLIC = r"(?:[A-Za-z0-9_-]{68}|none)"
_REPLY = re.compile(r"Result: Bundle\[\{key=ok\.(" + _PUBLIC + r")\.(" + _PUBLIC +
                    r")\.([1-9][0-9]{3,4})\.(0|[1-9][0-9]{3,4})\.(none|[0-9.]{7,15})\}\]")
_PANEL = re.compile(rb"http://127\.0\.0\.1:([1-9][0-9]{3,4})(/[a-f0-9]{64}/)\n")
_LAN = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
_MISSING = "Connect the phone by USB and run jogak key pair first."
_UNAVAILABLE = "Open the updated JogakCloud app and check your authorized USB connection."
_BAD = "Invalid JogakCloud key profile. Pair again over trusted USB."
_FAILURES = {
    "conflict": "Another owner key is registered. Revoke it on the phone before pairing.",
    "missing": _MISSING,
    "unavailable": _UNAVAILABLE,
    "wifi": "Connect the phone to a trusted private Wi-Fi network and try again.",
    "invalid": "JogakCloud rejected the key request.",
    "busy": "Another operation is in progress. Try again shortly.",
}


def register(tasks, shell):
    shell.add_argument("--key", action="store_true", help="use the saved owner key over Wi-Fi")
    key = tasks.add_parser("key", help="manage the Wi-Fi owner key over trusted USB")
    actions = key.add_subparsers(dest="action", required=True)
    pair = actions.add_parser("pair", help="generate or reuse an Ed25519 key, register it and enable access")
    pair.add_argument("--identity", type=Path, help="use an existing owner-only unencrypted Ed25519 file")
    actions.add_parser("status", help="show paired fingerprints and listening status")
    actions.add_parser("on", help="enable paired access for this Wi-Fi session")
    actions.add_parser("off", help="disable paired access while keeping the key")
    actions.add_parser("revoke", help="remove the phone's authorized owner key, keeping local files")
    sftp = tasks.add_parser("sftp", help="connect to the paired phone's workspace over SFTP")
    sftp.add_argument("-b", "--batch", help="read SFTP batch commands from a file or - for stdin")
    files = tasks.add_parser("files", help="open the phone's private file manager over a paired SSH tunnel")
    files.add_argument("--no-open", action="store_true", help="print the private viewer address only")
    for parser in (shell, sftp, files):
        parser.add_argument("--host", help="override the paired phone's private Wi-Fi IPv4 address")


def _ip(value: str) -> str:
    try:
        address = IPv4Address(value)
        if isinstance(value, str) and str(address) == value and any(address in net for net in _LAN):
            return value
    except ValueError:
        pass
    raise ValueError("Expected the phone's private Wi-Fi IPv4 address.")


def _blob(value: str) -> bytes:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{68}", value):
        raise ValueError(_BAD)
    return _key(value.replace("-", "+").replace("_", "/"))


def _fingerprint(value: str) -> str:
    digest = hashlib.sha256(_blob(value)).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")


@dataclass(frozen=True)
class Endpoint:
    owner: str
    host: str
    panel: int
    port: int
    ip: str

    def __post_init__(self):
        for value in (self.owner, self.host):
            if value != "none":
                _blob(value)
        if type(self.panel) is not int or not 1024 <= self.panel <= 65535 or type(self.port) is not int:
            raise ValueError(_BAD)
        if self.port == 0:
            if self.ip != "none":
                raise ValueError(_BAD)
        else:
            if ("none" in (self.owner, self.host) or not 1024 <= self.port <= 65535 or
                    self.port == self.panel):
                raise ValueError(_BAD)
            _ip(self.ip)


def _decode(reply: str) -> Endpoint:
    match = _REPLY.fullmatch(reply)
    if not match:
        for code, message in _FAILURES.items():
            if reply == "Result: Bundle[{key=" + code + "}]":
                raise RuntimeError(message)
        raise RuntimeError(_UNAVAILABLE)
    return Endpoint(match[1], match[2], int(match[3]), int(match[4]), match[5])


def _private(path: Path, directory=False):
    st = path.lstat()
    kind = stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode) and st.st_nlink == 1
    if not kind or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise ValueError("Use an owner-only directory (0700) and regular key/profile files (0600).")


def _directory(create=False) -> Path:
    root = Path.home() / ".config" / "jogak" / "keys"
    if create:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    _private(root, directory=True)
    return root


def _public(path: Path) -> str:
    _private(path)
    proc = subprocess.run(["ssh-keygen", "-y", "-P", "", "-f", str(path)], timeout=15,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    fields = proc.stdout.split()
    if proc.returncode or len(fields) < 2 or fields[0] != b"ssh-ed25519":
        raise ValueError("Expected an unencrypted Ed25519 key owned by this account.")
    return base64.urlsafe_b64encode(_key(fields[1].decode("ascii"))).decode("ascii")


def _identity_path(root: Path, custom: Path | None) -> tuple[Path, str]:
    if custom is not None:
        path = custom.expanduser().absolute()
        return path, _public(path)
    path = root / "id_ed25519"
    if os.path.lexists(path):
        return path, _public(path)
    public = path.with_suffix(".pub")
    if os.path.lexists(public):
        raise ValueError("A public key already exists without its matching identity.")
    # ssh-keygen writes only to a private staging folder. A second pair request
    # cannot overwrite an existing key between the existence check and publish.
    with TemporaryDirectory(dir=root) as folder:
        stage = Path(folder)
        owner = _identity(stage)
        (stage / "owner").chmod(0o600)
        os.link(stage / "owner", path)
        os.link(stage / "owner.pub", public)
    _private(path)
    return path, owner


def _save(root: Path, identity: Path, endpoint: Endpoint):
    record = {"identity": str(identity), **vars(endpoint)}
    with NamedTemporaryFile(dir=root, mode="w", encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(record, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp, root / "phone.json")
        finally:
            tmp.unlink(missing_ok=True)


def _load() -> tuple[Path, Endpoint]:
    try:
        file = _directory() / "phone.json"
        _private(file)
        if file.stat().st_size > 8192:
            raise ValueError(_BAD)
        data = json.loads(file.read_bytes())
        identity = Path(data.pop("identity"))
        endpoint = Endpoint(**data)
        if not identity.is_absolute() or not endpoint.port:
            raise ValueError(_BAD)
        _private(identity)
        return identity, endpoint
    except FileNotFoundError:
        raise RuntimeError(_MISSING) from None
    except (KeyError, TypeError, ValueError, AttributeError, UnicodeError):
        raise RuntimeError(_BAD) from None


def manage(args):
    device = Device.connect(args.model)
    action = args.action
    argument = action
    if action == "pair":
        root = _directory(create=True)
        identity, owner = _identity_path(root, args.identity)
        argument += "." + owner
    elif action not in ("status", "on", "off", "revoke"):
        raise ValueError("Unknown key action.")
    try:
        reply = device.shell(_CALL + argument, timeout=15).strip()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        raise RuntimeError(_UNAVAILABLE) from None
    endpoint = _decode(reply)
    if action in ("off", "revoke") and endpoint.port:
        raise RuntimeError("The phone still reports an active listener.")
    if action == "revoke" and endpoint.owner != "none":
        raise RuntimeError("The phone still reports an authorized key.")
    if action in ("on", "pair") and not endpoint.port:
        raise RuntimeError("Access is disabled. Check Wi-Fi and retry over USB.")
    if action == "pair":
        if endpoint.owner != owner:
            raise RuntimeError("Owner key mismatch. Pairing was not saved.")
        _save(root, identity, endpoint)
        print(f"Private key stays on this computer at {identity}")
    elif action in ("on", "status") and endpoint.port:
        try:
            identity, saved = _load()
        except RuntimeError:
            saved = None
        if saved and (saved.owner, saved.host) == (endpoint.owner, endpoint.host):
            if saved != endpoint:
                _save(_directory(), identity, endpoint)
        else:
            print("This computer has no matching saved pin. Pair explicitly over trusted USB.")
    if endpoint.owner != "none":
        print("Owner", _fingerprint(endpoint.owner))
    else:
        print("No owner key registered.")
    if endpoint.host != "none":
        print("Phone", _fingerprint(endpoint.host))
    print(f"Wi-Fi SSH enabled at {endpoint.ip}:{endpoint.port}" if endpoint.port else "Wi-Fi SSH disabled.")
    return 0


def _local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _client(args, identity: Path, pin: Path, endpoint: Endpoint, host: str, local=0):
    sftp = args.task == "sftp"
    with pin.open("x", encoding="ascii") as f:
        key = base64.b64encode(_blob(endpoint.host)).decode("ascii")
        f.write(f"[{host}]:{endpoint.port} ssh-ed25519 {key}\n")
    argv = ["sftp" if sftp else "ssh", "-F", os.devnull, "-i", str(identity),
            "-P" if sftp else "-p", str(endpoint.port)]
    for option in ("BatchMode=yes", "IdentitiesOnly=yes", "IdentityAgent=none",
                   "PreferredAuthentications=publickey", "PasswordAuthentication=no",
                   "KbdInteractiveAuthentication=no", "StrictHostKeyChecking=yes",
                   "UserKnownHostsFile=" + str(pin), "GlobalKnownHostsFile=" + os.devnull,
                   "UpdateHostKeys=no", "HostKeyAlgorithms=ssh-ed25519", "ConnectTimeout=10",
                   "ServerAliveInterval=15", "ServerAliveCountMax=2",
                   "ExitOnForwardFailure=yes" if local else "ClearAllForwardings=yes"):
        argv.extend(["-o", option])
    if sftp:
        if args.batch is not None:
            argv.extend(["-b", args.batch])
    elif local:
        argv.extend(["-T", "-L", f"127.0.0.1:{local}:127.0.0.1:{endpoint.panel}"])
    else:
        argv.append("-tt" if args.tty or (args.command is None and sys.stdin.isatty()) else "-T")
    user = "jogak"
    if args.task == "ssh" and args.distro != "android":
        if args.distro not in ("ubuntu", "debian", "alpine"):
            raise ValueError("Unknown SSH environment.")
        user += "-" + args.distro
    argv.extend(["--", user + "@" + _ip(host)])
    if local:
        argv.append("jogak:files")
    elif not sftp and args.command is not None:
        argv.append(args.command)
    return argv


def _read_viewer(proc, panel: int) -> str:
    deadline = time.monotonic() + 18
    data = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        while b"\n" not in data and len(data) < 160:
            wait = deadline - time.monotonic()
            if wait <= 0 or not selector.select(wait):
                break
            chunk = os.read(proc.stdout.fileno(), 160 - len(data))
            if not chunk:
                break
            data.extend(chunk)
    match = _PANEL.fullmatch(data)
    if not match or int(match[1]) != panel or proc.poll() is not None:
        raise RuntimeError("Could not verify the file manager. Check Wi-Fi or run jogak key on over USB.")
    return match[2].decode("ascii")


def _viewer(argv, panel, local, no_open):
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as proc:
        try:
            path = _read_viewer(proc, panel)
            check_panel(local, path)
            url = f"http://127.0.0.1:{local}{path}#files"
            opened = False
            if not no_open:
                try:
                    opened = webbrowser.open(url)
                except (webbrowser.Error, OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                    pass
            if not opened:
                print("Private file manager ·", url, flush=True)
            print("Keep this owner session private. Ctrl+C closes its SSH tunnel.", flush=True)
            return proc.wait()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()


def main(args) -> int:
    if args.task == "key":
        return manage(args)
    identity, endpoint = _load()
    host = _ip(args.host if args.host is not None else endpoint.ip)
    local = _local_port() if args.task == "files" else 0
    # Use a predictable parent, with a private random child, so OpenSSH cannot
    # reinterpret whitespace or percent expansion in temporary file paths.
    with TemporaryDirectory(dir="/tmp", prefix="jogak-pin-") as folder:
        pin = Path(folder) / "phone"
        argv = _client(args, identity, pin, endpoint, host, local)
        if local:
            return _viewer(argv, endpoint.panel, local, args.no_open)
        return subprocess.run(argv).returncode
