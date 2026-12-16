"""Rebuild the Redis tables from the two phone runs and their baselines."""
import csv
import json
from pathlib import Path
from statistics import median

BASE = Path(__file__).resolve().parent
TESTS = ("PING_MBULK", "SET", "GET")


def load_samples():
    """The CSV label 'Docker' specifically means Docker inside QEMU TCG."""
    with (BASE / "baselines.csv").open(newline="", encoding="utf-8") as source:
        previous = list(csv.DictReader(source))
    current = [json.loads((BASE / f"flip5-{n}.json").read_text(encoding="utf-8")) for n in (1, 2)]
    for key in ("model", "cpu", "digest", "transport", "platform"):
        if current[0][key] != current[1][key]:
            raise ValueError(f"Cannot pool different {key} values")
    for record in previous + current:
        requests = record["requests"] if "requests" in record else record["requests_per_run"]
        settings = tuple(map(int, (requests, record["clients"], record["data_bytes"], record["pipeline"])))
        if settings != (5000, 4, 16, 1):
            raise ValueError(f"Unexpected benchmark settings: {settings}")
    for test in TESTS:
        groups = []
        for env in ("Android", "Docker"):
            rows = [r for r in previous if r["environment"] == env and r["test"] == test]
            if sorted(row["run"] for row in rows) != ["1", "2", "3"]:
                raise ValueError(f"Incomplete or duplicate baseline: {env} {test}")
            groups.append(rows)
        if any(len(batch["runs"][test]) != 3 for batch in current):
            raise ValueError(f"Incomplete JogakCloud sample: {test}")
        # Pool all six raw runs. Averaging the two per-file medians gives a different answer.
        groups.append([row for batch in current for row in batch["runs"][test]])
        yield test, groups


def main():
    latency = []
    print("| 명령 | Android 직접 실행 | QEMU TCG + Docker | JogakCloud | 직접 실행 대비 | QEMU TCG + Docker 대비 |")
    print("|---|---:|---:|---:|---:|---:|")
    for test, groups in load_samples():
        direct, vm, jogak = [median(float(r["rps"]) for r in group) for group in groups]
        print(f"| {test} | {direct:,.0f} | {vm:,.0f} | {jogak:,.0f} | {jogak/direct:.1%} | {jogak/vm:.1f}배 |")
        p95 = [median(float(r["p95_ms"]) for r in group) for group in groups]
        latency.append(f"| {test} | {p95[0]:.3f} | {p95[1]:.3f} | {p95[2]:.3f} |")
    print("\n| 명령 | Android 직접 실행 p95 (ms) | QEMU TCG + Docker p95 (ms) | JogakCloud p95 (ms) |")
    print("|---|---:|---:|---:|")
    print(*latency, sep="\n")


if __name__ == "__main__":
    main()
