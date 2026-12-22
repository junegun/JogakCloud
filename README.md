# JogakCloud ☁️

[한국어](README.ko.md) · [Phone setup](docs/Phone-Setup.md#english) · [USB quickstart](docs/Quickstart.md#english) · [AI and MCP](docs/AI.md#english) · [EC2 and Mac comparison](#what-has-been-measured)

**Run nginx, Redis, PostgreSQL and MySQL on an unrooted ARM64 Android phone.**

**[Download JogakCloud Setup APK](https://github.com/junegun/JogakCloud/releases/download/v2.0.0-alpha.8/JogakCloud-Setup-2.0.0-alpha.8-arm64.apk)** · Android 10+ · ARM64 · About 473 MB more at first install

Install **JogakCloud Setup**, tap **Start download**, then confirm the **JogakCloud** installation. No computer, USB or build tools needed.

**New in alpha.8** · Turn on [24-hour server mode](android/README.md#24-hour-server-mode) to pause services at 10% battery or less while unplugged. Connect power to resume them. Use the [screen-off battery test](android/README.md#24-hour-battery-test) to measure uptime on your phone. A full day on battery is not guaranteed.

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-phone-get-en-small.svg">
  <img width="100%" src="docs/redis-phone-get-en.svg" alt="Redis GET on Galaxy Z Flip5 · Requests/sec  ·  Median of 6 runs. Runtime comparison, Persistence off. JogakCloud USB 29,830, Termux PRoot 2,754, QEMU + Compose 585, QEMU + Docker 577. Same Android client, Persistence off. JogakCloud · Repeat 18,657, PRoot · Server only 4,129. App · Power source, Persistence on. USB connected 23,426, On battery 24,755">
</picture>

**24,755 reads per second on battery.** The same Redis process with persistence enabled handled 23,426 reads per second with USB connected. The ranges overlapped in this single sequence, so the difference cannot be attributed to power alone.

[Method and samples](benchmarks/RESULTS.md#english) · [USB disconnect test](benchmarks/RESULTS.md#battery-test-with-usb-disconnected) · [Compare tools](COMPARISON.md#english)

<details>
<summary><strong>Compare SET and PING on the phone</strong></summary>

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-phone-set-en-small.svg">
  <img width="100%" src="docs/redis-phone-set-en.svg" alt="Redis SET on Galaxy Z Flip5 · Requests/sec  ·  Median of 6 runs. Runtime comparison, Persistence off. JogakCloud USB 29,448, Termux PRoot 2,802, QEMU + Compose 588, QEMU + Docker 567. Same Android client, Persistence off. JogakCloud · Repeat 18,383, PRoot · Server only 4,102. App · Power source, Persistence on. USB connected 18,706, On battery 19,771">
</picture>

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-phone-ping-en-small.svg">
  <img width="100%" src="docs/redis-phone-ping-en.svg" alt="Redis PING on Galaxy Z Flip5 · Requests/sec  ·  Median of 6 runs. Runtime comparison, Persistence off. JogakCloud USB 31,177, Termux PRoot 2,800, QEMU + Compose 603, QEMU + Docker 588. Same Android client, Persistence off. JogakCloud · Repeat 19,013, PRoot · Server only 4,134. App · Power source, Persistence on. USB connected 24,097, On battery 26,111">
</picture>

</details>

**v2.0.0-alpha.8** · For development and test data. [Build from source](android/README.md#build) · [Changes](CHANGELOG.md) · [Security](SECURITY.md)

## Pick a workflow

| You want to… | Start here | What happens when you stop |
|---|---|---|
| Test a service without installing an app | `jogak run redis` or `jogak dashboard` | Stopping the temporary service **deletes its data**. Keep USB connected. |
| Keep a small development database | [Install on your phone](docs/Phone-Setup.md#english), then press **Start** | Data stays in the app across normal stops. Uninstalling or clearing storage deletes it. |
| Manage the running app from a computer | `jogak phone` over USB, or `jogak files` after pairing | Closing the viewer leaves the phone services running. |

## Try Redis over USB

Use macOS or Linux with Python 3.10+ and [ADB](https://developer.android.com/tools/releases/platform-tools) on PATH. No APK required. If you extracted the [source ZIP](https://github.com/junegun/JogakCloud/releases/tag/v2.0.0-alpha.8), start on line three in the folder containing `setup.sh`.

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

![JogakCloud web dashboard with four running services and local addresses, using demo data](docs/dashboard-en.png)

*The phone-hosted dashboard, shown through the USB viewer with sample data.*

[Follow the phone setup guide](docs/Phone-Setup.md#english), then open **JogakCloud** and tap **Start** next to a service. The app offers encrypted service backups, [automatic recovery after a reboot or app update](android/README.md#restart-after-reboot), a web terminal, a workspace and Ubuntu, Debian and Alpine shells. Select **EN** or **한국어** in the dashboard.

**Open the dashboard from another device.** Choose **Share dashboard** on the phone or in `jogak phone`. On trusted Wi-Fi, open the displayed address (default `https://PHONE_IP:18443/`), verify the certificate fingerprint and enter a one-time view or control code. On a personal device, you can [stay signed in for up to 30 days on trusted Wi-Fi](android/README.md#restore-the-dashboard-on-trusted-wi-fi). [Allow a routed network or revoke access](android/README.md#connecting-over-wi-fi).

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

Each device ran both Redis and its load generator. **Mac and EC2 provide context.** The Mac used one Docker Desktop CPU. The EC2 test shared one of two vCPUs with other work. Redis versions and load differed, so these measurements cannot rank the devices' overall performance.

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-hosts-get-en-small.svg">
  <img width="100%" src="docs/redis-hosts-get-en.svg" alt="Redis GET across devices · Requests/sec  ·  Median of 6 runs. Reference measurements, Persistence off. Mac M4 · Docker Compose 113,695, Mac M4 · Docker Desktop 113,636, AWS EC2 · t4g.medium 41,842, Z Flip5 · First set 29,830, Z Flip5 · Repeat 18,657">
</picture>

<details>
<summary><strong>Compare SET and PING across devices</strong></summary>

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-hosts-set-en-small.svg">
  <img width="100%" src="docs/redis-hosts-set-en.svg" alt="Redis SET across devices · Requests/sec  ·  Median of 6 runs. Reference measurements, Persistence off. Mac M4 · Docker Compose 113,636, Mac M4 · Docker Desktop 113,636, AWS EC2 · t4g.medium 41,842, Z Flip5 · First set 29,448, Z Flip5 · Repeat 18,383">
</picture>

<picture>
  <source media="(max-width: 600px)" srcset="docs/redis-hosts-ping-en-small.svg">
  <img width="100%" src="docs/redis-hosts-ping-en.svg" alt="Redis PING across devices · Requests/sec  ·  Median of 6 runs. Reference measurements, Persistence off. Mac M4 · Docker Compose 120,499, Mac M4 · Docker Desktop 113,695, AWS EC2 · t4g.medium 42,735, Z Flip5 · First set 31,177, Z Flip5 · Repeat 19,013">
</picture>

</details>

- **Runtimes.** JogakCloud USB measured 29,830 GET/s in the first set and 18,657 GET/s after the VM tests. Both the client and server ran inside PRoot in the first comparison and inside QEMU for Docker and Compose. The QEMU results include software emulation and cannot estimate native Docker overhead.
- **Same Android client.** Keeping the load generator on Android gave 18,657 GET/s for direct execution and 4,129 GET/s when only the server used PRoot.
- **Power test.** The alpha.2 app's packaged Redis ran separately with AOF synced every second. Wi-Fi SSH and the app's nginx health endpoint remained accessible while unplugged. The chart measures phone-local TCP throughput.

[Throughput, latency and method](benchmarks/RESULTS.md#english) · [Power test CSV](benchmarks/usb-power.csv) · [Device checks](android/README.md#device-checks) · [Earlier measurements](benchmarks/README.md#english)

## Contribute

See the [contribution guide](CONTRIBUTING.md) for local tests, source checks and current priorities. Please read the [security guide](SECURITY.md) before posting logs.

JogakCloud's own code uses the [MIT License](LICENSE). External components have [separate terms](THIRD_PARTY_NOTICES.md). Review those terms before redistributing a built APK.
