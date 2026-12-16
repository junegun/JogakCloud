"""Local Docker Desktop comparison, using one disposable Redis container at a time.

Run `docker --context desktop-linux pull --platform linux/arm64 <IMAGE>` first
with the digest below, then `python3 mac_docker.py > results.json`.
Requires the docker and docker-compose commands on macOS.
"""
import csv
import io
import json
import os
import platform
import secrets
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

IMAGE = "redis@sha256:55159ba0c16f0a9368b69f0d905d279f7dbeb2878ce87d33bf781f0eed59e8da"
DOCKER = ("docker", "--context", "desktop-linux")
LABEL = "dev.jogak.benchmark"
DATA = "/data:rw,nosuid,nodev,noexec,size=1m,mode=1777"
SERVER = """umask 077
printf 'requirepass %s\\n' "$(cat /proc/sys/kernel/random/uuid)" > /data/redis.conf
exec redis-server /data/redis.conf --bind 127.0.0.1 --port 6379 --dir /data --appendonly no --save '' --maxmemory 16mb --loglevel notice"""
CLIENT = """REDISCLI_AUTH=$(cut -d ' ' -f 2 /data/redis.conf)
test -n "$REDISCLI_AUTH"
export REDISCLI_AUTH
"""
READY = """for i in 1 2 3 4 5 6 7 8 9 10; do
    if test -s /data/redis.conf; then
        REDISCLI_AUTH=$(cut -d ' ' -f 2 /data/redis.conf)
        export REDISCLI_AUTH
        if test "$(redis-cli -h 127.0.0.1 --raw ping)" = PONG; then echo PONG; exit 0; fi
    fi
    sleep 0.05
done
exit 1"""
BENCH = CLIENT + """test "$(redis-cli -h 127.0.0.1 --raw set jogak:test ok)" = OK
test "$(redis-cli -h 127.0.0.1 --raw get jogak:test)" = ok
for n in 1 2 3; do
  redis-benchmark --csv -a "$REDISCLI_AUTH" -h 127.0.0.1 -p 6379 -t ping_mbulk,set,get -n 5000 -c 4 -d 16 -P 1
done"""
FIELDS = ("rps", "avg_ms", "min_ms", "p50_ms", "p95_ms", "p99_ms", "max_ms")
TESTS = ("PING_MBULK", "SET", "GET")
MODES = ("docker", "docker-compose", "docker-compose", "docker")
ENV = {key: os.environ[key] for key in ("HOME", "PATH", "TMPDIR") if key in os.environ}
ENV.update(DOCKER_CONTEXT="desktop-linux", COMPOSE_DISABLE_ENV_FILE="true")


def compose_yaml(name):
    command = json.dumps(["-ec", SERVER.replace("$", "$$")])
    return f"""services:
  cache:
    image: {IMAGE}
    platform: linux/arm64
    pull_policy: never
    container_name: {name}
    labels:
      {LABEL}: {name}
    network_mode: none
    cpus: 1.0
    cpuset: "0"
    mem_limit: 128m
    read_only: true
    user: redis
    cap_drop: [ALL]
    tmpfs:
      - "{DATA}"
    entrypoint: ["/bin/sh"]
    command: {command}
"""


def call(*args):
    p = subprocess.run(args, env=ENV, capture_output=True, text=True, timeout=45)
    if p.returncode:
        raise RuntimeError(f"{args[0]} failed ({p.returncode}): {p.stderr[:600]}")
    return p.stdout.strip()


def parse(rows):
    data = {t: [] for t in TESTS}
    for row in csv.reader(io.StringIO(rows)):
        if row and row[0] in TESTS:
            if len(row) != 8:
                raise ValueError("Unexpected benchmark columns")
            point = dict(zip(FIELDS, map(float, row[1:])))
            if point['rps'] <= 0 or not all(0 <= x < 1e10 for x in point.values()):
                raise ValueError("Invalid measurement")
            data[row[0]].append(point)
    if any(len(points) != 3 for points in data.values()):
        raise ValueError("Incomplete benchmark")
    return data


