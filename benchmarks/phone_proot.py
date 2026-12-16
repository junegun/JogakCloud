"""Compare JogakCloud with the Termux build of PRoot on one authorized USB phone.

Use a spare device. No app installation or changes to existing Redis services.
Every run stages a fresh payload and uses a random authenticated loopback port.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import argparse
import hashlib
import json
import time
import secrets
import shlex
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "android")]
import distro_runtime
from jogak import bench, elf, layers, registry, service
from jogak.device import Device

PROOT = {"libjcproot.so": "proot", "libjcprootloader.so": "loader",
         "libjctalloc.so": "libtalloc.so.2", "libandroid-shmem.so": "libandroid-shmem.so"}


def prepare(temp):
    image = registry.pull(service.IMAGE, Path.home() / ".cache/jogak")
    layers.unpack(image["layers"], temp / "root")
    payload = elf.plan(temp / "root", bench.REDIS)
    distro_runtime.CACHE.mkdir(exist_ok=True, parents=True)
    with ZipFile(temp / "tools.zip", "w") as z:
        distro_runtime._tools(z)
    with ZipFile(temp / "tools.zip") as z:
        for src, name in PROOT.items():
            target = temp / name
            target.write_bytes(z.read(distro_runtime.NATIVE + src))
            payload.files["pr/" + name] = target
    payload.pack(temp / "payload.tar")
    return payload


def measure(device, base, payload, cpu, mode):
    prefix = []
    script = bench._SCRIPT.replace("timeout -k 2 30 ", "timeout -k 2 110 ")
    if mode in ("proot", "proot-server"):
        prefix = ["env", f"LD_LIBRARY_PATH={base}/pr", f"PROOT_LOADER={base}/pr/loader",
                  f"PROOT_TMP_DIR={base}", "PROOT_NO_SECCOMP=1", "PROOT_DONT_SHARE_LIBANDROID_SHMEM=1",
                  "./pr/proot", "--kill-on-exit", "-0", "-r", base, "-b", "/dev",
                  "-b", "/proc", "-w", "/"]
        script = script.replace('--dir "$PWD"', '--dir /')
    for marker, name in zip(("@SERVER@", "@CLI@", "@BENCH@"), ("server", "cli", "benchmark")):
        wrap = [] if mode == "proot-server" and name != "server" else prefix
        script = script.replace(marker, shlex.join(wrap + payload.commands["redis-" + name]))
    args = ["sh", "-c", script, "bench", str(40000 + secrets.randbelow(20000))]
    result = bench.parse(device.shell(device.launch(base, args, cpu, 120), 135))
    return dict(launcher=mode, runs=result["runs"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--proot-server-only", action="store_true",
                        help="run only the server under PRoot, leaving the load generator direct")
    args = parser.parse_args()
    device = Device.connect(args.model)
    with TemporaryDirectory() as folder:
        temp = Path(folder)
        payload = prepare(temp)
        results = dict(model=device.model, image=service.IMAGE, cpu=args.cpu, nice=16,
                       proot="5.1.107.105", clients=4, data_bytes=16, pipeline=1, requests_per_run=5000,
                       payload_sha256={p: hashlib.sha256(f.read_bytes()).hexdigest()
                                       for p, f in sorted(payload.files.items())}, launches=[])
        mode = "proot-server" if args.proot_server_only else "proot"
        for name in ("jogak", mode, mode, "jogak"):
            print("Starting", name, file=sys.stderr, flush=True)
            with device.stage(temp / "payload.tar") as base:
                device.shell(f"cd {base} && mkdir dev proc tmp")
                results["launches"].append(measure(device, base, payload, args.cpu, name))
            time.sleep(2)
        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
