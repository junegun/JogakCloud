"""Disposable Oracle MySQL 8.4 service for the pinned ARM64 image."""
from __future__ import annotations

import gzip
import hashlib
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile

from .elf import Plan, inside, inspect_elf
from .layers import _BoundedTar


IMAGE = "mysql@sha256:499bc21f390219c18d05b092c84d667bbcc1dcad282fbdf5a467b90e2cf092f6"

# The Oracle Linux base contains device nodes and case-colliding names. Select
# regular files from the two exact layers containing the server and its runtime.
# The top mysqlsh layer is not needed. Do not resolve archive links on the Mac.
_LAYERS = (
    "6ac34b1bff8e77aeed4f496c3ad378a102cb887afd504337ef2e502151e4eded",
    "c83a93add32a02b0399a90e83619b7a37160f349405013981005f3aecf9f7ff8",
)
_LOADER = "ld-linux-aarch64.so.1"
_FILES = {
    "usr/sbin/mysqld": "bin/mysqld",
    "usr/lib/" + _LOADER: "lib/" + _LOADER,
    "usr/lib64/libc.so.6": "lib/libc.so.6",
    "usr/lib64/libm.so.6": "lib/libm.so.6",
    "usr/lib64/libgcc_s-11-20240719.so.1": "lib/libgcc_s.so.1",
    "usr/lib64/libstdc++.so.6.0.29": "lib/libstdc++.so.6",
    "usr/lib64/libaio.so.1.0.1": "lib/libaio.so.1",
    "usr/lib64/libcrypto.so.3.5.10": "lib/libcrypto.so.3",
    "usr/lib64/libssl.so.3.5.10": "lib/libssl.so.3",
    "usr/lib64/libz.so.1.2.11": "lib/libz.so.1",
    "usr/lib64/mysql/private/libprotobuf-lite.so.24.4.0": "lib/libprotobuf-lite.so.24.4.0",
    "usr/share/mysql-8.4/english/errmsg.sys": "share/english/errmsg.sys",
}
_ABSL = re.compile(r"usr/lib64/mysql/private/(libabsl_[a-z0-9_]+\.so)")
_CHARSET = re.compile(r"usr/share/mysql-8\.4/(charsets/[A-Za-z0-9_-]+\.xml)")


def _target(member: str) -> str | None:
    if match := _ABSL.fullmatch(member):
        return "lib/" + match[1]
    if match := _CHARSET.fullmatch(member):
        return "share/" + match[1]
    return _FILES.get(member)


def unpack(layers: list[Path], root: Path):
    """Extract an allowlist for this digest only. The destination must be new."""
    root.mkdir(mode=0o700)
    available = {p.name: p for p in layers}
    for digest in _LAYERS:
        if digest not in available:
            raise ValueError("Missing pinned MySQL layer")
        with available[digest].open("rb") as raw:
            sha = hashlib.sha256()
            while block := raw.read(1024**2):
                sha.update(block)
            if sha.hexdigest() != digest:
                raise ValueError("Unexpected MySQL layer digest")
            raw.seek(0)
            with gzip.GzipFile(fileobj=raw) as stream, tarfile.open(
                fileobj=_BoundedTar(stream, 256 * 1024**2), mode="r:"
            ) as archive:
                for entry in archive:
                    target = _target(entry.name)
                    if not target:
                        continue
                    if entry.type != tarfile.REGTYPE or entry.sparse is not None or not 0 < entry.size < 64 * 1024**2:
                        raise ValueError(f"Unexpected MySQL file: {entry.name}")
                    dest = root / target
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(entry) as src, dest.open("xb") as dst:
                        shutil.copyfileobj(src, dst, length=64 * 1024)


def plan(root: Path) -> Plan:
    """Bind the server's complete DT_NEEDED graph to image-local glibc."""
    exe = "bin/mysqld"
    loader = "lib/" + _LOADER
    files = {}
    todo = [exe, loader]
    while todo:
        name = todo.pop()
        if name in files:
            continue
        path = inside(root, "/" + name)
        meta = inspect_elf(path)
        if name == exe and meta.interpreter != "/" + loader:
            raise ValueError("Unexpected MySQL ELF interpreter")
        files[name] = path
        todo.extend("lib/" + lib for lib in meta.needed)
    messages = "share/english/errmsg.sys"
    files[messages] = inside(root, "/" + messages)
    for charset in (root / "share/charsets").glob("*.xml"):
        key = "share/charsets/" + charset.name
        files[key] = inside(root, "/" + key)
    command = ["./" + loader, "--inhibit-cache", "--library-path", "./lib", "./" + exe]
    return Plan(files, {"mysqld": command})


