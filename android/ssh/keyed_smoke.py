"""Check keyed mode with fresh local OpenSSH identities and a dummy panel."""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import os
import socket
import subprocess
import tempfile

from smoke import HERE, expect, ssh


class CheckPanel(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"verified")

    def log_message(self, *args):
        pass


@contextmanager
def server(exe, home, key, panel):
    host = home / "host"
    env = dict(PATH="/usr/bin:/bin", HOME=str(home), JOGAK_PANEL_URL=panel)
    env["JOGAK_KEY_SHELLS"] = json.dumps({
        "jogak-ubuntu": {"argv": [str(home / "app==sh")], "env": ["TEST_PATH=/data/app==/lib"]}
    })
    command = [exe, "--key-server", host, key, "/bin/sh"]
    with subprocess.Popen(command, cwd=home / "workspace", env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        try:
            reply = expect(child.stdout, b"\n").decode("ascii").strip()
            port, hostpub = ssh._address(f"Result: Bundle[{{ssh={reply}}}]")
            assert host.stat().st_mode & 0o777 == 0o600
            assert host.stat().st_size == 32
            (home / "known").write_text(f"[127.0.0.1]:{port} ssh-ed25519 {hostpub}\n")
            yield port, hostpub
        finally:
            child.stdin.close()
            try:
                assert child.wait(3)==0
            except subprocess.TimeoutExpired:
                child.kill()
                raise


def exercise(exe, home, panel):
    agent = "jogak@127.0.0.1"
    (home / "app==sh").symlink_to("/bin/sh")
    key = ssh._identity(home)
    other = home / "other"
    other.mkdir()
    ssh._identity(other)
    root = home / "workspace"
    root.mkdir()
    (root / "escape").symlink_to("../other")
    (root / "link").symlink_to("../host")
    (root / ".hidden").write_text("hidden")
    source = os.urandom(99001)
    (home / "upload").write_bytes(source)

    def options(port, identity="owner"):
        return ["-F", os.devnull, "-i", identity, "-o", f"Port={port}",
                "-o", "BatchMode=yes", "-o", "IdentityAgent=none", "-o", "IdentitiesOnly=yes",
                "-o", "UserKnownHostsFile=known", "-o", "GlobalKnownHostsFile=/dev/null",
                "-o", "StrictHostKeyChecking=yes", "-o", "ExitOnForwardFailure=yes"]

    def call(*argv, data=b""):
        return subprocess.run(argv, cwd=home, capture_output=True, timeout=8, input=data)

    addr = f"http://127.0.0.1:{panel.server_port}/" + "a"*64 + "/"
    with server(exe, home, key, addr) as (port, identity):
        guest = call("ssh", *options(port), "jogak-ubuntu@127.0.0.1",
                     'test -z "$JOGAK_KEY_SHELLS$JOGAK_PANEL_URL" && printf "%s" "$TEST_PATH"')
        assert guest.returncode == 0 and guest.stdout == b"/data/app==/lib"
        assert call("ssh", *options(port), "jogak-debian@127.0.0.1", "exit 0").returncode != 0
        bad = call("ssh", *options(port, "other/owner"), agent, "exit 0")
        assert bad.returncode != 0
        ok = call("ssh", *options(port), agent, 'test -z "$JOGAK_PANEL_URL" && printf valid')
        assert ok.returncode == 0 and ok.stdout == b"valid"
        assert call("ssh", *options(port), "-W", f"localhost:{panel.server_port}", agent).returncode != 0
        with socket.socket() as otherport:
            otherport.bind(("127.0.0.1", 0))
            otherport.listen()
            reply = call("ssh", *options(port), "-W", f"127.0.0.1:{otherport.getsockname()[1]}", agent)
            assert reply.returncode != 0
        with socket.socket() as temp:
            temp.bind(("127.0.0.1", 0))
            local = temp.getsockname()[1]
        tunnel = f"127.0.0.1:{local}:127.0.0.1:{panel.server_port}"
        with subprocess.Popen(["ssh", "-T", *options(port), "-L", tunnel, agent, "jogak:files"],
                              cwd=home, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as client:
            try:
                assert expect(client.stdout, b"\n").decode().strip() == addr
                for _ in range(3):
                    conn = HTTPConnection("127.0.0.1", local, timeout=4)
                    conn.request("GET", "/status")
                    assert conn.getresponse().read() == b"verified"
                    conn.close()
                def sftp(script):
                    return call("sftp", "-q", "-b", "-", *options(port), agent, data=script.encode())
                transfer = sftp("mkdir cloud\nput upload cloud/파일.bin\nls -l cloud\n"
                                "rename cloud/파일.bin cloud/a\nget cloud/a download\nrm cloud/a\nrmdir cloud\n")
                assert transfer.returncode == 0, (transfer.stdout, transfer.stderr)
                assert (home/"download").read_bytes() == source
                for name in ("link","escape/owner",".hidden"):
                    assert sftp("get "+name+" denied\n").returncode != 0
                    assert not (home/"denied").exists()
                assert sftp("put upload link\n").returncode != 0
                assert sftp("put upload escape/denied\n").returncode != 0
                assert not (other/"denied").exists()
            finally:
                client.terminate()
                client.wait(3)
    with server(exe, home, key, addr) as (second_port, next_host):
        assert next_host == identity
        assert call("ssh", *options(second_port), "-tt", agent, "test -t 0").returncode == 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="jogak-key-smoke-") as tmp:
        directory = Path(tmp)
        binary = directory / "endpoint"
        subprocess.run(["go", "build", "-mod=readonly", "-buildvcs=false", "-trimpath", "-o", binary, "."],
                       cwd=HERE, check=True)
        with ThreadingHTTPServer(("127.0.0.1", 0), CheckPanel) as http:
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                exercise(binary, directory, http)
            finally:
                http.shutdown()
                thread.join()
    print("SSH host reuse, key-only authentication, PTY, SFTP, workspace boundaries and panel forwarding passed.")