def trial(mode, folder):
    name = "jogak-bench-" + secrets.token_hex(10)
    cfg = folder / "compose.yaml"
    cfg.write_text(compose_yaml(name))
    compose = ("docker-compose", "--ansi", "never", "--env-file", os.devnull,
               "--project-directory", str(folder), "-p", name, "-f", str(cfg))
    listing = (*DOCKER, "ps", "-aq", "--no-trunc", "--filter", f"label={LABEL}={name}")
    if call(*listing):
        raise RuntimeError("Unexpected benchmark label collision")
    if mode == "docker":
        launch = (*DOCKER, "run", "--pull=never", "-d", "--name", name, "--platform", "linux/arm64",
                  "--label", f"{LABEL}={name}", "--network", "none", "--cpus", "1", "--cpuset-cpus", "0",
                  "--memory", "128m", "--read-only", "--user", "redis", "--cap-drop", "ALL",
                  "--tmpfs", DATA, "--entrypoint", "/bin/sh", IMAGE, "-ec", SERVER)
    else:
        call(*compose, "config", "--quiet")
        launch = (*compose, "up", "-d", "--no-build", "--pull", "never")
    try:
        start = time.perf_counter()
        call(*launch)
        detached = time.perf_counter()
        if call(*DOCKER, "exec", name, "sh", "-ec", READY) != "PONG":
            raise RuntimeError("No PONG")
        ready = time.perf_counter()
        ident = call(*listing)
        if not ident or "\n" in ident:
            raise RuntimeError("Expected one dedicated test container")
        fmt = "{{.HostConfig.NetworkMode}} {{.HostConfig.Memory}} {{.HostConfig.NanoCpus}} {{.HostConfig.CpusetCpus}} {{.HostConfig.ReadonlyRootfs}} {{.Config.User}} {{len .HostConfig.PortBindings}}"
        settings = call(*DOCKER, "inspect", "--format", fmt, ident)
        if settings != "none 134217728 1000000000 0 true redis 0":
            raise RuntimeError("Mismatched limits: " + settings)
        version = call(*DOCKER, "exec", ident, "redis-server", "--version")
        if "v=8.0.4 " not in version:
            raise RuntimeError("Unexpected Redis version")
        data = parse(call(*DOCKER, "exec", ident, "sh", "-ec", BENCH))
        return {"launcher": mode, "launch_return_ms": round(1000 * (detached-start), 1),
                "first_observed_pong_ms": round(1000 * (ready-start), 1), "redis": version, "runs": data}
    finally:
        if call(*listing):
            if mode == "docker-compose":
                call(*compose, "down", "-t", "3", "--volumes")
            else:
                ident = call(*listing)
                call(*DOCKER, "stop", "-t", "3", ident)
                call(*DOCKER, "rm", "-v", ident)
        if call(*listing):
            raise RuntimeError("Test container still present")


def main():
    endpoint = call("docker", "context", "inspect", "desktop-linux", "--format", "{{.Endpoints.docker.Host}}")
    if platform.system() != "Darwin" or not endpoint.startswith("unix://"):
        raise SystemExit("Use a local Mac Docker Desktop context")
    arch = call(*DOCKER, "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", IMAGE)
    if arch != "linux/arm64":
        raise SystemExit("Pull the linux/arm64 image first")
    result = dict(cpu=call("sysctl", "-n", "machdep.cpu.brand_string"),
                  docker_engine=call(*DOCKER, "version", "--format", "{{.Server.Version}} {{.Server.Os}}/{{.Server.Arch}}"),
                  compose=call("docker-compose", "version", "--short"),
                  image=IMAGE, clients=4, data_bytes=16, pipeline=1, requests_per_run=5000,
                  cpuset="0", cpus=1, memory_mib=128, redis_maxmemory_mib=16,
                  persistence=False, transport="loopback TCP, inside container", launches=[])
    with tempfile.TemporaryDirectory(prefix="jogak-compose-") as tmp:
        for mode in MODES:
            row = trial(mode, Path(tmp))
            result["launches"].append(row)
            print(mode, row["first_observed_pong_ms"], "ms to PONG, cleanup verified", file=sys.stderr)
            time.sleep(1)
    for mode in dict.fromkeys(MODES):
        rows = [x for x in result['launches'] if x['launcher'] == mode]
        result[mode] = {t: {k: statistics.median(p[k] for x in rows for p in x["runs"][t])
                            for k in FIELDS} for t in TESTS}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
