"""Real SSH + PTY smoke test using disposable localhost keys. No phone needed."""
from pathlib import Path
import os
import select
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from jogak import ssh


def expect(stream, value):
    deadline = time.monotonic() + 5
    buffer = bytearray()
    while value not in buffer:
        if not select.select([stream], [], [], max(0, deadline - time.monotonic()))[0]:
            raise TimeoutError("waiting for test shell")
        chunk = os.read(stream.fileno(), 4096)
        if not chunk:
            raise RuntimeError("test shell closed early")
        buffer.extend(chunk)
    return bytes(buffer)


def check_pty(exe, env):
    with subprocess.Popen([exe, "--pty", "/bin/sh", "-i"], env=env, cwd=env["HOME"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        try:
            def write(data):
                process.stdin.write(data)
                process.stdin.flush()
            write(b"test -t 0 && printf 'tty-%s\\n' ready\n")
            assert b"printf " not in expect(process.stdout, b"tty-ready")
            write(b"sleep 10\n")
            time.sleep(0.2)
            write(b"\x03")
            time.sleep(0.2)
            write(b"printf 'ctrl-%s\\n' ok\n")
            expect(process.stdout, b"ctrl-ok")
            write(b"sleep 10\n")
            time.sleep(0.2)
            process.stdin.close()
            process.wait(2)
        finally:
            if process.poll() is None:
                process.kill()


def check_ssh(exe, env, tty):
    with tempfile.TemporaryDirectory(dir=env["HOME"]) as work:
        folder = Path(work)
        public = ssh._identity(folder)
        with subprocess.Popen([exe, public, "/bin/sh"], cwd=folder, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
            try:
                if not select.select([process.stdout], [], [], 5)[0]:
                    raise TimeoutError("starting local SSH endpoint")
                result = process.stdout.readline().decode("ascii").strip()
                port, host = ssh._address("Result: Bundle[{ssh=" + result + "}]")
                command = "test -t 0 && printf PTY" if tty else "printf one; printf two >&2; exit 37"
                args = ssh._client(folder, port, host, command, tty)
                reply = subprocess.run(args, cwd=folder, env=env, input=b"", capture_output=True, timeout=10)
                if tty:
                    assert reply.returncode == 0 and reply.stdout == b"PTY"
                else:
                    assert reply.returncode == 37 and reply.stdout == b"one" and reply.stderr == b"two"
                process.wait(3)
            finally:
                if process.poll() is None:
                    process.kill()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="jogak-ssh-smoke-") as tmp:
        binary = Path(tmp) / "endpoint"
        subprocess.run(["go", "build", "-mod=readonly", "-buildvcs=false", "-trimpath", "-o", binary, "."],
                       cwd=HERE, check=True)
        environment = dict(HOME=tmp, PATH="/usr/bin:/bin", TERM="dumb", PS1="jogak $ ")
        check_pty(binary, environment)
        check_ssh(binary, environment, False)
        check_ssh(binary, environment, True)
    print("Local SSH host pinning, output, exit status, PTY, Ctrl+C and EOF passed.")
