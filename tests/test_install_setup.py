"""The release asset, the Android package pair and setup instructions must agree."""
from pathlib import Path
import unittest
from xml.etree import ElementTree

from jogak import __release__, __version__
from jogak.mcp_server import guide

ROOT = Path(__file__).resolve().parents[1]
NS = "{http://schemas.android.com/apk/res/android}"


class InstallerTests(unittest.TestCase):
    def test_package_pair(self):
        app, setup = [ElementTree.parse(ROOT / "android" / path).getroot()
                      for path in ("AndroidManifest.xml", "setup/AndroidManifest.xml")]
        self.assertEqual(setup.get("package"), app.get("package") + ".setup")
        self.assertEqual(app.get(NS + "versionCode"), setup.get(NS + "versionCode"))
        for manifest in (setup, app):
            self.assertEqual(manifest.get(NS + "versionName"), __version__)
            self.assertEqual(manifest.find("application").get(NS + "debuggable"), "false")
        self.assertEqual({p.get(NS + "name") for p in setup.findall("uses-permission")},
                         {"android.permission.INTERNET", "android.permission.REQUEST_INSTALL_PACKAGES"})
        provider, = setup.findall("application/provider")
        self.assertEqual(provider.get(NS + "exported"), "false")
        self.assertEqual(provider.find("grant-uri-permission").get(NS + "path"), "/JogakCloud.apk")

    def test_one_release_target(self):
        url = (f"https://github.com/junegun/JogakCloud/releases/download/v{__release__}/"
               f"JogakCloud-Setup-{__release__}-arm64.apk")
        for name in ("README.md", "README.ko.md", "docs/Phone-Setup.md", "android/README.md"):
            self.assertIn(url, (ROOT / name).read_text(encoding="utf-8"))
        for lang in ("ko", "en"):
            self.assertEqual(guide("phone", lang)["setup_apk_url"], url)
