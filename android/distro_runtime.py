"""Package pinned Official Image ARM64 userlands and Termux's Android PRoot.

The three Termux SHA256 values come from the main aarch64 Packages index
authenticated with InRelease signer CC72CF8BA7DBFA0182877D045A897D96E57CF20C.
Packages.gz SHA-256: 5e9e49416ec3af219e3bb7dd8248088d47c902f35f24f6feab673f6ba8daf748.
The app never downloads executables. Every ELF is in its signed, read-only
native library directory. Only filesystem data and links go in assets.
"""
from __future__ import annotations
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import posixpath
import struct
import sys
import tarfile
import tempfile
from urllib.request import urlopen
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from jogak import registry
from mysql_runtime import _payload

BUILD = HERE / 'build'
CACHE = BUILD / 'distro'
# ARM64 platform manifest and its single gzip tar layer.
IMAGES = {
    'ubuntu': ('90aa95dc2dc1c90f4757324b71c82f19bcafc69e46b22ac44fa3aeef7541a563',
               'db78941d81a270f80f15ffc644e865daabc6aad876ce406accb07346f1eebd5d'),
    'debian': ('2c7d65beae867ab7d97e2dac88cd42dc17224fe1bc8e763c350bc2ce34962a1f',
               '7f1aa0b5c351d0542b2066749ed47608e5873bcdd1fd14f4df6f0a05cac02f8e'),
    'alpine': ('e233f2058b0628266762f745a2c17e623b418e0090f47d223909d1f9a7d4367e',
               'fea5b91588ca539ff8a89d7d5df6c6d65d6ab7bd89145ba57f32c302cf02ffbe'),
}
TERMUX = 'https://packages.termux.dev/apt/termux-main/pool/main/'
TOOLS = {
    'p/proot/proot_5.1.107.105_aarch64.deb': (
        116476, 'da329490a50b9708d3be17357013cb3cd1c20b84c1849b51d437cb19ea2b1439',
        {'bin/proot': 'libjcproot.so', 'libexec/proot/loader': 'libjcprootloader.so'}),
    'libt/libtalloc/libtalloc_2.6.0_aarch64.deb': (
        34444, '9e1a28ccd53d96cf3f45ee51275f006f642cada4ee551dc38a1a96d4978d753d',
        {'lib/libtalloc.so.2.6.0': 'libjctalloc.so'}),
    'liba/libandroid-shmem/libandroid-shmem_0.7_aarch64.deb': (
        7216, '0da3a24d558b93c92bcf8d611e0826a99ff96e396b148e6cdf33b47c47c57ff6',
        {'lib/libandroid-shmem.so': 'libandroid-shmem.so'}),
}
NATIVE = 'lib/arm64-v8a/'


def _arm64(data):
    if data[:7] != b'\x7fELF\x02\x01\x01' or data[18:20] != b'\xb7\x00':
        raise ValueError('Expected a little-endian ARM64 ELF')


def _tools(out):
    for url, (size, digest, files) in TOOLS.items():
        path = CACHE / Path(url).name
        if path.is_file() and not path.is_symlink() and path.stat().st_size == size:
            data = path.read_bytes()
        else:
            with urlopen(TERMUX + url, timeout=60) as response:
                data = response.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('Invalid Termux package ' + path.name)
        if not path.exists():
            with path.open('xb') as target:
                target.write(data)
        with tarfile.open(fileobj=io.BytesIO(_payload(data))) as t:
            prefix = './data/data/com.termux/files/usr/'
            for src, dest in files.items():
                m = t.getmember(prefix + src)
                if not m.isfile() or m.size > 2**20:
                    raise ValueError(src)
                data = t.extractfile(m).read()
                _arm64(data)
                out.writestr(NATIVE + dest, data)
            for m in t:
                if m.isfile() and m.name.startswith(prefix + 'share/doc/') and m.name.endswith('/copyright'):
                    out.writestr('assets/licenses/' + m.name.split('/')[-2] + '.txt', t.extractfile(m).read())


def _layer(name):
    manifest, layer = IMAGES[name]
    p = CACHE / layer
    if not registry._cached(p, 'sha256:' + layer, 64 << 20):
        result = registry.pull(name + '@sha256:' + manifest, CACHE)
        if result['layers'] != [p]:
            raise ValueError('Unexpected layer set')
    return p


def _target(path, target):
    # Use guest-relative links even when the original target is absolute.
    # Links never leave the staged tree when accessed from Android.
    parent = posixpath.dirname(path)
    absolute = posixpath.normpath(posixpath.join('/' + parent, target))
    return posixpath.relpath(absolute.lstrip('/') or '.', parent or '.')


def _image(out, name, seen):
    raw = io.BytesIO()
    raw.write(b'JCFS01')
    with tarfile.open(_layer(name), 'r:gz') as t:
        items = [m for m in t if m.name != '.']
        if len(items) > 12000 or sum(m.size for m in items) > 192 << 20:
            raise ValueError('Image too large')
        types = {m.name: m.isdir() for m in items}
        if len(types) != len(items):
            raise ValueError('Repeated image path')
        for m in items:
            p = PurePosixPath(m.name)
            if (not p.parts or p.is_absolute() or '..' in p.parts or str(p) != m.name
                    or p.name.startswith('.wh.') or not all(types.get(str(f), True) for f in p.parents)):
                raise ValueError(m.name)
            data = b''
            if m.isdir():
                kind = b'D'
            elif m.issym():
                kind = b'L'
                data = _target(m.name, m.linkname).encode()
            elif m.isfile() or m.islnk():
                if m.islnk() and not t.getmember(m.linkname).isfile():
                    raise ValueError(m.name)
                data = t.extractfile(m).read()
                if data.startswith(b'\x7fELF'):
                    _arm64(data)
                    lib = 'libfs' + hashlib.sha256(data).hexdigest()[:40] + '.so'
                    if lib not in seen:
                        out.writestr(NATIVE + lib, data)
                        seen.add(lib)
                    kind = b'L'
                    data = _target(m.name, '/.jogak/' + lib).encode()
                else:
                    kind = b'X' if m.mode & 0o111 else b'F'
            else:
                raise ValueError('Special file: ' + m.name)
            path = m.name.encode()
            raw.write(kind + struct.pack('>H', len(path)) + path + struct.pack('>I', len(data)) + data)
    raw.write(b'E')
    out.writestr('assets/distros/' + name + '.jcfs', raw.getvalue())
    print(name, len(items), 'entries', flush=True)


def prepare():
    CACHE.mkdir(parents=True, exist_ok=True)
    path = BUILD / 'distros.zip'
    # Only reuse a local build if the sources and complete bundle match.
    stamp = CACHE / 'bundle.sha256'
    source = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if path.is_file() and not path.is_symlink() and stamp.is_file():
        digest = source + ':' + hashlib.sha256(path.read_bytes()).hexdigest()
        if stamp.read_text() == digest:
            return path
    with tempfile.TemporaryDirectory(dir=BUILD) as directory:
        tmp = Path(directory) / 'distros.zip'
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=2) as out:
            _tools(out)
            seen = set()
            for name in IMAGES:
                _image(out, name, seen)
        tmp.replace(path)
    stamp.write_text(source + ':' + hashlib.sha256(path.read_bytes()).hexdigest())
    return path


def bundle(app):
    with zipfile.ZipFile(prepare()) as source:
        for name in source.namelist():
            if name in app.NameToInfo:
                if app.read(name) != source.read(name):
                    raise ValueError('Duplicate APK entry: ' + name)
                continue
            app.writestr(name, source.read(name))


if __name__ == '__main__':
    os.umask(0o077)
    print(prepare())
