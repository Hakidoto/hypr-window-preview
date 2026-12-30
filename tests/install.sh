#!/usr/bin/env bash
# Test installation in a temporary home without contacting the user service manager.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp" PATH="$tmp/bin:$PATH" HYPRLAND_INSTANCE_SIGNATURE=test
mkdir -p "$tmp/bin" "$tmp/.config/systemd/user"
cat > "$tmp/bin/systemctl" <<'MOCK'
#!/bin/sh
echo "$*" >> "$HOME/services.log"
MOCK
chmod +x "$tmp/bin/systemctl"

lua="$HOME/.config/hypr/config/switcher.lua"
overlay="$HOME/.config/hypr/window-preview.py"
service="$HOME/.config/systemd/user/hypr-window-preview.service"
echo original > "$service"
if ./install.sh 2>/dev/null; then exit 1; fi
[[ $(cat "$service") == original && ! -L $lua && ! -L $overlay ]]
rm "$service"

./install.sh
./install.sh
[[ $lua -ef config/switcher.lua && $overlay -ef window-preview.py ]]
[[ $service -ef systemd/hypr-window-preview.service ]]
grep -qx -- '--user restart hypr-window-preview.service' "$HOME/services.log"

ln -sfn "$HOME/unrelated" "$overlay"
if ./install.sh uninstall 2>/dev/null; then exit 1; fi
[[ -L $lua && $(readlink "$overlay") == "$HOME/unrelated" && -L $service ]]
rm "$overlay"
./install.sh uninstall
./install.sh uninstall
[[ ! -L $lua && ! -L $overlay && ! -L $service ]]
grep -qx -- '--user stop hypr-window-preview.service' "$HOME/services.log"
echo 'Installer tests passed'
