#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
bash build.command
target="$HOME/Applications/MacLocal.app"
mkdir -p "$HOME/Applications"
if [[ -e "$target" || -L "$target" ]]; then
    echo "Existing app preserved. Move it aside before installing this build."
    exit 1
fi
ditto MacLocal.app "$target"
codesign --verify --deep "$target"
echo "Installed $target"
