# Third-party notices and build inputs

## 한국어 요약

**공개 파일은 소스와 [설치 도우미 APK](docs/Phone-Setup.md#한국어)입니다.** 도우미에는 JogakCloud 코드, SSH 구성요소, [XZ for Java 고지](android/setup/LICENSE.xz), 설치에 필요한 파일 목록과 서명 정보가 들어 있습니다. 설치 동의 후 폰에서 Docker Hub, Alpine, Termux의 원본을 내려받습니다. 서비스 실행 파일과 배포판, 펌웨어가 포함된 최종 앱은 폰에서 완성됩니다. [JogakCloud 코드의 라이선스](LICENSE)와 각 외부 구성요소의 조건은 별도로 적용됩니다.

APK를 직접 빌드하면 사용자가 선택 기능을 켜기 전부터 여러 외부 프로그램이 파일 안에 포함됩니다. 확인한 시험 APK에서는 SSH 관련 고지 6개가 원본과 일치했습니다. 반면 네 서버의 파일 목록에는 별도 라이선스 고지가 없었습니다. **APK를 공개하기 전에는** 정확한 구성요소별 라이선스, 고지문, 필요한 소스와 빌드 자료, 수정한 배포판의 상표 조건을 확인해야 합니다. 특히 Redis 8의 라이선스 선택, MySQL과 QEMU의 배포 조건, 재구성한 Ubuntu 이미지가 검토 대상입니다.

[비교 문서](COMPARISON.md)에서 다루는 Homedroid는 빌드 의존성에 들어 있지 않습니다. 소스나 디자인을 가져온 경우 해당 자료의 출처와 조건을 공개 전에 별도로 확인하세요.

## Setup APK and source archive

The [phone installer](android/setup/) includes JogakCloud's own UI, code and packaging metadata, the SSH endpoint and notices listed below, and the Java 8 classes of [XZ for Java 1.13](https://tukaani.org/xz/java.html) under [0BSD](android/setup/LICENSE.xz). See its [source](https://github.com/tukaani-project/xz-java/tree/v1.13). The installer carries the texts in `assets/licenses`. It uses the decoder to read data from verified Termux archives.

The full APK is assembled on the user's device at their request. The installer fetches pinned archives from Docker Hub, Alpine and Termux, including Termux's official CDN. It uses the [byte map](android/phone_inputs.py) to populate the full package. The release omits the upstream payloads listed below, build caches, full APK and signing keys. If republishing a full build, review the terms and source obligations for each component first.

The source tree includes build recipes, package identifiers, checksums, tests and notices. The [project license](LICENSE) covers JogakCloud's own work. Third-party components retain their respective terms. Keep generated binaries, OCI layers, distribution archives, package caches, local signing material and APKs outside the source release.

- **CLI.** The base CLI has no required third-party Python runtime packages. The optional `mcp` extra in [pyproject.toml](pyproject.toml) installs the [MCP Python SDK](https://pypi.org/project/mcp/2.3.0/) and its dependencies into the local environment. These packages are outside the source ZIP. The [zipapp builder](tools/build_zipapp.py) packages the Python CLI and dashboard. The host supplies Python and external commands such as ADB and OpenSSH. The [registry client](jogak/registry.py) retrieves image layers separately for commands that use them.
- **Android.** A full [APK build](android/build.py) embeds selected server files, Linux userlands, development tools, firmware and an SSH endpoint. The APK contains these payloads even when the user has never selected them in the app. This inventory identifies review work for binary redistribution. It does not grant permission to redistribute a particular build.
- **Project references.** [Homedroid](https://github.com/xmas-fernandes/homedroid) is a comparison project. Its [GPLv3 license](https://github.com/xmas-fernandes/homedroid/blob/main/LICENSE) applies to its covered work. No build step here fetches Homedroid. Check the origin and terms of any imported code, artwork or text separately before publication. A dependency list cannot establish independent authorship.

## Notices included in the source tree

The Go SSH and SFTP endpoint uses [go.mod](android/ssh/go.mod) and [go.sum](android/ssh/go.sum). The [packager](android/ssh_runtime.py) copies the license files below into `assets/ssh/`. The module versions in this table match the Android endpoint inspected for 2.0.0-alpha.2. The inspected executable used Go 1.27.5. Other toolchains may differ.

| Component | Version | License and copyright text |
| --- | --- | --- |
| Go runtime and standard library | Build toolchain | [BSD 3-Clause](android/ssh/LICENSE.golang) |
| golang.org/x/crypto | v0.62.0 | [BSD 3-Clause](android/ssh/LICENSE.crypto) |
| golang.org/x/sys | v0.51.0 | [BSD 3-Clause](android/ssh/LICENSE.sys) |
| github.com/creack/pty | v1.1.24 | [MIT](android/ssh/LICENSE.pty) |
| github.com/pkg/sftp | v1.13.13 | [BSD 2-Clause](android/ssh/LICENSE.sftp) |
| github.com/kr/fs | v0.1.0 | [BSD 3-Clause](android/ssh/LICENSE.krfs) |

All six files matched the local upstream license texts and the copies in the inspected APK byte for byte. Recheck after changing the toolchain or module graph. Use `go version -m` on the extracted `lib/arm64-v8a/libjogakssh.so` to identify linked modules. The checksum file also records development and test dependencies.

## Payloads introduced by an APK build

The table identifies the main inputs for the private 2.0.0-alpha.2 build. Repeat the review for later builds. Follow the linked pins for exact archives and verify the license for each included file, library, patch and data set. A project's main license may cover only part of an upstream package.

| Payload | Where the build selects it | Licensing review |
| --- | --- | --- |
| nginx 1.28.3 | [nginx image](jogak/nginx.py) | Preserve the [nginx notice and BSD conditions](https://nginx.org/LICENSE). Check linked libraries separately. |
| Redis 8.0.4 | [Redis image](jogak/service.py) | [Redis 8 licensing](https://redis.io/legal/licenses/) offers AGPLv3, RSALv2 and SSPLv1. Record the chosen terms for redistribution. Only AGPLv3 among these options is OSI-approved. |
| PostgreSQL 16.16 | [PostgreSQL image and adapter](jogak/postgres.py) and [native wrappers](android/native/) | Preserve the [PostgreSQL license](https://www.postgresql.org/about/licence/) and track the libraries, tools and data files selected by the profile. |
| MySQL 8.4.13 | [MySQL image and layers](jogak/mysql.py) and [replacement loader and libraries](android/mysql_runtime.py) | Review the [MySQL 8.4 license](https://github.com/mysql/mysql-server/blob/8.4/LICENSE) and [Oracle's distribution guidance](https://www.mysql.com/about/legal/licensing/oem/). The bundle contains the server. Review the selected Termux [glibc 2.44 build](https://github.com/termux/glibc-packages/tree/main/gpkg/glibc) separately. |
| Ubuntu, Debian and Alpine ARM64 userlands | [Manifest and layer digests](android/distro_runtime.py) | Inventory the packages in each root filesystem. The build separates ELF objects and rewrites links. Check [Canonical's policy for modified images and trademarks](https://canonical.com/legal/intellectual-property-policy) alongside the rights in each package. |
| Android userland support | [Termux pins](android/distro_runtime.py) | Review [PRoot 5.1.107.105](https://github.com/termux/proot/blob/master/COPYING), its loader, [libtalloc 2.6.0](https://github.com/termux/termux-packages/tree/master/packages/libtalloc) and libandroid-shmem 0.7. The builder copies available package copyright files from these three archives. |
| Python 3.12.16, OpenJDK 17.0.19, AAVMF, CA certificates and shared libraries | [Alpine 3.22 package metadata](android/catalog.lock.json) and [file selection](android/catalog_runtime.py) | Review [CPython and included software](https://docs.python.org/3.12/license.html), [OpenJDK GPLv2 with the Classpath exception where designated](https://github.com/openjdk/jdk17u/blob/master/LICENSE), firmware and certificate data. |
| Node.js 24.24.0 | [Node.js package pins](android/node.lock.json) and [selected libraries](android/node_runtime.py) | Check the [Node.js license and embedded notices](https://github.com/nodejs/node/blob/v24.x/LICENSE) and each shared library. |
| QEMU 11.1.4, ARM64 and x86-64 targets | [ARM package pins](android/qemu.lock.json), [PC package pins](android/windows.lock.json) and [PC firmware selection](android/windows_runtime.py) | [QEMU](https://www.qemu.org/docs/master/about/license.html) uses GPLv2 with component-specific terms. Audit all firmware and dependencies, including [Termux Berkeley DB](https://github.com/termux/termux-packages/blob/master/packages/libdb/build.sh), whose recipe declares AGPL-3.0-only. The APK contains no Windows media or product keys. |

## Checks before redistributing a binary

1. Build from a clean source checkout with fresh inputs. Record exact digests, source revisions, build flags, patches and the mapping from each upstream file to its packaged path. Include transitive libraries, firmware, certificates and packages within all three userlands. Package version pins alone do not identify every license.
2. Collect full license texts and copyright notices with the distribution. Confirm how recipients can access them. For the inspected 2.0.0-alpha.2 APK, the four service maps listed 175 paths. None had a license, copyright, copying or notice filename. Python and OpenJDK did contain license files under their mapped paths. A filename search is a starting point for review.
3. For each component, verify the applicable conditions for aggregation, linking, modifications and source delivery. Prepare matching source, build scripts, patches and any required relinking or installation information. Consult [GPLv2 §3](https://spdx.org/licenses/GPL-2.0-only.html), [GPLv3 §6](https://spdx.org/licenses/GPL-3.0-only.html), [AGPLv3 §§6 and 13](https://spdx.org/licenses/AGPL-3.0-only.html) and [LGPLv2.1 §§4–6](https://spdx.org/licenses/LGPL-2.1-only.html) as applicable. Verify the actual version and exceptions for each file.
4. Resolve trademark questions and the license choice for multi-licensed components. Omit or replace payloads whose terms cannot be met. Review the exact signed output again before distributing it, including through CI artifacts or mirrors.

### Inspect a local APK

Run this read-only check from the repository root after a private build. It reports the paths with notice-like names in both maps and checks the six SSH license copies. The maps exclude the nested distribution filesystems and some other APK entries, which need separate inspection.

```sh
python3 - <<'PY'
import json
import re
from pathlib import Path
from zipfile import ZipFile

notice = re.compile(r"licen[cs]e|copyright|copying|notice|legal/", re.I)
with ZipFile("android/build/JogakCloud.apk") as apk:
    for index in ("assets/runtime.json", "assets/extras.json"):
        for group, files in json.loads(apk.read(index)).items():
            hits = sorted(key for key in files if notice.search(key))
            print(group, len(files), "paths,", len(hits), "notice candidates")
    for name in ("golang", "crypto", "sys", "pty", "sftp", "krfs"):
        source = Path("android/ssh") / ("LICENSE." + name)
        if apk.read("assets/ssh/" + source.name) != source.read_bytes():
            raise SystemExit("Mismatched notice " + source.name)
    print("SSH notice copies match")
PY
```
