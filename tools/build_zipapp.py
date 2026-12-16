"""Create a dependency-free executable for macOS/Linux with Python 3.10+."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import zipapp


def build():
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--python", default="/usr/bin/env python3")
    options = cli.parse_args()
    with TemporaryDirectory() as work:
        src = Path(__file__).resolve().parents[1] / "jogak"
        package = Path(work) / "jogak"
        package.mkdir()
        for item in [*sorted(src.glob("*.py")), src / "dashboard.html"]:
            if item.is_symlink() or not item.is_file():
                raise ValueError(f"Unexpected package file: {item.name}")
            (package / item.name).write_bytes(item.read_bytes())
        (Path(work) / "__main__.py").write_text("from jogak.__main__ import main\nraise SystemExit(main())\n")
        zipapp.create_archive(work, options.output, interpreter=options.python, compressed=True)


if __name__ == "__main__":
    build()
