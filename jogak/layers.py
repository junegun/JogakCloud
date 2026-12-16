"""Materialize verified OCI tar layers in a new, private staging directory."""

from __future__ import annotations

import gzip
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import unicodedata
import zlib

MAX_FILE = 256 * 1024**2
MAX_TOTAL = 1024**3
MAX_MEMBERS = 100_000
MAX_DEPTH = 96

# Directories are dicts, regular files refer to private spool files, and links
# are strings. Archive paths are never used to write the spool files.
Tree = dict[str, "Tree | Path | str"]


def _parts(name: str, *, link: bool = False) -> tuple[str, ...]:
    if not name or "\\" in name or (not link and name.startswith("/")):
        raise ValueError(f"invalid image path: {name!r}")
    if not name.isprintable() or len(name.encode()) > 4096:
        raise ValueError("invalid or oversized image path")
    parts = tuple(p for p in name.split("/") if p not in ("", "."))
    if len(parts) > MAX_DEPTH or any(len(p.encode()) > 255 for p in parts):
        raise ValueError("oversized image path")
    if not link and ".." in parts:
        raise ValueError(f"path leaves the image: {name!r}")
    return parts


def _symlink(target: str, depth: int) -> str:
    parts = _parts(target, link=True)
    # Climb only from the actual parent directory, never after crossing an
    # image symlink. Even chains of rewritten links stay inside the image.
    up = depth if target.startswith("/") else 0
    while parts and parts[0] == "..":
        up += 1
        parts = parts[1:]
    if up > depth or ".." in parts:
        raise ValueError(f"unsafe symlink: {target!r}")
    return "/".join(("..",) * up + parts) or "."


def _directory(tree: Tree, path: tuple[str, ...], *, create: bool = False) -> Tree:
    for name in path:
        if create and name not in tree:
            tree[name] = {}
        child = tree.get(name)
        if not isinstance(child, dict):
            raise ValueError(f"missing or non-directory parent: {name!r}")
        tree = child
    return tree


def _publish(tree: Tree, parent: Path) -> None:
    # Every destination is created exclusively. A host-side alias, even one
    # outside our Unicode normalization rules, can never redirect a write.
    names = set()
    for name, obj in tree.items():
        folded = unicodedata.normalize("NFD", name).casefold()
        if folded in names:
            raise ValueError(f"case or Unicode collision: {name!r}")
        names.add(folded)
        dest = parent / name
        if isinstance(obj, dict):
            dest.mkdir()
            _publish(obj, dest)
        elif isinstance(obj, Path):
            os.link(obj, dest)
        else:
            dest.symlink_to(obj)


class _BoundedTar:
    """Limit decompressed offsets and metadata reads, including PAX headers."""

    def __init__(self, stream, limit: int):
        self.stream = stream
        self.limit = limit

    def tell(self):
        return self.stream.tell()

    def seek(self, offset: int):
        if not 0 <= offset <= self.limit:
            raise ValueError("expanded layers exceed limit")
        return self.stream.seek(offset)

    def read(self, size: int):
        if not 0 <= size <= 1024**2 or self.tell() + size > self.limit:
            raise ValueError("expanded layer or metadata exceeds limit")
        return self.stream.read(size)


def unpack(layers: list[Path], root: Path) -> None:
    """Apply layers base-first. The caller owns the empty destination."""
    if root.is_symlink() or (root.exists() and (not root.is_dir() or any(root.iterdir()))):
        raise ValueError("staging root must be an empty directory")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    tree: Tree = {}
    members = 0
    remaining = MAX_TOTAL
    try:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            for layer in layers:
                # Read the layer once, applying deletions only to the lower
                # tree. Then merge its new entries in archive order.
                entries = {}
                with layer.open("rb") as raw:
                    compressed = raw.peek(2)[:2] == b"\x1f\x8b"
                    source = gzip.GzipFile(fileobj=raw) if compressed else raw
                    stream = _BoundedTar(source, remaining)
                    with tarfile.open(fileobj=stream, mode="r:") as archive:
                        for item in archive:
                            members += 1
                            if members > MAX_MEMBERS or not 0 <= item.size <= MAX_FILE:
                                raise ValueError("layer member limit exceeded")
                            regular = item.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                            if item.sparse is not None or (not regular and item.size):
                                raise ValueError("unsupported sparse or non-file payload")
                            parts = _parts(item.name)
                            if not parts and item.isdir():
                                continue
                            if not parts or parts in entries:
                                raise ValueError(f"invalid or duplicate path: {item.name!r}")
                            name = parts[-1]
                            if name.startswith(".wh."):
                                victim = name[4:]
                                if not regular or item.size or victim in ("", ".", ".."):
                                    raise ValueError("invalid whiteout")
                                lower = _directory(tree, parts[:-1], create=True)
                                if name == ".wh..wh..opq":
                                    lower.clear()
                                else:
                                    lower.pop(victim, None)
                            elif item.isdir():
                                entries[parts] = {}
                            elif item.issym():
                                entries[parts] = _symlink(item.linkname, len(parts) - 1)
                            elif item.islnk():
                                entries[parts] = _parts(item.linkname)
                            elif regular:
                                path = Path(tmp) / str(members)
                                with archive.extractfile(item) as src, path.open("xb") as dst:
                                    shutil.copyfileobj(src, dst, length=64 * 1024)
                                path.chmod(0o600 | (item.mode & 0o777))
                                entries[parts] = path
                            else:
                                raise ValueError(f"unsupported layer member: {item.name!r}")
                    # tarfile stops at the first empty header. Consume the
                    # padding too, so the gzip footer and byte budget are checked.
                    while tail := source.read(64 * 1024):
                        if source.tell() > remaining or tail.strip(b"\0"):
                            raise ValueError("oversized layer or unexpected data after tar")
                    remaining -= stream.tell()
                for parts, entry in entries.items():
                    parent = _directory(tree, parts[:-1], create=True)
                    if isinstance(entry, tuple):
                        if not entry:
                            raise ValueError("empty hardlink target")
                        entry = _directory(tree, entry[:-1]).get(entry[-1])
                        if not isinstance(entry, Path):
                            raise ValueError("hardlink requires an existing regular file")
                    if isinstance(entry, dict) and isinstance(parent.get(parts[-1]), dict):
                        continue
                    parent[parts[-1]] = entry
            _publish(tree, root)
    except (tarfile.TarError, EOFError, gzip.BadGzipFile, zlib.error, FileExistsError) as exc:
        raise ValueError(f"invalid or unsupported layer: {exc}") from exc
