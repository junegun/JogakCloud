"""Command-line interface for JogakCloud."""
from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .bench import REDIS, benchmark
from .device import Device
from .elf import plan
from .layers import unpack
from .registry import pull
from . import __version__, service as services


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="jogak", description="JogakCloud · Manage an Android app over USB or SSH, or start disposable ARM64 services over USB.")
    cli.add_argument("--version", action="version", version=f"JogakCloud {__version__} (jogak)")
    cli.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "jogak")
    cli.add_argument("--model", help="require a matching Android model, e.g. SM-F731N")
    cli.add_argument("--cpu", type=int, help="optional CPU index for reproducible measurements")
    tasks = cli.add_subparsers(dest="task", required=True)
    doctor = tasks.add_parser("doctor", help="check local USB prerequisites without starting a service")
    doctor.add_argument("--device", action="store_true", help="check USB authorization and the ARM64 ABI with ADB")
    doctor.add_argument("--json", action="store_true", help="print a redacted machine-readable report")
    doctor.add_argument("--lang", choices=("en", "ko"), default="en", help="language for human-readable results")
    mcp = tasks.add_parser("mcp", help="serve local setup guidance over stdio (optional MCP extra)")
    mcp.add_argument("--device", action="store_true", help="also offer read-only USB and app status tools")
    mcp.add_argument("--print-config", action="store_true", help="print JSON for a local MCP client and exit")
    check = tasks.add_parser("inspect", help="check an image and optionally resolve a binary without a phone")
    check.add_argument("image")
    check.add_argument("program", nargs="?")
    run = tasks.add_parser("run", help="start nginx, redis, postgres, mysql or run a trusted ARM64 executable")
    run.add_argument("--timeout", type=int, help="seconds until stop (a service runs until Ctrl+C by default)")
    run.add_argument("image")
    run.add_argument("program", nargs="?", help="absolute path of an ARM64 ELF, optional for supported services")
    run.add_argument("arguments", nargs=argparse.REMAINDER)
    bench = tasks.add_parser("bench-redis", help="measure a disposable Redis instance from an Alpine Redis image")
    bench.add_argument("image")
    for command, name in services.CLIENTS.items():
        client = tasks.add_parser(command, help=f"connect to the active JogakCloud {name} via USB")
        client.add_argument("arguments", nargs=argparse.REMAINDER)
    for name, help_text in (("dashboard", "manage disposable services over USB (data removed on stop)"),
                            ("phone", "open the persistent Android app dashboard over USB")):
        board = tasks.add_parser(name, help=help_text)
        board.add_argument("--no-open", action="store_true", help="print the address without opening a browser")
    for name,desc in (("backup","save an encrypted copy of the phone app's databases"),
                      ("verify","test an encrypted archive in a private scratch directory"),
                      ("restore","replace the phone app's data from an encrypted backup")):
        archive=tasks.add_parser(name,help=desc)
        archive.add_argument("file",type=Path,help="local .jogak backup file")
    from . import ssh, studio, windows
    windows.register(tasks)
    ssh.register(tasks)
    studio.register(tasks)
    return cli


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    if argv is None:
        # A terminal hangup should unwind the same context managers as Ctrl+C.
        for sig in (signal.SIGHUP, signal.SIGTERM):
            signal.signal(sig, signal.default_int_handler)
    try:
        start = time.monotonic()
        if args.task == "doctor":
            from .doctor import main as doctor
            return doctor(args)
        if args.task == "mcp":
            from .mcp_server import main as mcp
            return mcp(args)
        if args.task == "windows":
            from .windows import main as windows
            return windows(args)
        if args.task in ("ssh","key","files","sftp"):
            from .ssh import main as ssh
            return ssh(args)
        if args.task in ("install","compose","probe","catalog"):
            from .studio import main as studio
            return studio(args)
        if args.task == "dashboard":
            from .dashboard import main as dashboard
            return dashboard(args)
        if args.task in ("backup","restore","verify"):
            from .archive import main as archive
            return archive(args)
        if args.task == "phone":
            from .phone import main as phone
            return phone(args)
        if args.task in services.CLIENTS:
            return services.client(args.cache, args.arguments, services.CLIENTS[args.task])
        service = args.task == "run" and args.program is None
        profile = None
        if service:
            name = "redis" if args.image in ("redis:8.0.4-alpine", services.IMAGE) else args.image
            if name not in services.SERVICES or args.arguments:
                raise ValueError("Use jogak run {nginx,redis,postgres,mysql} or an absolute executable path")
            profile = services.profile(name)
            args.image = profile.IMAGE if profile else services.IMAGE
            args.program = None if profile else services.SERVER
            print(f"Preparing {name} · linux/arm64", file=sys.stderr, flush=True)
        if service and name == "mysql":
            img = pull(args.image, args.cache, only_layers=profile._LAYERS)
        else:
            img = pull(args.image, args.cache)
        info = {"image": args.image, "digest": img["digest"], "platform": "linux/arm64",
                "layer_count": len(img["layers"])}
        config = img["config"].get("config") or {}
        programs = REDIS if args.task == "bench-redis" else ([args.program] if args.program else [])
        with tempfile.TemporaryDirectory(prefix="jogak-") as tmp:
            root = Path(tmp) / "root"
            extract = getattr(profile, "unpack", unpack)
            extract(img["layers"], root)
            payload = profile.plan(root) if profile else plan(root, programs)
            info["payload"] = sorted(payload.files)
            info["payload_bytes"] = sum(f.stat().st_size for f in payload.files.values())
            if args.task == "inspect":
                info.update(entrypoint=config.get("Entrypoint"), cmd=config.get("Cmd"))
                print(json.dumps(info, indent=2))
                return 0
            device = Device.connect(args.model)
            archive = Path(tmp) / "payload.tar"
            payload.pack(archive)
            info.update(model=device.model, cpu=args.cpu)
            print(f"{device.model} · {args.image.split('@')[0]} · {img['digest']}", file=sys.stderr)
            print("Trusted programs only. Running as Android shell without container isolation.", file=sys.stderr)
            with device.stage(archive) as base:
                if service:
                    services.serve(device, base, payload, args.cache, args.cpu, args.timeout, name=name)
                    return 0
                if args.task == "run":
                    command = payload.commands[Path(args.program).name] + args.arguments
                    return device.run(base, command, args.cpu, 20 if args.timeout is None else args.timeout)
                info.update(benchmark(device, base, payload, args.cpu))
        info["wall_seconds_including_pull"] = round(time.monotonic() - start, 3)
        print(json.dumps(info, indent=2))
        return 0
    except KeyboardInterrupt:
        print("Phone dashboard tunnel closed." if args.task == "phone" else "JogakCloud stopped.", file=sys.stderr)
        return 130
    except subprocess.TimeoutExpired:
        print("jogak: USB command timed out", file=sys.stderr)
        return 1
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"jogak: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
