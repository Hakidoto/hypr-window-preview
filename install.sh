#!/usr/bin/env bash
# Link to this checkout so local edits take effect on reload.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")" && pwd -P)"
files=(config/switcher.lua window-preview.py systemd/hypr-window-preview.service)
paths=("$HOME/.config/hypr/config/switcher.lua"
       "$HOME/.config/hypr/window-preview.py"
       "$HOME/.config/systemd/user/hypr-window-preview.service")

action=${1:-install}
case "$action" in
    install|uninstall) ;;
    *) echo "Usage: ./install.sh [install|uninstall]" >&2; exit 2 ;;
esac

for i in "${!files[@]}"; do
    source="$root/${files[i]}"
    path=${paths[i]}
    if [[ -L $path && $(readlink "$path") == "$source" ]]; then continue; fi
    if [[ -e $path || -L $path ]]; then
        echo "Refusing to replace an unrelated file at $path" >&2
        exit 1
    fi
done

if [[ $action == uninstall ]]; then
    if [[ -L ${paths[2]} ]]; then
        systemctl --user stop hypr-window-preview.service
    fi
    for path in "${paths[@]}"; do
        if [[ -L $path ]]; then rm -- "$path"; fi
    done
    systemctl --user daemon-reload
    exit 0
fi

for i in "${!files[@]}"; do
    path=${paths[i]}
    mkdir -p -- "$(dirname -- "$path")"
    if [[ ! -L $path ]]; then ln -s -- "$root/${files[i]}" "$path"; fi
done
systemctl --user daemon-reload
if [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
    systemctl --user restart hypr-window-preview.service
fi
echo 'Load require("config.switcher") once in Hyprland and run hyprctl reload.'
