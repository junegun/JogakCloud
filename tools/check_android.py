"""Compile the Java source and run host tests against a locally built APK."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ANDROID = ROOT / "android"


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True, cwd=ROOT)


def main():
    sdk = Path(os.getenv("ANDROID_HOME", Path.home() / "Library/Android/sdk"))
    platform = sdk / "platforms/android-35/android.jar"
    aapt = sdk / "build-tools/35.0.0/aapt2"
    jdk = Path(os.environ["JAVA_HOME"]) / "bin" if os.getenv("JAVA_HOME") else None
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, default=ANDROID / "build/JogakCloud.apk")
    apk = parser.parse_args().apk.resolve()
    if not apk.is_file() or not platform.is_file() or not aapt.is_file():
        raise SystemExit("Set ANDROID_HOME and build the local APK first. See android/README.md.")
    from check_panel import main as check_panel
    check_panel()
    with ZipFile(apk) as bundle:
        if bundle.read("assets/dashboard.html") != (ROOT / "jogak/dashboard.html").read_bytes():
            raise SystemExit("Dashboard differs from the APK. Rebuild before running tests.")
        for license_file in (ANDROID / "ssh").glob("LICENSE.*"):
            if bundle.read("assets/ssh/" + license_file.name) != license_file.read_bytes():
                raise SystemExit(f"License copy mismatch: {license_file.name}")
    with tempfile.TemporaryDirectory(prefix="jogak-android-") as folder:
        work = Path(folder)
        classes = work / "classes"
        classes.mkdir()
        run(aapt, "compile", "--dir", ANDROID / "res", "-o", work / "res.zip")
        run(aapt, "link", "-I", platform, "--manifest", ANDROID / "AndroidManifest.xml",
            "--min-sdk-version", "29", "--target-sdk-version", "35", "--java", work / "gen",
            "-o", work / "resources.apk", work / "res.zip")
        run(jdk / "javac" if jdk else "javac", "-encoding", "UTF-8", "-cp", platform,
            "-d", classes, *sorted((ANDROID / "src").rglob("*.java")),
            *sorted((ANDROID / "tests").glob("*.java")), *sorted((work / "gen").rglob("R.java")))
        for name, args in (("BackupTest", [work]), ("LanTest", []), ("LanAccessTest", []),
                           ("TrustedBrowsersTest", []), ("WifiStampTest", []), ("RestartPolicyTest", []),
                           ("BatteryTrialTest", []), ("PowerPolicyTest", []), ("ComposeTest", []),
                           ("WorkspaceTest", []), ("DistroTest", [apk, work])):
            run(jdk / "java" if jdk else "java", *(["-Xmx40m"] if name == "BackupTest" else []),
                "-cp", os.pathsep.join([str(classes), str(platform)]),
                "dev.jogak.cloud." + name, *args)


if __name__ == "__main__":
    main()
