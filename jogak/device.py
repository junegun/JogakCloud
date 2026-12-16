"""Small Android USB transport. No app installs or Android configuration changes."""
from __future__ import annotations

import hashlib
import re
import secrets
import shlex
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


def select_usb(listing: str) -> str:
    devices = []
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) < 3 or fields[1] != "device" or not any(x.startswith("usb:") for x in fields):
            continue
        devices.append(next((x.split(":", 1)[1] for x in fields if x.startswith("transport_id:")), ""))
    if len(devices) != 1 or not re.fullmatch(r"[0-9]+", devices[0]):
        raise ValueError("Connect one authorized USB phone and use current Android platform-tools")
    return devices[0]


def _read(command: list[str], timeout: int = 15) -> str:
    proc = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip()[:300] or f"adb returned {proc.returncode}")
    return proc.stdout.strip()


@dataclass(frozen=True)
class Device:
    transport: str
    model: str

    @property
    def adb(self):
        return ["adb", "-t", self.transport]

    @classmethod
    def connect(cls, expected_model: str | None = None) -> Device:
        identifier = select_usb(_read(["adb", "devices", "-l"]))
        cmd = ["adb", "-t", identifier, "shell", "-T", "getprop"]
        model = _read(cmd + ["ro.product.model"])
        if expected_model and expected_model != model:
            raise ValueError(f"Connected phone is {model}, expected {expected_model}")
        abi = _read(cmd + ["ro.product.cpu.abilist"]).split(",")
        if "arm64-v8a" not in abi:
            raise ValueError("This phone cannot run Android ARM64 programs")
        return cls(identifier, model)

    def shell(self, command: str, timeout: int = 15) -> str:
        return _read(self.adb + ["shell", "-T", command], timeout)

    @contextmanager
    def stage(self, archive: Path):
        """Pin to the same transport. Never reuse a path after a failed mkdir."""
        base = "/data/local/tmp/jogak-" + secrets.token_hex(12)
        sha = hashlib.sha256()
        with archive.open("rb") as src:
            while block := src.read(1024**2):
                sha.update(block)
        expected = sha.hexdigest()
        self.shell(f"umask 077 && mkdir -m 700 {base}")
        try:
            _read(self.adb + ["push", str(archive), base + "/payload.tar"], 90)
            checksum = self.shell(f"cd {base} && sha256sum payload.tar").split()
            if not checksum or checksum[0] != expected:
                raise RuntimeError("USB transfer checksum mismatch")
            self.shell(f"cd {base} && tar -xf payload.tar && rm payload.tar", 45)
            yield base
        finally:
            try:
                self.shell(f"rm -r -- {base} && test ! -e {base}", 20)
            except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
                raise RuntimeError(f"Check temporary folder on phone after reconnecting: {base}") from exc

    @staticmethod
    def launch(base: str, args: list[str], cpu: int | None, seconds: int | None) -> str:
        if not re.fullmatch(r"/data/local/tmp/jogak-[0-9a-f]{24}", base):
            raise ValueError("Invalid staging path")
        if cpu is not None and not 0 <= cpu <= 63:
            raise ValueError("Invalid CPU index")
        if seconds is not None and not 1 <= seconds <= 600:
            raise ValueError("Timeout must be between 1 and 600 seconds")
        env = ["env", "-i", "HOME=" + base, "TMPDIR=" + base, "PATH=/system/bin", "LC_ALL=C"]
        pin = [] if cpu is None else ["taskset", format(1 << cpu, "x")]
        limit = [] if seconds is None else ["timeout", "-k", "3", str(seconds)]
        command = env + pin + ["nice", "-n", "16"] + limit + args
        return f"cd {base} && umask 077 && exec " + shlex.join(command)

    def run(self, base: str, args: list[str], cpu: int | None, seconds: int) -> int:
        cmd = self.launch(base, args, cpu, seconds)
        return subprocess.run(self.adb + ["shell", "-T", cmd], stdin=subprocess.DEVNULL,
                              timeout=seconds + 15).returncode
