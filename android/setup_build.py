"""Build the signed phone installer. Only JogakCloud-Setup.apk is a release APK."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
from xml.etree import ElementTree
from zipfile import ZipFile, ZIP_DEFLATED

import build
import phone_inputs

HERE, OUT = build.HERE, build.BUILD
SRC = HERE / "setup"
XZ_SHA256 = "f70ae2e4063c125d2eba65752e166445239162ba8f0cdc60230a08c1b6902e2c"
XZ_URL = "https://repo.maven.apache.org/maven2/org/tukaani/xz/1.13/xz-1.13.jar"


def decoder():
    jar = OUT / "xz.jar"
    if not jar.exists():
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            path = Path(tmp) / "xz.jar"
            build.run("curl", "-fsSL", "--proto", "=https", "--max-time", "120",
                      XZ_URL, "-o", path)
            if phone_inputs.digest(path).hex() != XZ_SHA256:
                raise ValueError("XZ download mismatch")
            path.replace(jar)
    if jar.is_symlink() or phone_inputs.digest(jar).hex() != XZ_SHA256:
        raise ValueError("XZ SHA-256 mismatch")
    return jar


def signer(apk):
    data = subprocess.check_output([build.TOOLS / "apksigner", "verify", "--print-certs", apk],
                                   text=True)
    cert, = [s.split(": ")[1] for s in data.splitlines() if "certificate SHA-256 digest:" in s]
    return cert


def package(signing_dir):
    for attr in ["versionCode", "versionName"]:
        key = "{http://schemas.android.com/apk/res/android}" + attr
        if (ElementTree.parse(HERE / "AndroidManifest.xml").getroot().attrib[key] !=
                ElementTree.parse(SRC / "AndroidManifest.xml").getroot().attrib[key]):
            raise ValueError("Setup and app versions differ")
    jar = decoder()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        run, tools = build.run, build.TOOLS
        icon = HERE / "res/drawable/cloud.xml"
        run(tools / "aapt2", "compile", icon, "-o", work)
        run(tools / "aapt2", "link", "-I", build.JAR, "--manifest", SRC / "AndroidManifest.xml",
            "--java", work / "gen", "-o", work / "setup.apk", work / "drawable_cloud.xml.flat")
        classes = work / "classes"
        classes.mkdir()
        run("javac", "-encoding", "UTF-8", "-source", "8", "-target", "8", "-Xlint:-options",
            "-bootclasspath", os.pathsep.join(map(str, [build.JAR, tools / "core-lambda-stubs.jar"])),
            "-cp", jar, "-d", classes, *sorted(SRC.glob("*.java")),
            *sorted((work / "gen").rglob("R.java")))
        # Only the Java 8 classes, without desktop JVM-specific optimizations.
        with ZipFile(jar) as full, ZipFile(work / "decoder.jar", "w") as android:
            for name in full.namelist():
                if name.startswith("org/tukaani/xz/") and name.endswith(".class"):
                    android.writestr(name, full.read(name))
        run(tools / "d8", "--release", "--min-api", "29", "--lib", build.JAR, "--output", work,
            work / "decoder.jar", *sorted(classes.rglob("*.class")))
        with ZipFile(work / "setup.apk", "a", ZIP_DEFLATED) as dest:
            dest.write(work / "classes.dex", "classes.dex")
            for name in ("plan.bin", "template.bin"):
                dest.write(OUT / name, "assets/" + name)
            dest.write(SRC / "LICENSE.xz", "assets/licenses/LICENSE.xz")
            dest.write(HERE.parent / "LICENSE", "assets/licenses/LICENSE")
            for notice in sorted((HERE / "ssh").glob("LICENSE.*")):
                dest.write(notice, "assets/licenses/" + notice.name)
        run(tools / "zipalign", "-f", "4", work / "setup.apk", work / "aligned.apk")
        apk = OUT / "JogakCloud-Setup.apk"
        build.sign(work / "aligned.apk", apk, signing_dir)
        cert = signer(apk)
        if cert != signer(OUT / "JogakCloud.apk"):
            raise ValueError("Setup and target signing identities differ")
        print("Signer SHA-256", cert)
        print(apk.name, apk.stat().st_size, phone_inputs.digest(apk).hex())
        return apk


def check(apk, online):
    # Test the exact installer assets, never a developer-selected substitute.
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        with ZipFile(apk) as bundle:
            for name in ("plan.bin", "template.bin"):
                if bundle.read("assets/" + name) != (OUT / name).read_bytes():
                    raise ValueError("Different setup recipe")
        build.run("javac", "--release", "8", "-cp", decoder(), "-d", work, SRC / "Downloads.java",
                  SRC / "Provision.java", SRC / "test/SetupTest.java")
        build.run("java", "-Xmx144m", "-cp", os.pathsep.join(map(str, [decoder(), work])),
                  "dev.jogak.cloud.setup.SetupTest", OUT, work, "online" if online else "offline")
        build.run(build.TOOLS / "apksigner", "verify", work / "JogakCloud.apk")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--signing-dir", type=Path, help="Existing private key directory outside the source")
    parser.add_argument("--online-check", action="store_true", help="Also download every input from upstream")
    options = parser.parse_args()
    os.umask(0o077)
    full = build.build(False, False, for_setup=True, signing_dir=options.signing_dir)
    phone_inputs.generate(full, OUT)
    installer = package(options.signing_dir)
    check(installer, False)
    if options.online_check:
        check(installer, True)
