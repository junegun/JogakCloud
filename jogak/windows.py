"""USB control for the offline Windows Server x64 hardware profile.

The check uses a paused empty machine. Booting always requires a deliberate
second command and the owner's BIOS-bootable x64 Windows Server media or a
previously created server disk. No Windows files or product keys are bundled.
"""
from __future__ import annotations

import argparse
import re

from . import ssh


def digest(value: str) -> str:
    if not re.fullmatch(r"[0-9A-Fa-f]{64}", value):
        raise argparse.ArgumentTypeError("Expected the ISO's 64-character SHA-256 digest.")
    return value.lower()


def register(tasks):
    group = tasks.add_parser("windows", help="check or launch the x64 Windows Server profile over USB")
    actions = group.add_subparsers(dest="action", required=True)
    actions.add_parser("check", help="exercise QEMU with no guest and inspect phone resources and media")
    boot = actions.add_parser("boot", help="start an offline 2 GiB VM with the USB QEMU monitor")
    source = boot.add_mutually_exclusive_group()
    source.add_argument("--disk", action="store_true", help="boot an existing private server disk without ISO")
    source.add_argument("--sha256", type=digest, help="verify WindowsServer.iso against a trusted SHA-256 digest")


# Both commands run inside the app's Android shell with HOME=files/workspace.
# Use only fixed filenames. Explicit raw mode disables disk-format auto-detection.
_COMMON = r'''
set -eu
set -f
umask 077
fail() { echo "$1" >&2; exit 1; }
pc="$JOGAK_TOOLS/pc"
qemu="$pc/bin/qemu-system-x86_64"
rom="$pc/share/qemu"
iso="$HOME/WindowsServer.iso"
store="$JOGAK_TOOLS/../windows"
disk="$store/server-x64.raw"
size=51539607552
[ -x "$qemu" ] && [ -r "$rom/bios-256k.bin" ] && [ -r "$rom/vgabios-stdvga.bin" ] ||
    fail 'Install the PC profile first with jogak install windows.'
cd "$HOME"
unsigned() { case "$1" in ''|*[!0-9]*) return 1;; *) return 0;; esac; }

resources() {
    ram=0
    while read -r field value unit; do
        if [ "$field" = MemAvailable: ]; then ram="$value"; break; fi
    done < /proc/meminfo
    set -- $(df -k "$HOME" | tail -n 1)
    free_kb=$(echo "$4" | tr -d ,)
    unsigned "$ram" && unsigned "$free_kb" || fail 'Cannot read available RAM and storage.'
    echo "Available RAM $((ram/1024)) MiB, free storage $((free_kb/1024)) MiB."
}

# Recognize standard Windows Server x64 DVDs. This checks format and platform,
# not provenance. The optional --sha256 checks the owner's trusted media hash.
read_iso() { dd if="$iso" bs=1 skip="$1" count="$2" 2>/dev/null; }
hex() { read_iso "$1" "$2" | od -An -tx1 | tr -d ' \n'; }
le32() { read_iso "$1" 4 | od -An -tu4 | tr -d ' \n'; }
media() {
    [ ! -L "$iso" ] && [ -f "$iso" ] && [ -r "$iso" ] || return 1
    bytes=$(stat -c %s "$iso") || return 1
    # Android mksh can use 32-bit arithmetic even for 64-bit executables.
    # Split decimal bytes into high and low digits before dividing by 2048.
    unsigned "$bytes" && [ "${#bytes}" -ge 10 ] && [ "${#bytes}" -le 11 ] || return 1
    high=${bytes%??????}
    low=$((1${bytes#"$high"} - 1000000))
    tail_bytes=$(((high%32)*1000000 + low))
    sectors=$(((high/32)*15625 + tail_bytes/2048))
    [ "$sectors" -ge 524288 ] && [ "$((tail_bytes%2048))" -eq 0 ] || return 1
    [ "$(hex 32768 7)" = 01434430303101 ] && [ "$(hex 34816 7)" = 00434430303101 ] || return 1
    label=$(read_iso 32808 32 | tr -cd 'A-Za-z0-9_-' | tr 'a-z' 'A-Z')
    case "$label" in *SSS*X64*|*SERVER*X64*|*X64*SERVER*) ;; *) return 1;; esac
    [ "$(read_iso 34823 23)" = 'EL TORITO SPECIFICATION' ] || return 1
    catalog=$(le32 34887)
    unsigned "$catalog" && [ "$catalog" -gt 17 ] && [ "$catalog" -lt "$sectors" ] &&
        [ "$catalog" -lt 1048576 ] || return 1
    [ "$(hex $((catalog*2048)) 2)" = 0100 ] &&
        [ "$(hex $((catalog*2048+30)) 3)" = 55aa88 ] || return 1
    loader=$(le32 $((catalog*2048+40)))
    unsigned "$loader" && [ "$loader" -gt 17 ] && [ "$loader" -lt "$sectors" ] || return 1
    dd if="$iso" bs=2048 skip="$loader" count=4 2>/dev/null | grep -aiqE 'bootmgr|cdboot'
}

disk_ok() {
    [ ! -L "$store" ] && [ -d "$store" ] && [ ! -L "$disk" ] && [ -f "$disk" ] &&
        [ "$(stat -c %h "$disk")" = 1 ] && [ "$(stat -c %s "$disk")" = "$size" ]
}

space_ok() {
    used=0
    if disk_ok; then
        set -- $(du -k "$disk")
        used=$1
        unsigned "$used" || return 1
    fi
    # 48 GiB remaining growth plus 1 GiB of phone storage, in KiB.
    [ "$((free_kb+used))" -ge 51380224 ]
}

set -- "$qemu" -L "$rom" -bios "$rom/bios-256k.bin" -machine pc -cpu max \
    -accel tcg,thread=single,tb-size=8 -smp 1 -no-user-config -nodefaults -device VGA \
    -display none -nic none -serial none -parallel none
'''

