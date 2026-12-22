# JogakCloud agent guide

Help a person install a development server on their own ARM64 Android phone. Use their language. [한국어 빠른 시작](docs/Quickstart.md#한국어) · [English quickstart](docs/Quickstart.md#english) · [AI and MCP](docs/AI.md)

## Choose the correct mode

| Goal | First steps | How to verify |
|---|---|---|
| Try a disposable service over USB | Follow [Quickstart](docs/Quickstart.md). After a successful device check, run `.venv/bin/jogak run redis` for an authorized test. | Wait for `redis ready` and `PONG`. USB must stay connected. Ctrl+C deletes the session data. |
| Keep data on the phone | Use the [phone setup guide](docs/Phone-Setup.md) on ARM64 Android 10+. Install JogakCloud Setup, confirm the downloads and install JogakCloud. | Start nginx in JogakCloud and open `http://127.0.0.1:18081/health` in the phone’s browser at the default port. Expect `JogakCloud`. |
| Manage the installed app | See [Android controls](android/README.md) and [owner SSH](android/STUDIO.md). | `jogak phone` opens a private viewer. Closing it leaves the app services running. |
| Explain without changing anything | Read [llms.txt](llms.txt) and use the local MCP guide or installed host diagnostics. | State which checks ran and what still needs verification. |

For phone-only setup, offer the [official Setup APK](https://github.com/junegun/JogakCloud/releases/download/v2.0.0-alpha.8/JogakCloud-Setup-2.0.0-alpha.8-arm64.apk). The owner confirms both Android installations. Recommend Wi-Fi and 3 GB free. Setup retrieves and verifies archives from Docker Hub, Alpine and Termux. Do not require a computer, USB, ADB, CLI, MCP or a manual build. If the owner built their existing app, preserve their signing identity. Never uninstall an existing app to resolve a signature mismatch. The source build remains available for developers.

The first launch offers [24-hour server mode](android/README.md#24-hour-server-mode). **Not now** leaves it off. Android battery exemptions and the CPU wake lock are separate choices. Explain that the [battery test](android/README.md#24-hour-battery-test) checks local services and cannot predict a full day of runtime.

The four supported service profiles are nginx, Redis, PostgreSQL and MySQL. They share the Android kernel and user permissions. Check [the Compose subset](android/STUDIO.md) before suggesting a stack. Docker inside QEMU is a separate benchmark.

## Setup and diagnostics

- From the checkout root on macOS or Linux, `sh setup.sh` installs into `.venv` with Python 3.10+. Use `--lang ko` for Korean and `--mcp` for optional local MCP support. For an inspection-only request, use installed tools or read the guides.
- `.venv/bin/jogak doctor --json` checks only the computer. Exit 0 means ready in the requested scope. Exit 1 means a prerequisite needs attention. Inspect `status` and `next_step`. A host check cannot establish phone readiness.
- For a requested device check, `.venv/bin/jogak doctor --device --json` checks USB authorization and ARM64. If authorization is pending, the owner handles the prompt on the intended phone. Do not choose among multiple targets.
- MCP runs on the computer over stdio. `jogak_guide` takes `goal` of `usb` or `phone` and `language` of `en` or `ko`. `jogak_doctor` checks the host. Only servers started with `--device` expose `jogak_device` and `jogak_status`. The tools offer guidance and diagnostics. They do not install or operate services.

## Keep data private

Respect the requested scope. Installation help alone does not authorize replacing an APK, restoring over a DB, enabling network sharing, pairing keys or stopping existing workloads. Check for an existing installation before updates and preserve the original signing identity. Keep private URLs, device IDs, credentials, keys, application data, session files, backups and raw error logs out of chat, commits and issues. See [Security](SECURITY.md).

## When changing this repository

Use `python3 -B -Werror -m unittest discover -s tests` with Python 3.10+. With the MCP extra installed, use `.venv/bin/python -I tools/check_mcp.py` to verify the installed server without a phone. `python3 tools/check_source.py` checks staged files in a standalone Git checkout. See [Contributing](CONTRIBUTING.md) for Android and SSH checks. Report benchmark conditions from [RESULTS](benchmarks/RESULTS.md) when discussing performance.
