"""Select the Android/ARM64 build of Node LTS for the offline catalog.

node.lock.json pins packages from the Termux main aarch64 Packages.gz with
SHA256 ec418b7b1344652ac68fd4e872a36080b4bc119ad740dbe1f99668fa291421bc.
Its InRelease signer is CC72CF8BA7DBFA0182877D045A897D96E57CF20C.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
import posixpath
import re
import sys
import tarfile
import tempfile
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
LOCK = HERE / 'node.lock.json'
CACHE = HERE / 'build' / 'nodecache'
BASE = 'https://packages.termux.dev/apt/termux-main/'
PREFIX = 'data/data/com.termux/files/usr/'
sys.path.insert(0, str(HERE.parent))
from jogak.elf import inspect_elf
from mysql_runtime import _payload


def acquire(packages, cache):
    """Return only size- and digest-matched Debian packages. Never run installer scripts."""
    cache = Path(cache)
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)

    def fetch(item):
        name, pin = item
        url, size, digest = pin['Filename'], int(pin['Size']), pin['SHA256']
        if (not re.fullmatch(r'pool/main/[A-Za-z0-9+_./:~-]+[.]deb', url)
                or '..' in url or not 0 < size <= 256 << 20):
            raise ValueError('Invalid package pin for ' + name)
        dest = cache / Path(url).name
        if (dest.is_file() and not dest.is_symlink() and dest.stat().st_size == size
                and hashlib.sha256(dest.read_bytes()).hexdigest() == digest):
            return name, dest
        with urlopen(BASE + url, timeout=65) as response:
            data = response.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('Invalid package: ' + name)
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            verified = Path(temp) / 'verified.deb'
            verified.write_bytes(data)
            verified.replace(dest)
        return name, dest

    with ThreadPoolExecutor(max_workers=4) as workers:
        return dict(workers.map(fetch, packages.items()))


# Android NDK public system libraries supplied by the device.
_SYSTEM = {'libc.so', 'libm.so', 'libdl.so', 'liblog.so', 'libandroid.so',
           'libOpenSLES.so', 'libEGL.so', 'libGLESv2.so', 'libGLESv3.so',
           'libvulkan.so', 'libjnigraphics.so', 'libmediandk.so', 'libaaudio.so'}


def closure(archives, entry):
    """Resolve one executable and its transitive DT_NEEDED set with exact SONAMEs."""
    files, aliases = {}, {}
    for deb in archives.values():
        with tarfile.open(fileobj=io.BytesIO(_payload(Path(deb).read_bytes()))) as archive:
            for m in archive:
                name = m.name.removeprefix('./')
                if not name.startswith(PREFIX):
                    continue
                path = name[len(PREFIX):]
                if path != entry and not re.fullmatch(r'lib/(?:pulseaudio/)?[a-zA-Z0-9.+_-]+[.]so[.a-zA-Z0-9_-]*', path):
                    continue
                if m.issym() or m.islnk():
                    link = m.linkname.removeprefix('./')
                    if link.startswith('/' + PREFIX):
                        dest = link[1+len(PREFIX):]
                    elif m.islnk() and link.startswith(PREFIX):
                        dest = link[len(PREFIX):]
                    else:
                        dest = posixpath.normpath(posixpath.join(posixpath.dirname(path), link))
                    aliases[path] = dest
                elif m.isfile() and m.size <= 256 << 20:
                    files[path] = archive.extractfile(m).read()

    result, pending = {}, [entry]
    # Never materialize untrusted filenames or symlinks on the build host.
    with tempfile.TemporaryDirectory(dir=Path(next(iter(archives.values()))).parent) as td:
        scratch = Path(td) / 'arm64'
        while pending:
            name = pending.pop()
            if name in result:
                continue
            target = name
            for _ in range(16):
                if target not in aliases:
                    break
                target = aliases[target]
            if target not in files:
                raise ValueError('Missing Termux dependency ' + name)
            data = files[target]
            scratch.write_bytes(data)
            meta = inspect_elf(scratch)
            if name == entry and meta.interpreter != '/system/bin/linker64':
                raise ValueError('Not a native Android executable: ' + name)
            result[name] = data
            pending.extend('lib/' + lib for lib in meta.needed if lib not in _SYSTEM)
    return result


def add(add):
    files = closure(acquire(json.loads(LOCK.read_text()), CACHE), 'bin/node')
    for path, data in files.items():
        add('node', 'termux/' + path, data)


if __name__ == '__main__':
    add(lambda group, path, data: print(group, path, len(data)))
