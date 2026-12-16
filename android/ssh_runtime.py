"""Build a signed-package-only, single-session Android SSH endpoint."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

_SOURCE = Path(__file__).resolve().parent / "ssh"
_CACHE = _SOURCE.parent / "build" / "ssh"


def binary():
    digest = hashlib.sha256()
    for path in [Path(__file__), _SOURCE / "go.mod", _SOURCE / "go.sum", *sorted(_SOURCE.glob("*.go"))]:
        digest.update(path.name.encode() + b"\0" + path.read_bytes())
    _CACHE.mkdir(mode=0o700, exist_ok=True, parents=True)
    target = _CACHE / (digest.hexdigest() + ".so")
    if not target.exists():
        go = shutil.which("go")
        if not go:
            raise RuntimeError("Install Go 1.26+ on PATH to build the Android SSH endpoint")
        env = dict(os.environ, GOOS="android", GOARCH="arm64", CGO_ENABLED="0",
                   GOWORK="off", GOTOOLCHAIN="local", GOFLAGS="")
        with tempfile.TemporaryDirectory(dir=_CACHE) as tmp:
            out = Path(tmp) / "endpoint"
            subprocess.run([go, "build", "-mod=readonly", "-trimpath", "-buildvcs=false",
                            "-ldflags=-s -w -buildid=", "-o", out, "."],
                           cwd=_SOURCE, env=env, check=True)
            out.replace(target)
    if target.is_symlink() or not target.is_file():
        raise ValueError("Invalid SSH endpoint")
    blob = target.read_bytes()
    if not (blob.startswith(b"\x7fELF\x02\x01\x01") and blob[16:20] == b"\x03\x00\xb7\x00"
            and b"/system/bin/linker64\0" in blob):
        raise ValueError("Expected an Android arm64 PIE executable")
    return blob


def package(app):
    app.writestr("lib/arm64-v8a/libjogakssh.so", binary())
    for path in sorted(_SOURCE.glob("LICENSE.*")):
        app.write(path, "assets/ssh/" + path.name)
