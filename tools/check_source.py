"""Check the Git index of the standalone source project without contacting a device."""
from __future__ import annotations

from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
# Public sources and synthetic screenshots only. Extending this set is a review step.
ALLOWED = re.compile(
    r"(?:\.gitignore|LICENSE|setup\.sh|llms\.txt|pyproject\.toml|[A-Z_]+(?:\.ko)?\.md"
    r"|\.github/(?:workflows/check\.yml|ISSUE_TEMPLATE/bug\.md|pull_request_template\.md)"
    r"|jogak/(?:[a-z_0-9]+\.py|dashboard\.html)"
    r"|docs/(?:[A-Za-z_-]+\.md|dashboard-(?:ko|en)\.png)"
    r"|docs/redis-(?:phone|hosts)-(?:get|set|ping)-(?:ko|en)(?:-small)?\.svg"
    r"|benchmarks/charts\.py"
    r"|tools/(?:[a-z_]+\.py|JogakCloud (?:Dashboard|Files|Phone)\.command)"
    r"|tests/test_[a-z_0-9]+\.py"
    r"|benchmarks/(?:RESULTS\.md|compare\.py|phone_proot\.py|mac_docker\.py|mac-docker\.json|usb-power\.csv|phone-(?:proot|server|vm)\.json)"
    r"|benchmarks/guest/(?:README\.md|bench-init|init|launch\.sh|redis-test\.sh|redis\.json)"
    r"|benchmarks/(?:README\.md|summarize\.py|baselines\.csv|flip5-[12]\.json)"
    r"|android/(?:AndroidManifest\.xml|[A-Z_]+\.md|[a-z_]+\.py|[a-z]+\.lock\.json"
    r"|setup/(?:AndroidManifest\.xml|LICENSE\.xz|(?:SetupActivity|PackageProvider|Provision|Downloads)\.java|test/SetupTest\.java)"
    r"|native/[a-z]+\.c|res/[\w-]+/[a-z]+\.xml"
    r"|src/dev/jogak/cloud/[A-Za-z]+\.java|tests/[A-Za-z]+Test\.java"
    r"|tests/host/(?:JSONObject|PanelDoubles|PanelLanTest)\.java"
    r"|ssh/(?:[a-z_]+\.go|go\.(?:mod|sum)|[a-z_]+\.py|LICENSE\.[a-z]+)))"
)
SENSITIVE = re.compile(
    r"-----BEGIN (?:OPENSSH |RSA |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"
    r"|(?:gh[pousr]_|github_pat_)[a-zA-Z0-9_]{22,}|AKIA[0-9A-Z]{16}"
    r"|(?:/Users/|/home/)[a-zA-Z0-9._-]+/(?:\.ssh|\.config|\.codex|PycharmProjects)/"
    r"|https?://(?:127\.0\.0\.1|localhost):[0-9]+/[a-f0-9]{64}/"
)
REQUIRED = {"setup.sh", "llms.txt", "AGENTS.md", "docs/Quickstart.md", "docs/Phone-Setup.md",
            "docs/AI.md", "jogak/doctor.py", "jogak/mcp_server.py", "LICENSE", "README.md", "README.ko.md", "SECURITY.md", "CHANGELOG.md",
            "THIRD_PARTY_NOTICES.md", "android/AndroidManifest.xml", "pyproject.toml",
            "jogak/dashboard.html", "jogak/__init__.py", "android/ssh/go.sum"}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sources() -> dict[str, bytes]:
    if Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve() != ROOT:
        raise ValueError("Run this from the standalone JogakCloud checkout.")
    files = {}
    for record in git("ls-files", "--stage", "-z").split(b"\0"):
        if not record:
            continue
        meta, name = record.decode().split("\t", 1)
        mode, oid, stage = meta.split()
        if (stage != "0" or mode not in ("100644", "100755")
                or not ALLOWED.fullmatch(name)):
            raise ValueError(f"Unexpected public path, mode or conflict: {name!r}")
        if int(git("cat-file", "-s", oid)) > 1024 * 1024:
            raise ValueError(f"Oversized file: {name}")
        files[name] = git("cat-file", "blob", oid)
    return files


def validate(files: dict[str, bytes]) -> None:
    missing = REQUIRED.difference(files)
    if missing:
        raise ValueError(f"Missing release files: {sorted(missing)}")
    docs = {}
    for name, data in files.items():
        if name.endswith(".png"):
            if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError(f"Expected PNG screenshot: {name}")
            continue
        content = data.decode("utf-8")
        if "\x00" in content or SENSITIVE.search(content):
            raise ValueError(f"Review private material or binary data in {name}")
        if name.endswith(".md") or name == "llms.txt":
            docs[name] = re.sub(r"^```.*?^```\s*$", "",
                                content, flags=re.S | re.M)
    for name, body in docs.items():
        for link in re.findall(r"\]\(([^()\s]+)\)", body):
            if link.startswith(("https://", "http://", "mailto:")):
                continue
            relative, _, anchor = unquote(link).partition("#")
            path = PurePosixPath(name).parent / relative if relative else PurePosixPath(name)
            if path.is_absolute():
                raise ValueError(f"Absolute link in {name}: {link}")
            parts = []
            for part in path.parts:
                if part == "..":
                    if not parts:
                        raise ValueError(f"Outside the repository in {name}: {link}")
                    parts.pop()
                else:
                    parts.append(part)
            dest = "/".join(parts)
            if dest not in files and not any(p.startswith(dest + "/") for p in files):
                raise ValueError(f"Broken link in {name}: {link}")
            if anchor and dest in docs:
                headings = re.findall(r"^#{1,6}\s+(.+)$", docs[dest], re.M)
                ids = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                if anchor not in ids:
                    raise ValueError(f"Broken heading in {name}: {link}")
    version = re.search(rb'__version__ = "([^"]+)"', files["jogak/__init__.py"])
    if not version:
        raise ValueError("Missing CLI version")
    tag = version[1]
    expected = {name: tag for name in ("README.md", "README.ko.md", "CHANGELOG.md",
                                       "android/README.md", "android/STUDIO.md", "jogak/dashboard.html")}
    expected["android/AndroidManifest.xml"] = b'android:versionName="' + tag + b'"'
    expected["android/setup/AndroidManifest.xml"] = expected["android/AndroidManifest.xml"]
    expected["pyproject.toml"] = b'version = "' + tag.replace(b"-alpha.", b"a") + b'"'
    for name, value in expected.items():
        if value not in files.get(name, b""):
            raise ValueError(f"Version mismatch in {name}")


if __name__ == "__main__":
    staged = sources()
    validate(staged)
    print(f"Checked {len(staged)} indexed files, local links, versions and private data patterns.")