_CHECK = r'''
resources
if media; then
    echo 'WindowsServer.iso present, recognized x64 Server BIOS media. Verify source before use.'
elif [ -e "$iso" ] || [ -L "$iso" ]; then
    echo 'WindowsServer.iso present, missing required x64 Server or BIOS boot markers.'
else
    echo 'WindowsServer.iso missing. Upload owner-provided x64 Server media via jogak sftp.'
fi
if disk_ok; then echo 'Existing 48 GiB private disk found.'
else echo 'No valid private disk.'; fi
if [ "$ram" -lt 3145728 ]; then echo 'Boot blocked: less than 3072 MiB available RAM.'; fi
if ! space_ok; then echo 'Boot blocked: not enough space for disk growth and 1 GiB reserve.'; fi
echo 'Testing a paused empty x86-64 PC with 192 MiB. No guest OS attached.'
result=$(
    printf '%s\n' '{"execute":"qmp_capabilities"}' '{"execute":"query-status"}' \
        '{"execute":"query-target"}' '{"execute":"query-cpus-fast"}' '{"execute":"quit"}' |
    timeout 30 env LD_LIBRARY_PATH="$pc/lib" "$@" -m 192M -S -qmp stdio
) || fail 'QEMU failed to initialize or timed out.'
printf '%s\n' "$result"
has() { printf '%s\n' "$result" | grep -Eq "$1"; }
has '"status"[[:space:]]*:[[:space:]]*"(prelaunch|paused)"' &&
    has '"arch"[[:space:]]*:[[:space:]]*"x86_64"' &&
    has '"cpu-index"[[:space:]]*:[[:space:]]*0' &&
    ! has '"error"[[:space:]]*:' || fail 'Incomplete QMP hardware check.'
echo 'QEMU x86-64 PC check passed. Windows was not started.'
'''

_BOOT = r'''
[ ! -L "$store" ] || fail 'Unsafe private disk directory.'
if [ "$disk_only" = 1 ]; then
    disk_ok || fail 'No existing private server disk to boot.'
    set -- "$@" -boot order=c
else
    media || fail 'Upload a trusted BIOS-bootable x64 Windows Server DVD as WindowsServer.iso via jogak sftp.'
    if [ -n "$expected" ]; then
        actual=$(sha256sum "$iso") || fail 'Cannot verify the ISO.'
        [ "${actual%% *}" = "$expected" ] || fail 'ISO SHA-256 mismatch.'
    fi
    set -- "$@" -boot order=c,once=d -drive "if=ide,index=2,media=cdrom,format=raw,readonly=on,file=$iso"
fi
if [ -e "$disk" ] || [ -L "$disk" ]; then
    disk_ok || fail 'Unexpected disk type or length. Existing data left untouched.'
fi
resources
[ "$ram" -ge 3145728 ] || fail 'Boot blocked: 3072 MiB available RAM required for a 2048 MiB guest.'
space_ok ||
    fail 'Boot blocked: need room for remaining disk growth and 1 GiB reserve.'
[ -d "$store" ] || mkdir -m 700 "$store"
if [ ! -e "$disk" ]; then
    # Create exclusively and write only the last 4 KiB, leaving the rest sparse.
    (set -C; dd if=/dev/zero bs=4096 count=1 seek=12582911 >"$disk" 2>/dev/null) ||
        fail 'Cannot create private sparse disk.'
fi
disk_ok || fail 'Private disk validation failed.'
frames=$(mktemp -d "$HOME/Windows-screen.XXXXXXXX")
cd "$frames"
echo "USB QEMU monitor. No guest networking. Screenshots in ${frames##*/} via jogak sftp."
echo 'Use sendkey ret, screendump frame.ppm, info status and system_powerdown.'
echo 'Keep USB connected until the guest shuts down. quit forcibly ends the VM.'
exec nice -n 10 env LD_LIBRARY_PATH="$pc/lib" "$@" -m 2048M \
    -drive "if=ide,index=0,media=disk,format=raw,file=$disk" -monitor stdio
'''


def command(args) -> str:
    if args.action == "check":
        return _COMMON + _CHECK
    if args.action != "boot":
        raise ValueError("Expected check or boot.")
    verified = digest(args.sha256) if args.sha256 is not None else ""
    return _COMMON + f"\ndisk_only={int(bool(args.disk))}\nexpected={verified}\n" + _BOOT


def main(args) -> int:
    return ssh.main(argparse.Namespace(task="ssh", model=args.model, key=False, host=None,
                                       tty=args.action == "boot", distro="android", command=command(args)))
