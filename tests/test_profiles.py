"""Offline checks for JogakCloud service aliases, payloads and per-service sessions."""
import io
import json
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jogak import mysql, nginx, postgres, service
from jogak.__main__ import main
from jogak.elf import Plan


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.flags = ["--cache", tmp.name]

    def test_aliases_request_the_pinned_official_images(self):
        images = {"nginx": nginx.IMAGE, "redis": service.IMAGE,
                  "postgres": postgres.IMAGE, "mysql": mysql.IMAGE}
        for name, image in images.items():
            with self.subTest(name=name), patch("sys.stderr", io.StringIO()), \
                    patch("jogak.__main__.pull", side_effect=RuntimeError("offline")) as pull, \
                    patch("jogak.device.Device.connect") as connect:
                self.assertRegex(image, rf"^{name}@sha256:[0-9a-f]{{64}}$")
                self.assertEqual(main(self.flags + ["run", name]), 1)
                pull.assert_called_once()
                self.assertEqual(pull.call_args.args[:2], (image, self.cache))
                connect.assert_not_called()

    def test_unknown_service_never_imports_downloads_or_connects(self):
        for name in ("unknown", "../mysql", "nginx:latest", "image/redis"):
            with self.subTest(name=name), patch("sys.stderr", io.StringIO()), \
                    patch("jogak.__main__.pull") as pull, \
                    patch("jogak.device.Device.connect") as connect, \
                    patch("jogak.service.import_module") as load:
                self.assertEqual(main(self.flags + ["run", name]), 1)
                with self.assertRaises(ValueError):
                    service.profile(name)
                with self.assertRaises(ValueError):
                    service.endpoint(self.cache, name)
                load.assert_not_called()
                pull.assert_not_called()
                connect.assert_not_called()

    def test_run_routes_nginx_to_its_profile_and_propagates_timeout(self):
        image = {"config": {}, "digest": nginx.IMAGE.split("@")[1], "layers": []}
        with patch("sys.stderr", io.StringIO()), patch("jogak.__main__.pull", return_value=image), \
                patch("jogak.__main__.unpack"), patch.object(nginx, "plan") as prepare, \
                patch("jogak.device.Device.connect") as connect, patch.object(service, "serve") as serve:
            self.assertEqual(main(self.flags + ["run", "--timeout", "17", "nginx"]), 0)
            prepare.assert_called_once()
            prepare.return_value.pack.assert_called_once()
            serve.assert_called_once_with(connect.return_value,
                                          connect.return_value.stage.return_value.__enter__.return_value,
                                          prepare.return_value, self.cache, None, 17, name="nginx")

    def test_clients_select_their_session_and_preserve_arguments_and_exit_code(self):
        for command, profile, query in (("redis-cli", "redis", ["SET", "key", "two words"]),
                                        ("psql", "postgres", ["SELECT 1"]),
                                        ("mysql", "mysql", [])):
            with self.subTest(command=command), patch.object(service, "client", return_value=3) as client, \
                    patch("jogak.__main__.pull") as pull:
                self.assertEqual(main(self.flags + [command, *query]), 3)
                client.assert_called_once_with(self.cache, query, profile)
                pull.assert_not_called()

    def test_nested_payload_directories_precede_private_files(self):
        src = self.cache / "source"
        src.write_bytes(b"demo")
        dest = self.cache / "payload.tar"
        paths = ("share/postgresql/extension/plpgsql.control", "share/english/errmsg.sys")
        Plan(dict.fromkeys(paths, src), {}).pack(dest)
        with tarfile.open(dest) as archive:
            names = archive.getnames()
            self.assertEqual(len(names), len(set(names)))
            for name in paths:
                self.assertEqual(archive.extractfile(name).read(), b"demo")
                for parent in Path(name).parents:
                    if str(parent) != ".":
                        self.assertTrue(archive.getmember(str(parent)).isdir())
                        self.assertLess(names.index(str(parent)), names.index(name))
            self.assertTrue(all(entry.mode == 0o700 for entry in archive))

    def test_reject_unsafe_archive_names_and_directory_conflicts(self):
        src = self.cache / "source"
        src.touch()
        cases = [("",), (".",), ("/share/file",), ("share/../file",), ("share/./file",),
                 ("share//file",), ("share/file/",), (r"bin\x",), ("bin",), ("share", "share/x")]
        for paths in cases:
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                Plan(dict.fromkeys(paths, src), {}).pack(self.cache / "bad.tar")

    def test_nginx_supervisor_is_tied_to_its_pid_and_loopback_port(self):
        payload = Plan({}, {"nginx": ["./loader", "./bin/nginx"]})
        script = nginx.script(payload)
        subprocess.run(["sh", "-n", "-c", script], check=True)
        for fragment in ("./loader ./bin/nginx", "listen 127.0.0.1:$1;", "location = /health",
                         "return 200 '$nonce';", "daemon off;", 'kill -TERM "$pid"', "trap cleanup EXIT"):
            self.assertIn(fragment, script)
        self.assertNotIn("@NGINX@", script)

    def test_nginx_probe_accepts_only_the_matching_nonce_and_status(self):
        nonce = "a" * 64
        for status, body in ((200, nonce), (200, "b" * 64), (200, nonce + "extra"), (503, nonce)):
            with self.subTest(status=status, body=body), patch.object(nginx, "HTTPConnection") as http:
                connection = http.return_value
                response = connection.getresponse.return_value
                response.status = status
                response.read.return_value = body.encode()
                if status == 200 and body == nonce:
                    self.assertEqual(service.probe("nginx", 48321, nonce), "HTTP 200")
                else:
                    with self.assertRaises(RuntimeError):
                        service.probe("nginx", 48321, nonce)
                self.assertEqual(http.call_args.args[:2], ("127.0.0.1", 48321))
                connection.request.assert_called_once_with("GET", "/health")
                connection.close.assert_called_once()

    def test_endpoints_need_their_own_lock_and_ready_file(self):
        data = {"port": 48901, "password": "test"}
        with service.session(self.cache, "mysql") as db:
            self.assertEqual(db, self.cache / "mysql-session.json")
            with self.assertRaises(RuntimeError):
                service.endpoint(self.cache, "mysql")
            db.write_text(json.dumps(data))
            with service.session(self.cache, "postgres") as pg:
                pg.write_text(json.dumps({"port": 48902, "password": "other"}))
                self.assertEqual(service.endpoint(self.cache, "postgres")["port"], 48902)
                self.assertEqual(service.endpoint(self.cache, "mysql"), data)
                with self.assertRaises(RuntimeError), service.session(self.cache, "mysql"):
                    self.fail("duplicate session acquired")
            self.assertFalse(pg.exists())
            self.assertEqual(service.endpoint(self.cache, "mysql"), data)
        self.assertFalse(db.exists())
        db.write_text(json.dumps(data))
        with self.assertRaises(RuntimeError):
            service.endpoint(self.cache, "mysql")
