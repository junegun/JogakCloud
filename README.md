# JogakCloud ☁️

[한국어](README.ko.md) · [Compare tools](COMPARISON.md#english) · [Build the app](android/README.md#build) · [Security](SECURITY.md) · [Release notes](CHANGELOG.md)

**Run nginx, Redis, PostgreSQL and MySQL on a spare ARM64 Android phone without root.** Start a disposable Redis instance from your laptop with `jogak run redis`, or build the Android app to keep your databases on the phone after you disconnect.

**v2.0.0-alpha.4 · Source only.** Best for local development and test data. The Android app and CLI have different storage lifetimes. No APK or bundled server binaries are attached to this release.

**[First installation](docs/Quickstart.md#english) · [Phone setup without a permanent USB connection](docs/Phone-Setup.md#english) · [AI and MCP setup](docs/AI.md#english)**

![JogakCloud web dashboard with four running services and local addresses, using demo data](docs/dashboard-en.png)

*The phone-hosted dashboard, shown through the USB viewer with sample data.*

## Pick a workflow

| You want to… | Start here | What happens when you stop |
|---|---|---|
| Test a service without installing an app | `jogak run redis` or `jogak dashboard` | Stopping the temporary service **deletes its data**. Keep USB connected. |
| Keep a small development database | [Build and install the app](android/README.md#build), then press **Start** | Data stays in the app across normal stops. Uninstalling or clearing storage deletes it. |
| Manage the running app from a computer | `jogak phone` over USB, or `jogak files` after pairing | Closing the viewer leaves the phone services running. |

## Try Redis over USB

Use macOS or Linux with Python 3.10+ and [ADB](https://developer.android.com/tools/releases/platform-tools) on PATH. No APK required. If you extracted the [source ZIP](https://github.com/junegun/JogakCloud/releases/tag/v2.0.0-alpha.4), start on line three in the folder containing `setup.sh`.

```sh
git clone --depth 1 https://github.com/junegun/JogakCloud.git
cd JogakCloud
sh setup.sh
```

Connect one ARM64 phone and authorize USB debugging on your trusted computer. Run the second command after the check succeeds.

```sh
.venv/bin/jogak doctor --device
.venv/bin/jogak run redis
```

**Look for `redis ready` and `PONG`.** The first run downloads pinned layers from Docker Hub. Keep USB connected. **Ctrl+C stops Redis and deletes its temporary data.** [Troubleshooting](docs/Quickstart.md#english) · [More services](docs/USB.md#english)

## Get help from an AI assistant

Give a repository-aware assistant the following request. [AGENTS.md](AGENTS.md) and [llms.txt](llms.txt) point to the relevant commands and guides.

> Read JogakCloud's AGENTS.md and check whether my computer is ready. Explain how a temporary USB Redis test differs from keeping data on the phone. Leave my phone settings and data unchanged.

For MCP support, run `sh setup.sh --mcp` and follow the [client instructions](docs/AI.md#english). The default mode only offers host diagnostics and setup guidance.

## Keep data on the phone

[Build the APK from source](docs/Phone-Setup.md#english), install your signed build and open it once. The phone can run all four services on its own. The app offers encrypted service backups, optional startup after the first unlock, a web terminal, a workspace and Ubuntu, Debian and Alpine shells. Select **EN** or **한국어** in the dashboard.

For owner access on a trusted private Wi-Fi network, install OpenSSH on the computer. Run the first command once over authorized USB. The other commands use the saved Ed25519 key.

```sh
. .venv/bin/activate
jogak key pair
jogak ssh --key
jogak files
jogak sftp
```

Exit the shell before running the next command. Ctrl+C closes the file viewer tunnel. The key grants full app access. Disable it with `jogak key off` over USB. [Key management, Linux setup and Compose examples](android/STUDIO.md#english).

## How it works

The four service profiles use selected Linux ARM64 executables and libraries from pinned images. They run as processes on the Android kernel. This avoids a guest kernel and Docker daemon for these services. Optional Linux shells use PRoot. The experimental VM lab is separate.

**Use trusted code and test data.** The app shares one Android UID. Disposable processes use the ADB shell identity. Neither provides container isolation. The Compose launcher accepts a small subset for the four profiles. Arbitrary Docker stacks, multi-tenant hosting and guaranteed uptime are outside this alpha. Android may stop background processes.

## What has been measured?

Both Redis and its load generator ran on the Galaxy Z Flip5. USB carried setup commands and results. Requests stayed on the phone. We measured battery operation separately with persistence enabled.

The temporary CLI delivered **29,830 Redis GET/s** in the main set and **18,657 GET/s** in a later direct control. With the same Redis 8.0.4 build and the load generator running alongside the server, Termux PRoot delivered 2,754 GET/s and Docker inside a software-emulated ARM64 guest delivered 577 GET/s. These short loopback tests include client execution costs. They do not establish native Docker overhead or persistent app performance.

**USB disconnect test.** A separate instance of the app’s packaged Redis with persistence enabled measured 23,426 GET/s while plugged in and **24,755 GET/s on battery**. Wi-Fi SSH and the app’s nginx health endpoint remained accessible. [Test conditions and limits](benchmarks/RESULTS.md#battery-test-with-usb-disconnected)

For context, a separate **AWS EC2 t4g.medium** test measured **41,842 GET/s** with Redis 6.0.16 on one of two vCPUs. Redis versions and background loads differed.

[Full results, Compose timings, EC2 and Mac comparisons](benchmarks/RESULTS.md#english) · [Compare tools](COMPARISON.md#english) · [Device test history](android/README.md#device-checks) · [Earlier Redis results](benchmarks/README.md#english)

## Contribute

See the [contribution guide](CONTRIBUTING.md) for local tests, source checks and current priorities. Please read the [security guide](SECURITY.md) before posting logs.

JogakCloud's own code uses the [MIT License](LICENSE). External components have [separate terms](THIRD_PARTY_NOTICES.md). Review those terms before redistributing a built APK.
