"""A low-priority loopback-only nginx serving a single ephemeral page."""
from http.client import HTTPConnection
import shlex
from .elf import plan as elf_plan

IMAGE = "nginx@sha256:1be286f7dd7d6e6be04f46e8df36d0084b05aa3d7fd3c6ebda3e1eff4e5b665d"


def plan(root):
    return elf_plan(root, ["/usr/sbin/nginx"])


def script(payload):
    return _SCRIPT.replace("@NGINX@", shlex.join(payload.commands["nginx"]))


_SCRIPT = r"""
set -eu
IFS= read -r -t 10 nonce
test "${#nonce}" -eq 64
cat >nginx.conf <<EOF
worker_processes 1;
master_process off;
daemon off;
pid nginx.pid;
error_log stderr notice;
events { worker_connections 64; }
http {
    access_log off;
    client_body_temp_path tmp-client;
    proxy_temp_path tmp-proxy;
    fastcgi_temp_path tmp-fastcgi;
    uwsgi_temp_path tmp-uwsgi;
    scgi_temp_path tmp-scgi;
    server {
        listen 127.0.0.1:$1;
        location = /health { default_type text/plain; return 200 '$nonce'; }
        location / {
            default_type text/html;
            return 200 '<!doctype html><html lang="en"><meta name="viewport" content="width=device-width"><title>JogakCloud | nginx</title><body style="background:#e4f4ff;color:#172949;font:20px system-ui;margin:14vw"><p style="color:#285abd">JogakCloud &nbsp; / &nbsp; ANDROID ARM64</p><h1>nginx is running.</h1><p>This response came from your phone over USB.</p></body></html>';
        }
    }
}
EOF
unset nonce
@NGINX@ -p "$PWD/" -e stderr -c nginx.conf </dev/null >nginx.log 2>&1 &
pid=$!
cleanup() {
    trap - EXIT HUP INT TERM
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
for n in 1 2 3 4 5 6 7 8 9 10; do
    kill -0 "$pid" 2>/dev/null || break
    if test -s nginx.pid && test "$(cat nginx.pid)" = "$pid"; then
        echo "READY $pid"
        while IFS= read -r -t 15 pulse; do
            test "$pulse" = tick || exit 0
            kill -0 "$pid" 2>/dev/null || exit 1
        done
        exit 0
    fi
    sleep 0.1
done
tail -n 3 nginx.log >&2
exit 1
"""


def probe(port, nonce):
    conn = HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        conn.request("GET", "/health")
        r = conn.getresponse()
        if r.status != 200 or r.read(128) != nonce.encode("ascii"):
            raise RuntimeError("nginx health check failed")
    finally:
        conn.close()
