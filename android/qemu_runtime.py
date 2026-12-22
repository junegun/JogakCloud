"""Android-native headless ARM64 QEMU for the bundled UEFI probe.

The lock includes only packages supplying ELF files in the executable's
transitive DT_NEEDED closure. Termux main aarch64 Packages.gz SHA-256:
5e9e49416ec3af219e3bb7dd8248088d47c902f35f24f6feab673f6ba8daf748.
InRelease verified against CC72CF8BA7DBFA0182877D045A897D96E57CF20C.
No Termux app, installer scripts or system-wide package installation.
"""
import json
from pathlib import Path
from node_runtime import acquire, closure

HERE = Path(__file__).resolve().parent
LOCK = HERE / 'qemu.lock.json'
CACHE = HERE / 'build' / 'qemucache'
ENTRY = 'bin/qemu-system-aarch64'


def add(add):
    files = closure(acquire(json.loads(LOCK.read_text()), CACHE), ENTRY)
    for name, data in files.items():
        add('probe', 'qemu/' + name, data)


if __name__ == '__main__':
    add(lambda group, name, data: print(group, name, len(data)))
