"""Run Wi-Fi HTTP handler tests on the host JVM without opening a listener."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "android/src/dev/jogak/cloud"
HOST = ROOT / "android/tests/host"


def main():
    jdk = Path(os.environ["JAVA_HOME"]) / "bin" if os.getenv("JAVA_HOME") else Path()
    with tempfile.TemporaryDirectory(prefix="jogak-panel-") as classes:
        subprocess.run([
            jdk / "javac", "--release", "8", "-encoding", "UTF-8", "-d", classes,
            SRC / "Panel.java", SRC / "LanAccess.java", SRC / "LanLogin.java", SRC / "TrustedBrowsers.java",
            *sorted(HOST.glob("*.java")),
        ], check=True)
        subprocess.run([jdk / "java", "-ea", "-cp", classes, "dev.jogak.cloud.PanelLanTest"],
                       check=True)


if __name__ == "__main__":
    main()
