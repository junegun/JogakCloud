"""Bundle the Android-compatible Termux glibc build with Oracle's MySQL.

Termux glibc repository and build recipe:
https://github.com/termux/glibc-packages/tree/main/gpkg/glibc
The SHA-256 pin comes from the aarch64 Packages index authenticated by the
Termux glibc InRelease signed by CC72CF8BA7DBFA0182877D045A897D96E57CF20C.
"""
import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
from urllib.request import urlopen

_PACKAGE = "glibc_2.44_aarch64.deb"
_URL = "https://packages.termux.dev/apt/termux-glibc/pool/stable/g/glibc/" + _PACKAGE
_SIZE = 9_813_364
_SHA256 = "5392d254e84c436e96783bcb6ffffe429d6b24c7ad00490f23f06f66c4769fb6"
_LIBRARIES = ("lib/ld-linux-aarch64.so.1", "lib/libc.so.6", "lib/libm.so.6")


def _package():
    cache = Path(__file__).resolve().parent / "build" / _PACKAGE
    if cache.is_file() and not cache.is_symlink() and cache.stat().st_size == _SIZE:
        data = cache.read_bytes()
        if hashlib.sha256(data).hexdigest() == _SHA256:
            return data
    with urlopen(_URL, timeout=60) as response:
        data = response.read(_SIZE + 1)
    if len(data) != _SIZE or hashlib.sha256(data).hexdigest() != _SHA256:
        raise ValueError("Unexpected Termux glibc package size or SHA-256 digest")
    cache.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache.parent) as work:
        path = Path(work) / "verified.deb"
        path.write_bytes(data)
        path.replace(cache)
    return data


def _payload(deb):
    """Read a Debian archive in memory without installing or executing it."""
    if not deb.startswith(b"!<arch>\n"):
        raise ValueError("Invalid Termux Debian archive")
    offset = 8
    while offset + 60 <= len(deb):
        header = deb[offset:offset + 60]
        size = int(header[48:58])
        offset += 60
        if header[58:] != b"`\n" or size < 0 or offset + size > len(deb):
            raise ValueError("Invalid Debian member header")
        if header[:16].rstrip(b"/ ").startswith(b"data.tar."):
            return deb[offset:offset + size]
        offset += size + (size & 1)
    raise ValueError("Missing data.tar in glibc package")


def prepare(files: dict, tmp: Path):
    """Replace one matched glibc set. Leave all Oracle MySQL executables intact."""
    if not all(key in files for key in _LIBRARIES):
        raise ValueError("Unexpected MySQL runtime")
    names = {"data/data/com.termux/files/usr/glibc/" + key: key for key in _LIBRARIES}
    found = {}
    with tarfile.open(fileobj=io.BytesIO(_payload(_package())), mode="r:*") as package:
        for member in package:
            key = names.get(member.name.removeprefix("./"))
            if not key:
                continue
            if key in found or not member.isfile() or not 0 < member.size < 8 * 1024**2:
                raise ValueError("Invalid glibc library")
            with package.extractfile(member) as source:
                data = source.read()
            if data[:7] != b"\x7fELF\x02\x01\x01" or data[18:20] != b"\xb7\x00":
                raise ValueError("Expected AArch64 ELF library")
            dest = tmp / Path(key).name
            with dest.open("xb") as output:
                output.write(data)
            found[key] = dest
    if found.keys() != set(_LIBRARIES):
        raise ValueError("Incomplete Termux glibc runtime")
    files.update(found)
