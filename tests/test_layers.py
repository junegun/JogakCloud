"""Exercise layer semantics with tiny local images. No registry or phone required."""

from io import BytesIO
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from jogak import layers


class TestLayers(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name)
        self.root = self.base / "root"
        self.next_layer = 0

    def layer(self, *entries, compressed=False):
        self.next_layer += 1
        file = self.base / f"layer-{self.next_layer}"
        with tarfile.open(file, "w:gz" if compressed else "w") as archive:
            for name, value in entries:
                item = tarfile.TarInfo(name)
                if isinstance(value, tuple):
                    item.type, item.linkname = value
                    archive.addfile(item)
                elif value is None:
                    item.type = tarfile.DIRTYPE
                    archive.addfile(item)
                else:
                    item.size, item.mode = len(value), 0o6755
                    archive.addfile(item, BytesIO(value))
        return file

    def test_alpine_layout(self):
        self.root.mkdir()
        base = self.layer(
            ("./", None),
            ("./bin/busybox", b"program" * 15000),
            ("bin/sh", (tarfile.SYMTYPE, "/bin/busybox")),
            ("usr/bin/awk", (tarfile.SYMTYPE, "../../bin/busybox")),
            ("a/very/" + "long" * 32, b"PAX"),
            compressed=True,
        )
        layers.unpack([base], self.root)
        for name in ("bin/sh", "usr/bin/awk"):
            path = self.root / name
            self.assertTrue(path.is_symlink())
            self.assertFalse(os.path.isabs(os.readlink(path)))
            self.assertEqual(path.read_bytes(), b"program" * 15000)
            self.assertEqual(path.stat().st_mode & 0o7777, 0o755)
        self.assertEqual((self.root / "a/very" / ("long" * 32)).read_bytes(), b"PAX")

    def test_whiteouts_only_remove_lower_content(self):
        old = self.layer(("a/old", b"old"), ("b/d/nested", b"gone"), ("bin/x", b"x"))
        new = self.layer(
            ("a/new", b"new"),
            ("a/.wh..wh..opq", b""),
            ("b/.wh.d", b""),
            ("bin/x", b"upper"),
            ("bin/.wh.x", b""),
            compressed=True,
        )
        layers.unpack([old, new], self.root)
        self.assertFalse((self.root / "a/old").exists())
        self.assertFalse((self.root / "b/d").exists())
        self.assertEqual((self.root / "a/new").read_bytes(), b"new")
        self.assertEqual((self.root / "bin/x").read_bytes(), b"upper")

    def test_hardlink_survives_replacement(self):
        old = self.layer(("x", b"old"), ("y", (tarfile.LNKTYPE, "x")))
        new = self.layer(("x", b"new"), ("z", (tarfile.LNKTYPE, "./y")))
        layers.unpack([old, new], self.root)
        self.assertTrue((self.root / "y").samefile(self.root / "z"))
        self.assertEqual((self.root / "y").read_bytes(), b"old")
        self.assertEqual((self.root / "x").read_bytes(), b"new")

    def test_rejects_unsafe_or_unsupported_paths(self):
        for i, entries in enumerate([
            [("../escape", b"bad")],
            [("/escape", b"bad")],
            [("a/../../escape", b"bad")],
            [("a", (tarfile.SYMTYPE, "../escape"))],
            [("a", (tarfile.SYMTYPE, "link/../escape"))],
            [("a", (tarfile.SYMTYPE, "/")), ("a/b", b"bad")],
            [("a", (tarfile.LNKTYPE, "../escape"))],
            [("a", (tarfile.LNKTYPE, "/bin/busybox"))],
            [("a", (tarfile.LNKTYPE, "missing"))],
            [("a", (tarfile.SYMTYPE, "b")), ("hard", (tarfile.LNKTYPE, "a"))],
            [("a", b"a"), ("./a", b"b")],
            [("lib/A", b"a"), ("lib/a", b"b")],
            [("x", (tarfile.FIFOTYPE, ""))],
            [("x", (tarfile.CHRTYPE, ""))],
            [(".wh...", b"")],
            [(".wh.foo", b"nonempty")],
        ]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                layers.unpack([self.layer(*entries)], self.base / f"root{i}")
        self.assertFalse((self.base / "escape").exists())

    def test_whiteout_never_traverses_link(self):
        old = self.layer(("target/x", b"x"), ("a", (tarfile.SYMTYPE, "target")))
        new = self.layer(("a/.wh.x", b""))
        with self.assertRaises(ValueError):
            layers.unpack([old, new], self.root)

    def test_rejects_nonempty_or_symlink_destination(self):
        layer = self.layer(("a", b"new"))
        self.root.mkdir()
        symlink = self.base / "alias"
        symlink.symlink_to(self.root)
        with self.assertRaises(ValueError):
            layers.unpack([layer], symlink)
        (self.root / "a").write_text("existing")
        with self.assertRaises(ValueError):
            layers.unpack([layer], self.root)
        self.assertEqual((self.root / "a").read_text(), "existing")

    def test_limits_cover_all_layers(self):
        a = self.layer(("x", b"a" * 600), compressed=True)
        b = self.layer(("x", b"b" * 600), compressed=True)
        for key, limit in (("MAX_FILE", 500), ("MAX_TOTAL", 15360), ("MAX_MEMBERS", 1)):
            with self.subTest(key=key), patch.object(layers, key, limit):
                with self.assertRaises(ValueError):
                    layers.unpack([a, b], self.root)

    def test_malformed_layer(self):
        layer = self.base / "invalid"
        layer.write_bytes(b"invalid tar")
        with self.assertRaises(ValueError):
            layers.unpack([layer], self.root)

    def test_incomplete_gzip_after_tar_end_marker(self):
        layer = self.layer(("ok", b"ok"), compressed=True)
        layer.write_bytes(layer.read_bytes()[:-4])
        with self.assertRaises(ValueError):
            layers.unpack([layer], self.root)
        self.assertFalse((self.root / "ok").exists())


if __name__ == "__main__":
    unittest.main()
