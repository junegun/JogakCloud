import hashlib
import io
from pathlib import Path
import shlex
import struct
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jogak.__main__ import main
from jogak.bench import parse
from jogak.device import Device, select_usb
from jogak.elf import MUSL, inspect_elf, plan


def arm64(interpreter=None, needed=None):
    """Tiny synthetic ELF with one PT_LOAD, optional PT_INTERP and DT_NEEDED."""
    b = bytearray(1024)
    b[0:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HH", b, 16, 3, 183)
    struct.pack_into("<Q", b, 32, 64)
    segments = [(1, 0, 1024)]
    if interpreter is not None:
        name = interpreter.encode() + b"\0"
        b[320:320 + len(name)] = name
        segments.append((3, 320, len(name)))
    if needed is not None:
        name = needed.encode() + b"\0"
        b[640:640 + len(name)] = name
        struct.pack_into("<QQQQQQ", b, 512, 5, 0x4000 + 640, 1, 0, 0, 0)
        segments.append((2, 512, 48))
    struct.pack_into("<HH", b, 54, 56, len(segments))
    for i, (kind, pos, size) in enumerate(segments):
        struct.pack_into("<IIQQQQQQ", b, 64 + 56*i, kind, 0, pos, 0x4000 + pos, 0, size, size, 0)
    return b


class Runtime(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for sub in ("bin", "lib", "usr/lib"):
            (self.root / sub).mkdir(parents=True)
        self.program = self.root / "bin/demo"
        self.program.write_bytes(arm64())
        self.program.chmod(0o755)
        self.device = Device("42", "demo")
        self.archive = self.root / "send.tar"

    def test_static(self):
        p = plan(self.root, ["/bin/demo"])
        self.assertEqual(p.commands["demo"], ["./bin/demo"])

    def test_musl_and_transitive_closure(self):
        self.program.write_bytes(arm64(MUSL, "libdemo.so"))
        (self.root / MUSL[1:]).write_bytes(arm64())
        (self.root / "lib/libdemo.so").write_bytes(arm64(None, "libother.so"))
        (self.root / "usr/lib/libother.so").write_bytes(arm64())
        (self.root / "lib/unrelated.so").write_bytes(b"unused")
        p = plan(self.root, ["/bin/demo"])
        p.pack(self.archive)
        self.assertEqual(p.commands["demo"][0], "." + MUSL)
        with tarfile.open(self.archive) as tar:
            self.assertEqual(set(tar.getnames()), {"lib", "bin", "bin/demo", MUSL[1:],
                                                    "lib/libdemo.so", "lib/libother.so"})
            self.assertTrue(all(i.isdir() or i.isfile() for i in tar))

    def test_invalid_executable(self):
        foreign = arm64()
        struct.pack_into("<H", foreign, 18, 62)
        for content in (b"#!/bin/sh", foreign, arm64("/lib/ld-linux-aarch64.so.1"), arm64(None, "../x")):
            self.program.write_bytes(content)
            with self.assertRaises(ValueError):
                plan(self.root, ["/bin/demo"])
        self.program.write_bytes(arm64(MUSL, "libmissing.so"))
        (self.root / MUSL[1:]).write_bytes(arm64())
        with self.assertRaisesRegex(ValueError, "Missing image dependency"):
            plan(self.root, ["/bin/demo"])

    def test_reject_path_escape(self):
        (self.root / "bin/link").symlink_to("/etc/hosts")
        for path in ("/bin/link", "/../bin/demo", "bin/demo"):
            with self.assertRaises(ValueError):
                plan(self.root, [path])

    def test_one_authorized_usb(self):
        line = "phone device usb:0 model:demo transport_id:42\n"
        other = "localhost:5555 device product:x transport_id:13\n"
        self.assertEqual(select_usb(other + line), "42")
        for bad in (other, line + line, "phone unauthorized usb:0 transport_id:42"):
            with self.assertRaises(ValueError):
                select_usb(bad)

    def test_quoted_arguments(self):
        vals = ["./bin/busybox", "echo", "two words", "a'b", "x; y", "$HOME", ""]
        base = "/data/local/tmp/jogak-" + "b"*24
        cmd = self.device.launch(base, vals, 4, 30)
        self.assertEqual(shlex.split(cmd)[-len(vals):], vals)
        self.assertIn("taskset 10", cmd)
        with self.assertRaises(ValueError):
            self.device.launch("/", vals, None, 3)

    def test_cleanup_on_usb_failure(self):
        self.archive.write_bytes(b"test")
        with patch("jogak.device._read", side_effect=["", "", "bad-sha", ""]) as calls:
            with self.assertRaisesRegex(RuntimeError, "checksum"):
                with self.device.stage(self.archive):
                    self.fail("executed invalid payload")
        self.assertIn("rm -r -- /data/local/tmp/jogak-", calls.call_args.args[0][-1])

    def test_cleanup_on_program_failure(self):
        self.archive.write_bytes(b"test")
        digest = hashlib.sha256(b"test").hexdigest()
        with patch("jogak.device._read", side_effect=["", "", digest, "", ""]) as calls:
            with self.assertRaisesRegex(RuntimeError, "exit"):
                with self.device.stage(self.archive) as base:
                    raise RuntimeError("exit")
        self.assertEqual(calls.call_args.args[0][-1], f"rm -r -- {base} && test ! -e {base}")

    def test_benchmark_summary(self):
        text = "".join(f'"{cmd}",{rate},1,0,1,2,3,4\n' for rate in (100, 90, 105)
                       for cmd in ("PING_MBULK", "SET", "GET"))
        self.assertEqual(parse(text)["median"]["SET"]["rps"], 100)
        for bad in (text[:80], text + text, text.replace("100", "nan")):
            with self.assertRaises(ValueError):
                parse(bad)

    def test_inspect_never_uses_adb(self):
        with tarfile.open(self.archive, "w") as t:
            t.add(self.program, arcname="bin/demo")
        obj = {"digest": "demo", "layers": [self.archive], "config": {}}
        with patch("jogak.__main__.pull", return_value=obj), patch.object(Device, "connect") as connect, \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(main(["inspect","demo","/bin/demo"]), 0)
            self.assertIn("bin/demo", out.getvalue())
            connect.assert_not_called()
