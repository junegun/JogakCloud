"""Offline Windows profile checks. Simulate QMP and DVD metadata, no guest or keys."""
import argparse
from contextlib import redirect_stderr
import io
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jogak import windows


def parse(*params):
    cli = argparse.ArgumentParser()
    cli.add_argument("--model", default="test-phone")
    windows.register(cli.add_subparsers(dest="task"))
    return cli.parse_args(["windows", *params])


class WindowsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "workspace"
        self.home.mkdir()
        self.iso = self.home / "WindowsServer.iso"
        self.tools = self.root / "packages"
        pc = self.tools / "pc"
        self.store = self.root / "windows"
        self.disk = self.store / "server-x64.raw"
        self.engine = pc / "bin/qemu-system-x86_64"
        self.engine.parent.mkdir(parents=True)
        rom = pc / "share/qemu"
        rom.mkdir(parents=True)
        (rom / "bios-256k.bin").touch()
        (rom / "vgabios-stdvga.bin").touch()
        self.mem = self.root / "meminfo"
        self.bin = self.root / "tools"
        self.bin.mkdir()
        self.qmp = self.root / "qmp"
        self.args = self.root / "args"
        self.env = {"HOME": str(self.home), "JOGAK_TOOLS": str(self.tools),
                    "PATH": str(self.bin) + ":/usr/bin:/bin", "LC_ALL": "C",
                    "TEST": str(self.root), "FREE": "120000000", "DVD_SIZE": str(6 << 30)}
        self.tool("timeout", 'shift; exec "$@"')
        self.tool("df", 'echo "fake 102400000 200000 $FREE 1% /data"')
        self.tool("stat", r'''
from pathlib import Path
import os,sys
p=Path(sys.argv[-1])
print(p.stat().st_nlink if sys.argv[2]=="%h" else
      os.environ["DVD_SIZE"] if p.name=="WindowsServer.iso" else p.stat().st_size)
''', python=True)
        self.tool("sha256sum", 'echo "fake  $1"')
        self.tool(self.engine, r'''
printf '%s\n' "$@" > "$TEST/args"
if grep -q '^-qmp$' "$TEST/args"; then
    cat > "$TEST/qmp"
    if [ -z "$INCOMPLETE" ]; then
        echo '{"return": {"arch": "x86_64"}}'
    fi
    echo '{"return": {"status":"prelaunch"}}'
    echo '{"return":[{"cpu-index":0}]}'
fi
''')

    def tool(self, name, body, python=False):
        dest = self.bin / name
        dest.write_text("#!" + (sys.executable if python else "/bin/sh") + "\n" + body + "\n")
        dest.chmod(0o700)

    def invoke(self, *params, ram=3500000, status=0):
        self.mem.write_text(f"MemAvailable:    {ram} kB\n")
        command = windows.command(parse(*params)).replace("/proc/meminfo", '"$TEST/meminfo"')
        # Keep the real on-device sparse-disk algorithm. Test with a 64 KiB disk.
        command = command.replace("51539607552", "65536").replace("seek=12582911", "seek=15")
        result = subprocess.run(["/bin/sh", "-c", command], cwd=self.home, env=self.env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def dvd(self, label=b"SSS_X64FRE_EN-US_DV9", platform=0, marker=b"BOOTMGR"):
        # Only a 48 KiB synthetic descriptor fixture. Fake stat reports media length.
        data = bytearray(24 * 2048)
        def put(offset, block):
            data[offset:offset+len(block)] = block
        put(32768, b"\x01CD001\x01")
        put(32808, label.ljust(32,b" "))
        put(34816, b"\0CD001\x01EL TORITO SPECIFICATION")
        put(34887, struct.pack("<I", 19))
        put(19*2048, bytes([1,platform]))
        put(19*2048+30, b"\x55\xaa\x88")
        put(19*2048+40, struct.pack("<I", 20))
        put(20*2048, marker)
        self.iso.write_bytes(data)

    def test_usb_dispatch(self):
        with patch("jogak.windows.ssh.main", return_value=7) as ssh:
            for action in ("check", "boot"):
                self.assertEqual(windows.main(parse(action)),7)
                args = ssh.call_args.args[0]
                self.assertEqual((args.task,args.model,args.distro), ("ssh","test-phone","android"))
                self.assertFalse(args.key)
                self.assertIsNone(args.host)
                self.assertEqual(args.tty, action=="boot")
                self.assertLess(len(args.command.encode()), 65536)
                self.assertNotIn("-vnc", args.command)
                self.assertIn("-nic none", args.command)
                self.assertNotIn("https:", args.command)

    def test_qmp_no_media(self):
        result = self.invoke("check", ram=2410000)
        self.assertIn("WindowsServer.iso missing", result)
        self.assertIn("Boot blocked", result)
        self.assertIn("Windows was not started", result)
        argv = self.args.read_text().splitlines()
        for token in ["-S","-qmp","stdio","192M","pc","max","tcg,thread=single,tb-size=8","VGA"]:
            self.assertIn(token,argv)
        self.assertNotIn("-drive",argv)
        self.assertFalse(self.store.exists())
        for request in ["query-status","query-target","query-cpus-fast","quit"]:
            self.assertIn(request,self.qmp.read_text())

    def test_qmp_incomplete(self):
        self.env["INCOMPLETE"]="yes"
        self.assertIn("Incomplete QMP",self.invoke("check", status=1))

    def test_requires_engine(self):
        self.engine.unlink()
        self.assertIn("jogak install windows", self.invoke("check",status=1))

    def test_invalid_and_missing_media_fail_before_disk(self):
        self.assertIn("Upload a trusted", self.invoke("boot",status=1))
        for change in ({"label":b"CCCOMA_X64FRE_EN-US_DV9"},{"label":b"SSS_ARM64FRE_EN-US_DV9"},
                       {"platform":0xEF},{"marker":b"invalid"}):
            self.dvd(**change)
            self.assertIn("Upload a trusted",self.invoke("boot",status=1))
        self.dvd()
        self.iso.rename(self.root/"elsewhere")
        self.iso.symlink_to(self.root/"elsewhere")
        self.assertIn("Upload a trusted", self.invoke("boot",status=1))
        self.assertFalse(self.args.exists())
        self.assertFalse(self.store.exists())

    def test_boot_guards(self):
        self.dvd()
        self.assertIn("3072 MiB",self.invoke("boot",ram=3145727,status=1))
        self.assertIn("SHA-256 mismatch",self.invoke("boot","--sha256","a"*64,status=1))
        self.env["FREE"]="19000000"
        self.assertIn("disk growth", self.invoke("boot",status=1))
        self.assertFalse(self.store.exists())
        self.assertFalse(self.args.exists())

    def test_existing_disk_not_replaced(self):
        self.dvd()
        self.store.mkdir()
        self.disk.write_bytes(b"keep")
        self.assertIn("left untouched",self.invoke("boot",status=1))
        self.assertEqual(self.disk.read_bytes(),b"keep")
        self.disk.unlink()
        self.disk.symlink_to(self.iso)
        self.assertIn("left untouched",self.invoke("boot",status=1))
        self.assertFalse(self.args.exists())

    def test_boot_hardware_and_disk_reuse(self):
        self.dvd()
        self.assertIn("recognized x64 Server BIOS",self.invoke("check"))
        self.assertIn("sendkey ret",self.invoke("boot",ram=3145728))
        self.assertEqual(self.disk.stat().st_size,65536)
        self.assertEqual(self.disk.stat().st_mode&0o777,0o600)
        once = self.args.read_text()
        for arg in ["-monitor\nstdio","2048M","format=raw","readonly=on","order=c,once=d"]:
            self.assertIn(arg,once)
        self.assertNotIn("-qmp",once)
        self.iso.unlink()
        with self.disk.open("r+b") as f:
            f.write(b"user data")
        self.invoke("boot","--disk")
        self.assertNotIn("cdrom",self.args.read_text())
        self.assertEqual(self.disk.read_bytes()[:9],b"user data")

    def test_disk_only_never_creates_missing_disk(self):
        self.assertIn("No existing private",self.invoke("boot","--disk",status=1))
        self.assertFalse(self.store.exists())

    def test_hash_argument_prevents_injection(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse("boot","--sha256","a"*64+";touch test")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse("boot","--disk","--sha256","b"*64)
        self.assertIn("expected="+"a"*64,windows.command(parse("boot","--sha256","A"*64)))
