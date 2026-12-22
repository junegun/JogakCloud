"""Stage Android's x86-64 QEMU host and PC firmware, without a guest image.

windows.lock.json is pinned to Termux main aarch64 Packages.gz, SHA-256
5e9e49416ec3af219e3bb7dd8248088d47c902f35f24f6feab673f6ba8daf748.
Its InRelease signer is CC72CF8BA7DBFA0182877D045A897D96E57CF20C.
Only regular files from an explicit firmware allowlist enter the PC runtime.
"""
import hashlib
import io
import json
from pathlib import Path
import tarfile

from mysql_runtime import _payload
from node_runtime import PREFIX, acquire, closure

HERE = Path(__file__).resolve().parent
LOCK = HERE / 'windows.lock.json'
CACHE = HERE / 'build' / 'wincache'
ENTRY = 'bin/qemu-system-x86_64'
FIRMWARE = {
    'bios-256k.bin': 262144,
    'bios.bin': 131072,
    'kvmvapic.bin': 9216,
    'vgabios.bin': 38912,
    'vgabios-stdvga.bin': 39424,
    'vgabios-cirrus.bin': 39424,
}


def _archives():
    pins = json.loads(LOCK.read_text())
    # The ARM VM probe uses most of the same libraries. Reuse those downloads
    # only if they match this profile's own size and SHA-256 pins.
    shared = {}
    for package, pin in pins.items():
        if package.startswith('qemu-'):
            continue
        path = CACHE.parent / 'qemucache' / Path(pin['Filename']).name
        if (path.is_file() and not path.is_symlink() and path.stat().st_size == pin['Size']
                and hashlib.sha256(path.read_bytes()).hexdigest() == pin['SHA256']):
            shared[package] = path
    return acquire({k: v for k, v in pins.items() if k not in shared}, CACHE) | shared


def _firmware(deb):
    wanted = {PREFIX + 'share/qemu/' + name: size for name, size in FIRMWARE.items()}
    files = {}
    with tarfile.open(fileobj=io.BytesIO(_payload(deb.read_bytes()))) as archive:
        for member in archive:
            name = member.name.removeprefix('./')
            if name not in wanted:
                continue
            rel = name[len(PREFIX):]
            if not member.isfile() or member.size != wanted[name] or rel in files:
                raise ValueError('Invalid QEMU firmware: ' + rel)
            data = archive.extractfile(member).read()
            if len(data) != member.size:
                raise ValueError('Incomplete QEMU firmware: ' + rel)
            files[rel] = data
    if len(files) != len(wanted):
        raise ValueError('Missing QEMU PC firmware')
    return files


def add(add):
    archives = _archives()
    firmware = _firmware(archives.pop('qemu-common'))
    files = closure(archives, ENTRY)
    for name, data in (files | firmware).items():
        add('windows', 'pc/' + name, data)


if __name__ == '__main__':
    add(lambda group, name, data: print(group, name, len(data)))