_SCRIPT = r"""
set -eu
umask 077
IFS= read -r -t 10 secret
test "${#secret}" -eq 64
case "$secret" in *[!0-9a-f]*) exit 1 ;; esac
mkdir data tmp
export TZ=UTC0 OPENSSL_CONF=/dev/null MALLOC_ARENA_MAX=2
pid=
cleanup() {
    trap - EXIT HUP INT TERM
    if [ -n "$pid" ]; then
        kill -TERM "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
    rm -f init.sql
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
failure() {
    echo 'MySQL startup failed.' >&2
    grep -E '\[ERROR\]|error while loading shared libraries' "$1" |
        sed -E 's/[0-9a-f]{64}/[redacted]/g' | tail -n 5 >&2
    exit 1
}
# An empty socket disables the Unix listener. Only loopback TLS is required.
set -- --no-defaults --basedir="$PWD" --datadir="$PWD/data" --tmpdir="$PWD/tmp" \
    --socket= --pid-file="$PWD/mysql.pid" --plugin-dir="$PWD/lib" \
    --character-sets-dir="$PWD/share/charsets" --lc-messages-dir="$PWD/share" \
    --bind-address=127.0.0.1 --port="$1" --mysqlx=OFF --skip-name-resolve \
    --secure-file-priv=NULL --local-infile=OFF --require-secure-transport=ON \
    --skip-log-bin --performance-schema=OFF --max-connections=8 --table-open-cache=64 \
    --innodb-buffer-pool-size=32M --innodb-redo-log-capacity=16M \
    --innodb-use-native-aio=OFF --innodb-flush-method=fsync
@SERVER@ "$@" --initialize </dev/null >bootstrap.log 2>&1 &
pid=$!
if ! wait "$pid"; then
    pid=
    failure bootstrap.log
fi
pid=
rm -f bootstrap.log
{
    echo 'CREATE DATABASE jogak;'
    printf "CREATE USER 'jogak'@'127.0.0.1' IDENTIFIED BY '%s' REQUIRE SSL;\n" "$secret"
    echo "GRANT ALL PRIVILEGES ON jogak.* TO 'jogak'@'127.0.0.1';"
} >init.sql
unset secret
@SERVER@ "$@" --init-file="$PWD/init.sql" </dev/null >server.log 2>&1 &
pid=$!
attempt=0
while [ "$attempt" -lt 150 ]; do
    kill -0 "$pid" 2>/dev/null || break
    if grep -q 'ready for connections' server.log; then
        rm -f init.sql
        echo "READY $pid"
        while IFS= read -r -t 15 pulse; do
            test "$pulse" = tick || exit 0
            kill -0 "$pid" 2>/dev/null || exit 1
        done
        exit 0
    fi
    sleep 0.2
    attempt=$((attempt + 1))
done
failure server.log
"""


def script(payload: Plan) -> str:
    return _SCRIPT.replace("@SERVER@", shlex.join(payload.commands["mysqld"]))


def _run(port: int, password: str, args: list[str], *, check: bool):
    if len(args) > 1 or (args and args[0].startswith("-")):
        raise ValueError("Supply one quoted SQL query or no arguments")
    if not 1 <= port <= 65535 or not re.fullmatch("[0-9a-f]{64}", password):
        raise ValueError("Invalid JogakCloud MySQL session")
    # A private short-lived option file works with MySQL 9 clients as well.
    with tempfile.NamedTemporaryFile(mode="w", prefix="jogak-", suffix=".cnf") as config:
        config.write(f"[client]\npassword={password}\n")
        config.flush()
        command = ["mysql", "--defaults-file=" + config.name, "--no-login-paths",
                   "--protocol=TCP", "--host=127.0.0.1", f"--port={port}",
                   "--user=jogak", "--database=jogak", "--ssl-mode=REQUIRED",
                   "--connect-timeout=5", "--local-infile=0"]
        if args:
            command.extend(["--batch", "--skip-column-names", "--binary-mode", "--execute=" + args[0]])
        env = {k: v for k, v in os.environ.items() if not k.startswith("MYSQL_")}
        if check:
            return subprocess.run(command, env=env, capture_output=True, timeout=10)
        return subprocess.run(command, env=env)


def client(port: int, password: str, args: list[str]) -> int:
    return _run(port, password, args, check=False).returncode


def probe(port: int, password: str) -> None:
    result = _run(port, password, ["SELECT 1"], check=True)
    if result.returncode or result.stdout.strip() != b"1":
        raise RuntimeError("MySQL did not confirm SELECT 1 over the authenticated USB connection")
