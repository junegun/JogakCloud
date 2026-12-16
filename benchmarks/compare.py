"""Recompute the public cross-runtime Redis table from the checked-in samples."""
from pathlib import Path
from statistics import median
import csv
import json

HERE = Path(__file__).resolve().parent
OPERATIONS = ("PING_MBULK", "SET", "GET")


def read(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def summarize(data, name):
    launches = [batch for batch in data["launches"] if batch["launcher"] == name]
    if len(launches) != 2:
        raise ValueError(f"Expected two launches for {name}")
    stats = {}
    for op in OPERATIONS:
        samples = []
        for batch in launches:
            one = batch["runs"][op]
            if len(one) != 3:
                raise ValueError(f"Expected three {op} runs per launch")
            for p in one:
                if not (0 < p["rps"] < 1e10 and 0 <= p["p95_ms"] < 1e6):
                    raise ValueError(f"Invalid {name} observation")
            samples.extend(one)
        speed = [p["rps"] for p in samples]
        stats[op] = dict(rps=median(speed), p95_ms=median(r["p95_ms"] for r in samples),
                         low=min(speed), high=max(speed), count=len(samples))
    return stats


def compare():
    usb = read("phone-proot.json")
    server = read("phone-server.json")
    vm = read("phone-vm.json")
    desktop = read("mac-docker.json")
    expected = (4, 5000, 16, 1)
    for data in (usb, server, vm, desktop):
        if tuple(data[k] for k in ("clients", "requests_per_run", "data_bytes", "pipeline")) != expected:
            raise ValueError("Mismatched request settings")
        if data["image"] != usb["image"]:
            raise ValueError("Mismatched Redis digest")
    if server["payload_sha256"] != usb["payload_sha256"]:
        raise ValueError("PRoot companion control uses different binaries")
    for data, a, b in ((usb, "jogak", "proot"), (server, "jogak", "proot-server"),
                       (vm, "docker", "compose"), (desktop, "docker", "docker-compose")):
        if [run["launcher"] for run in data["launches"]] != [a, b, b, a]:
            raise ValueError("Unexpected launch order")
    payload = read("guest/redis.json")
    if (payload["source"] != usb["image"] or len(payload["files"]) != 9 or
            any(usb["payload_sha256"].get(k) != v for k, v in payload["files"].items())):
        raise ValueError("Guest Redis runtime differs from the direct phone payload")
    return {
        "Z Flip5 · JogakCloud USB": summarize(usb, "jogak"),
        "Z Flip5 · Termux PRoot": summarize(usb, "proot"),
        "Z Flip5 · QEMU + Docker": summarize(vm, "docker"),
        "Z Flip5 · QEMU + Compose": summarize(vm, "compose"),
        "Z Flip5 · Direct client control": summarize(server, "jogak"),
        "Z Flip5 · PRoot server only": summarize(server, "proot-server"),
        "Mac M4 · Docker Desktop": summarize(desktop, "docker"),
        "Mac M4 · Docker Compose": summarize(desktop, "docker-compose"),
    }


def table():
    yield "| Runtime | PING_MBULK/s | SET/s | GET/s | GET p95 (ms) | GET min–max (/s) |"
    yield "|---|---:|---:|---:|---:|---:|"
    for label, row in compare().items():
        rates = " | ".join(f"{row[op]['rps']:,.0f}" for op in OPERATIONS)
        get = row["GET"]
        yield (f"| {label} | {rates} | {get['p95_ms']:.3f} | "
               f"{get['low']:,.0f}–{get['high']:,.0f} |")


def power_table():
    """Summarize the separate, ordered app-UID trial with AOF enabled."""
    phases = {"wired": "USB connected", "battery": "Battery, USB disconnected"}
    expected = [(phase, str(i), op) for phase in phases for i in range(1, 7) for op in OPERATIONS]
    with (HERE / "usb-power.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if [(r["phase"], r["round"], r["operation"]) for r in rows] != expected:
        raise ValueError("Incomplete or reordered USB power observations")
    yield "| Z Flip5 · Redis 8.0.4 · AOF | PING_MBULK/s | SET/s | GET/s | GET p95 (ms) | GET min–max (/s) |"
    yield "|---|---:|---:|---:|---:|---:|"
    for phase, label in phases.items():
        rates = []
        for op in OPERATIONS:
            group = [r for r in rows if r["phase"] == phase and r["operation"] == op]
            rps = [float(r["requests_per_second"]) for r in group]
            p95 = [float(r["p95_ms"]) for r in group]
            if not all(0 < v < 1e10 for v in rps) or not all(0 <= v < 1e6 for v in p95):
                raise ValueError("Invalid USB power observation")
            rates.append(f"{median(rps):,.0f}")
            if op == "GET":
                latency = f"{median(p95):.3f}"
                spread = f"{min(rps):,.0f}–{max(rps):,.0f}"
        yield " | ".join(["", label, *rates, latency, spread, ""]).strip()


if __name__ == "__main__":
    print("\n".join(table()))
    print()
    print("\n".join(power_table()))
