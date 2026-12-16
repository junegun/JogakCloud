"""Derive a fixed byte map for a full signed APK from SHA-256 pinned inputs.

Setup accepts no paths, commands or code from the downloaded archives. It reads
only these ranges, after verifying the entire compressed input. Never attach
the build directory, the full APK or its cache to a release.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import tarfile
from zipfile import ZIP_STORED, ZipFile

import build
import catalog_fetch
import distro_runtime
import mysql_runtime
import node_runtime
import windows_runtime
from jogak import mysql, nginx, postgres, registry, service


def digest(path):
    h = sha256()
    with path.open('rb') as stream:
        while block := stream.read(1024 * 1024):
            h.update(block)
    return h.digest()


@dataclass(frozen=True)
class Source:
    url: str
    path: Path
    offset: int
    kind: int  # 1=gzip layer, 2=xz in deb, 3=gzip data member in Alpine
    checksum: bytes


def inputs():
    cache = Path.home() / '.cache/jogak'
    for profile in (nginx, service, postgres, mysql):
        repo = profile.IMAGE.split('@')[0]
        image = registry.pull(profile.IMAGE, cache,
                              only_layers=mysql._LAYERS if profile is mysql else None)
        for path in image['layers']:
            yield layer(repo, path)
    for repo in distro_runtime.IMAGES:
        yield layer(repo, distro_runtime._layer(repo))

    def deb(url, path, expected):
        data = path.read_bytes()
        payload = mysql_runtime._payload(data)
        assert payload.startswith(b'\xfd7zXZ\0')
        offset = data.index(payload)
        return Source(url, path, offset, 2, bytes.fromhex(expected))

    for name, (_, checksum, _) in distro_runtime.TOOLS.items():
        yield deb(distro_runtime.TERMUX + name,
                  distro_runtime.CACHE / Path(name).name, checksum)
    yield deb(mysql_runtime._URL, build.BUILD / mysql_runtime._PACKAGE, mysql_runtime._SHA256)
    for lock, cache_name in [('node', 'nodecache'), ('qemu', 'qemucache'), ('windows', 'wincache')]:
        pins = json.loads((build.HERE / (lock + '.lock.json')).read_bytes())
        paths = (windows_runtime._archives() if lock == 'windows'
                 else node_runtime.acquire(pins, build.BUILD / cache_name))
        for name, path in paths.items():
            pin = pins[name]
            yield deb(node_runtime.BASE + pin['Filename'], path, pin['SHA256'])
    pins = json.loads(catalog_fetch.LOCK.read_bytes())
    for name, path in catalog_fetch.acquire().items():
        data = path.read_bytes()
        _, tail = catalog_fetch.member(data)
        _, content = catalog_fetch.member(tail)
        pin = pins[name]
        url = f"{catalog_fetch.ORIGIN}/{pin['area']}/aarch64/{path.name}"
        yield Source(url, path, len(data) - len(content), 3, bytes.fromhex(pin['sha256']))


def layer(repo, path):
    return Source('https://registry-1.docker.io/v2/library/' + repo + '/blobs/sha256:' + path.name,
                  path, 0, 1, bytes.fromhex(path.name))


def targets(apk):
    """Every upstream byte must have an authenticated input, including file data in JCFS."""
    wanted = defaultdict(list)
    with ZipFile(apk) as z, apk.open('rb') as src:
        runtime = json.loads(z.read('assets/runtime.json'))
        extras = json.loads(z.read('assets/extras.json'))
        own = {runtime['postgres'][s] for s in ('bin/postgres', 'lib/android.so')}
        own.update([extras['java']['lib/javahome.so'], extras['probe']['probe.img']])
        own.update('lib/arm64-v8a/liblaunch' + n + '.so' for n in ('node', 'java', 'python'))
        own.add('lib/arm64-v8a/libjogakssh.so')
        for entry in z.infolist():
            name = entry.filename
            if name in own or not name.startswith(('lib/', 'assets/distros/', 'assets/extras/',
                                                     'assets/files/', 'assets/licenses/')):
                continue
            if entry.compress_type != ZIP_STORED:
                raise ValueError('Use the setup build for stored payloads')
            src.seek(entry.header_offset + 26)
            start = entry.header_offset + 30 + sum(struct.unpack('<HH', src.read(4)))
            data = z.read(entry)
            if name.startswith('assets/distros/'):
                reader = BytesIO(data)
                if reader.read(6) != b'JCFS01':
                    raise ValueError(name)
                while (kind := reader.read(1)) != b'E':
                    key = reader.read(int.from_bytes(reader.read(2), 'big')).decode()
                    size = int.from_bytes(reader.read(4), 'big')
                    pos = start + reader.tell()
                    body = reader.read(size)
                    if kind in (b'X', b'F') and size:
                        wanted[sha256(body).digest()].append((pos, size, key))
                    elif kind not in (b'X', b'F', b'D', b'L'):
                        raise ValueError(name)
                if reader.tell() != len(data):
                    raise ValueError(name)
            elif data:
                wanted[sha256(data).digest()].append((start, len(data), name))
    return wanted


def locate(wanted):
    found = {}
    seen = set()
    # Distro files may have the same digest as an individual package file.
    for s in inputs():
        if s.checksum in seen:
            continue
        seen.add(s.checksum)
        if digest(s.path) != s.checksum:
            raise ValueError('Source changed: ' + s.path.name)
        ranges = []
        with s.path.open('rb') as stream:
            stream.seek(s.offset)
            with tarfile.open(fileobj=stream, mode='r|xz' if s.kind == 2 else 'r|gz') as tar:
                for f in tar:
                    if not f.isfile() or not f.size:
                        continue
                    data = tar.extractfile(f).read()
                    matches = wanted.pop(sha256(data).digest(), [])
                    if matches:
                        if any(n != f.size for _, n, _ in matches):
                            raise ValueError('Inconsistent size')
                        ranges.append((f.offset_data, f.size, [start for start, _, _ in matches]))
        if ranges:
            found[s] = ranges
    if wanted:
        raise ValueError(f'Unmapped input count {len(wanted)}: {list(wanted.values())[:6]}')
    return found


def generate(apk, folder):
    found = locate(targets(apk))
    total = sum(s.path.stat().st_size for s in found)
    size = apk.stat().st_size
    checksum = digest(apk)
    dests = []
    with (folder / 'plan.bin').open('wb') as out:
        out.write(struct.pack('>4sQ32sQI', b'JCS1', size, checksum, total, len(found)))
        for s, ranges in found.items():
            url = s.url.encode('ascii')
            out.write(struct.pack('>H', len(url)) + url)
            out.write(struct.pack('>Q32sIBI', s.path.stat().st_size, s.checksum,
                                  s.offset, s.kind, len(ranges)))
            for start, n, positions in ranges:
                out.write(struct.pack('>III', start, n, len(positions)))
                for pos in positions:
                    out.write(struct.pack('>I', pos))
                    dests.append((pos, n))
    # Only own program and metadata (including ZIP layout, file list and signature).
    with (folder / 'template.bin').open('wb') as out, apk.open('rb') as src:
        cursor = 0
        for start, n in sorted(dests) + [(size, 0)]:
            if start < cursor or start + n > size:
                raise ValueError('Range overlap')
            if cursor != start:
                out.write(struct.pack('>II', cursor, start - cursor))
                src.seek(cursor)
                out.write(src.read(start - cursor))
            cursor = start + n
        out.write(struct.pack('>II', 0, 0))
    print('Full APK SHA-256:', checksum.hex(), 'size:', size)
    print('Verified inputs:', len(found), 'download bytes:', total, 'ranges:', len(dests))
    # Private build-only fixture. The mobile package never includes cache paths.
    (folder / 'host-inputs.txt').write_text(''.join(f'{s.checksum.hex()} {s.path}\n' for s in found))


if __name__ == '__main__':
    generate(build.BUILD / 'JogakCloud.apk', build.BUILD)
