"""Short, isolated-data Redis benchmark using the exact binaries from an image."""
import csv
import io
import secrets
import shlex
import statistics

from .device import Device
from .elf import Plan

REDIS = [f"/usr/local/bin/redis-{name}" for name in ("server", "cli", "benchmark")]
TESTS = ("PING_MBULK", "SET", "GET")
FIELDS = ("rps", "avg_ms", "min_ms", "p50_ms", "p95_ms", "p99_ms", "max_ms")

# Loopback only. Refuse to connect until our process has logged that it is ready.
# The server timeout also bounds its lifetime if the host disconnects.
_SCRIPT = r"""
set -eu
export REDISCLI_AUTH=$(cat /proc/sys/kernel/random/uuid)
test -n "$REDISCLI_AUTH"
echo "requirepass $REDISCLI_AUTH" > redis.conf
timeout -k 2 30 @SERVER@ ./redis.conf --bind 127.0.0.1 --port "$1" --dir "$PWD" \
    --appendonly no --save "" --maxmemory 16mb --loglevel notice >redis.log 2>&1 &
pid=$!
trap 'kill -TERM "$pid" 2>/dev/null || true' EXIT
for n in 1 2 3 4 5 6 7 8 9 10; do
    if grep -q "Ready to accept connections" redis.log; then break; fi
    sleep 0.1
done
kill -0 "$pid" && grep -q "Ready to accept connections" redis.log || {
    echo 'Test Redis failed to start on its private loopback port' >&2
    exit 1
}
test "$(@CLI@ -h 127.0.0.1 -p "$1" --raw set jogak:test ok)" = OK
test "$(@CLI@ -h 127.0.0.1 -p "$1" --raw get jogak:test)" = ok
for n in 1 2 3; do
    @BENCH@ --csv -a "$REDISCLI_AUTH" -h 127.0.0.1 -p "$1" \
        -t ping_mbulk,set,get -n 5000 -c 4 -d 16 -P 1
done
@CLI@ -h 127.0.0.1 -p "$1" --raw shutdown nosave
wait "$pid"
trap - EXIT
"""


def parse(text: str) -> dict:
    series = {test: [] for test in TESTS}
    for row in csv.reader(io.StringIO(text)):
        if not row or row[0] not in series:
            continue
        if len(row) != len(FIELDS) + 1:
            raise ValueError("Unexpected Redis benchmark format")
        values = dict(zip(FIELDS, map(float, row[1:])))
        if not 0 < values["rps"] < 1e10 or not all(0 <= v < 1e10 for v in values.values()):
            raise ValueError("Invalid measurement")
        series[row[0]].append(values)
    if not all(len(x) == 3 for x in series.values()):
        raise ValueError("Incomplete Redis benchmark")
    medians = {cmd: {k: statistics.median(row[k] for row in rows) for k in FIELDS}
               for cmd, rows in series.items()}
    return {"runs": series, "median": medians, "requests_per_run": 5000,
            "clients": 4, "data_bytes": 16, "pipeline": 1, "transport": "loopback TCP"}


def benchmark(device: Device, base: str, plan: Plan, cpu: int | None) -> dict:
    script = _SCRIPT
    for marker, name in zip(("@SERVER@", "@CLI@", "@BENCH@"), ("server", "cli", "benchmark")):
        script = script.replace(marker, shlex.join(plan.commands["redis-" + name]))
    args = ["sh", "-c", script, "bench", str(40000 + secrets.randbelow(20000))]
    cmd = device.launch(base, args, cpu, 40)
    return parse(device.shell(cmd, 50))
