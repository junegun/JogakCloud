"""Read ELF program headers without running a binary or invoking the host linker."""
from __future__ import annotations

import re
import struct
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

MUSL = "/lib/ld-musl-aarch64.so.1"
NAME = re.compile(r"[A-Za-z0-9_+][A-Za-z0-9_.+-]{0,180}")
SEARCH = ("lib", "usr/lib", "usr/local/lib")


@dataclass(frozen=True)
class Metadata:
    interpreter: str | None
    needed: tuple[str, ...]


def inspect_elf(path: Path) -> Metadata:
    """Read PT_INTERP and DT_NEEDED from little-endian Linux AArch64 ELF64."""
    size = path.stat().st_size
    with path.open("rb") as f:
        def read(pos: int, n: int) -> bytes:
            if pos < 0 or n < 0 or pos + n > size or n > 4 * 1024 * 1024:
                raise ValueError(f"Invalid ELF offset in {path.name}")
            f.seek(pos)
            return f.read(n)

        head = read(0, 64)
        if head[:7] != b"\x7fELF\x02\x01\x01":
            raise ValueError(f"{path.name} is not ELF64 LE. Specify an executable, not an entrypoint script.")
        kind, machine = struct.unpack_from("<HH", head, 16)
        off = struct.unpack_from("<Q", head, 32)[0]
        width, count = struct.unpack_from("<HH", head, 54)
        if machine != 183 or kind not in (2, 3) or width != 56 or not 0 < count <= 256:
            raise ValueError(f"{path.name} is not a supported AArch64 ELF")
        interp = None
        segments = []
        strings = None
        offsets = []
        for i in range(count):
            tag, _, pos, addr, _, length, _, _ = struct.unpack("<IIQQQQQQ", read(off + width*i, width))
            if tag == 1:  # PT_LOAD
                segments.append((addr, pos, length))
            elif tag == 3:  # PT_INTERP
                interp = read(pos, length).rstrip(b"\0").decode("ascii")
            elif tag == 2:  # PT_DYNAMIC
                if length % 16:
                    raise ValueError("Malformed dynamic table")
                for key, val in struct.iter_unpack("<QQ", read(pos, length)):
                    if key == 0:
                        break
                    if key == 5:
                        strings = val
                    elif key == 1:
                        offsets.append(val)
        needed = []
        for n in offsets:
            if strings is None:
                raise ValueError("Missing dynamic string table")
            va = strings + n
            for start, pos, length in segments:
                if start <= va < start + length:
                    raw = read(pos + va - start, min(192, start + length - va))
                    name, sep, _ = raw.partition(b"\0")
                    lib = name.decode("ascii")
                    if not sep or not NAME.fullmatch(lib):
                        raise ValueError("Invalid library name")
                    needed.append(lib)
                    break
            else:
                raise ValueError("Invalid dynamic string offset")
        return Metadata(interp, tuple(needed))


def inside(root: Path, name: str) -> Path:
    """Resolve only regular files within the extracted image."""
    parts = PurePosixPath(name)
    if not parts.is_absolute() or ".." in parts.parts or not NAME.fullmatch(parts.name):
        raise ValueError(f"Invalid absolute image path: {name!r}")
    path = (root / name.lstrip("/")).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Expected an image-local regular file")
    return path


@dataclass
class Plan:
    files: dict[str, Path]
    commands: dict[str, list[str]]

    def pack(self, dest: Path):
        """Use generated archive names only. No links, ownership or device nodes."""
        if sum(p.stat().st_size for p in self.files.values()) > 256 * 1024**2:
            raise ValueError("Payload exceeds 256 MiB")
        with tarfile.open(dest, "w", format=tarfile.USTAR_FORMAT) as tar:
            folders = {"bin", "lib"}
            for name in self.files:
                path = PurePosixPath(name)
                if (not path.parts or path.is_absolute() or name != str(path)
                        or any(part == ".." or not NAME.fullmatch(part) for part in path.parts)):
                    raise ValueError(f"Unsafe payload member: {name!r}")
                folders.update(str(p) for p in path.parents if str(p) != ".")
            if folders.intersection(self.files):
                raise ValueError("Payload directory conflicts with a file")
            for folder in sorted(folders):
                e = tarfile.TarInfo(folder)
                e.type, e.mode = tarfile.DIRTYPE, 0o700
                tar.addfile(e)
            for name, path in sorted(self.files.items()):
                e = tarfile.TarInfo(name)
                e.size, e.mode = path.stat().st_size, 0o700
                with path.open("rb") as f:
                    tar.addfile(e, f)


def plan(root: Path, programs: list[str]) -> Plan:
    files, commands = {}, {}
    todo = []
    for program in programs:
        path = inside(root, program)
        name = PurePosixPath(program).name
        if name in commands or not path.stat().st_mode & 0o111:
            raise ValueError("Expected unique executable names with execute permission")
        info = inspect_elf(path)
        cmd = []
        if info.interpreter:
            if info.interpreter != MUSL:
                raise ValueError(f"Unsupported interpreter {info.interpreter}. Try an Alpine image.")
            loader = inside(root, MUSL)
            files[MUSL[1:]] = loader
            cmd = ["." + MUSL, "--library-path", "./lib"]
        elif info.needed:
            raise ValueError(f"{program} is a shared library")
        files["bin/" + name] = path
        commands[name] = cmd + ["./bin/" + name]
        todo.extend(info.needed)
    while todo:
        name = todo.pop()
        if "lib/" + name in files:
            continue
        if len(files) >= 128:
            raise ValueError("Too many dependencies")
        for directory in SEARCH:
            try:
                dep = inside(root, f"/{directory}/{name}")
            except FileNotFoundError:
                continue
            files["lib/" + name] = dep
            todo.extend(inspect_elf(dep).needed)
            break
        else:
            raise ValueError(f"Missing image dependency: {name}")
    return Plan(files, commands)
