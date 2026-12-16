#!/bin/sh
# Installer for this checkout only. Never contacts a phone or edits a shell profile.
set -eu
usage() {
    printf '%s\n' 'Usage: sh setup.sh [--lang en|ko] [--mcp]' \
        'Install the CLI in .venv. Add --mcp for the optional local MCP server.' \
        '이 폴더의 .venv에 CLI를 설치합니다. MCP 서버가 필요하면 --mcp를 추가하세요.'
}
lang=en
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in ko*) lang=ko ;; esac
project=.
while [ "$#" -gt 0 ]; do
    case "$1" in
        --lang) shift; case "${1:-}" in ko|en) lang="$1" ;; *) usage >&2; exit 2 ;; esac ;;
        --mcp) project='.[mcp]' ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done
say() {
    if [ "$lang" = ko ]; then printf '%s\n' "$2"; else printf '%s\n' "$1"; fi
}
CDPATH='' cd -- "$(dirname -- "$0")"
case "$(uname -s)" in Darwin|Linux) ;; *)
    say "Use macOS or Linux." "macOS 또는 Linux에서 실행하세요." >&2
    exit 1 ;;
esac
if [ -L .venv ]; then
    say "Choose a checkout without a symlink at .venv." ".venv가 심볼릭 링크입니다. 별도 소스 폴더에서 실행하세요." >&2
    exit 1
fi
if [ ! -e .venv ]; then
    found=''
    for candidate in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
        if "$candidate" -I -c 'import sys, venv; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
            found="$candidate"
            break
        fi
    done
    if [ -z "$found" ]; then
        say "Install Python 3.10+ with venv. See docs/Quickstart.md." "venv가 포함된 Python 3.10 이상이 필요합니다. docs/Quickstart.md를 확인하세요." >&2
        exit 1
    fi
    say "Creating .venv…" "프로젝트 가상 환경을 준비합니다…"
    if ! "$found" -I -m venv .venv; then
        say "Check your Python venv package. See docs/Quickstart.md." "Python의 venv 설치를 확인하세요. docs/Quickstart.md를 참고하세요." >&2
        exit 1
    fi
fi
py=.venv/bin/python
if [ ! -f .venv/pyvenv.cfg ] || ! "$py" -I -c 'import sys, pathlib, pip; sys.exit(sys.version_info < (3, 10) or sys.prefix == sys.base_prefix or not pathlib.Path(sys.prefix).samefile(".venv"))' 2>/dev/null; then
    say "Existing .venv needs Python 3.10+ and pip. Use a fresh checkout or repair the environment." \
        "기존 .venv에 Python 3.10 이상과 pip가 필요합니다. 새 폴더에서 설치하거나 가상 환경을 확인하세요." >&2
    exit 1
fi
say "Installing JogakCloud in .venv…" ".venv에 JogakCloud를 설치합니다…"
"$py" -I -m pip --disable-pip-version-check --require-virtualenv install --quiet "$project"
.venv/bin/jogak --version
if .venv/bin/jogak doctor --lang "$lang"; then
    printf '  .venv/bin/jogak doctor --device --lang %s\n' "$lang"
else
    say "CLI installed. Resolve the items above before trying USB." "CLI 설치를 마쳤습니다. USB를 사용하기 전에 위 항목을 확인하세요."
fi
if [ "$project" = '.[mcp]' ]; then
    "$py" -I -c 'from mcp.server import MCPServer'
    say "To see the MCP client configuration, run" "다음 명령으로 MCP 설정을 확인하세요."
    printf '  .venv/bin/jogak mcp --print-config\n'
fi
