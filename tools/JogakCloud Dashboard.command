#!/bin/zsh
# Work both in a source checkout and next to a standalone CLI.
set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
here="${0:A:h}"
for app in "$here/jogak" "$here/../.venv/bin/jogak" "${commands[jogak]:-}"; do
    if [[ -f "$app" && -x "$app" ]]; then
        cd "$HOME"
        exec "$app" dashboard
    fi
done
echo 'Install the CLI in the repository .venv first. See README.md.' >&2
exit 1
