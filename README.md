# hypr-window-preview

An Alt+Tab switcher for Hyprland. Hold Alt to preview windows from all monitors and regular workspaces. Release Alt to focus the selection. A quick tap switches immediately without taking any screenshots.

| Input | Action |
| --- | --- |
| Alt+Tab | Select the previous window, then cycle forward |
| Alt+Shift+Tab | Cycle backward |
| Release Alt | Focus the selected window |
| Alt+Escape | Cancel without changing focus |
| Click a preview | Focus that window |

The panel opens on the monitor where you started switching. It skips hidden, pinned and special-workspace windows. Windows covered by a fullscreen app remain selectable. Switching to a floating window also raises it.

## Install

Tested on Hyprland 0.57.2 with its Lua configuration, a systemd user session, Python 3 and grim 1.5.0 with `-T` support. The GTK overlay runs independently of Dux Shell.

On Arch Linux or CachyOS, install the runtime dependencies with

```sh
sudo pacman -S --needed gtk3 gtk-layer-shell python-gobject python-cairo grim
```

From a terminal in your Hyprland session, clone this repository to a permanent location and run `./install.sh` inside it. The installer links the three files below to the checkout. It stops if any destination already belongs to something else.

| Source | Installed path |
| --- | --- |
| [Bindings and focus](config/switcher.lua) | `~/.config/hypr/config/switcher.lua` |
| [GTK overlay](window-preview.py) | `~/.config/hypr/window-preview.py` |
| [User service](systemd/hypr-window-preview.service) | `~/.config/systemd/user/hypr-window-preview.service` |

Remove conflicting Alt+Tab bindings and load the module once in your Hyprland Lua configuration, usually `~/.config/hypr/hyprland.lua` or an included bindings file.

```lua
require("config.switcher")
```

Run `hyprctl reload` and check `hyprctl configerrors`. The installer starts the overlay in the current session. The Lua module starts it on subsequent Hyprland logins.

## Appearance

The **Appearance** section near the top of [window-preview.py](window-preview.py) controls the colors and title font. Edit the hex values or the Pango font description and run `systemctl --user restart hypr-window-preview.service`. The default is a dark purple palette with Noto Sans Medium. Icons come from the active GTK icon theme. The palette and font are independent of Dux theme changes.

## Maintenance

Edit the checkout directly. Run `hyprctl reload` for Lua changes. After updating the whole checkout, run

```sh
./install.sh
hyprctl reload
```

Hyprland handles selection and focus. It sends a list of stable window IDs and a selection index to the overlay on the Hyprland event socket. The overlay waits 85 ms before opening, then uses `grim -T` to capture the visible page of previews. Images stay in memory, refresh every 1.5 seconds and are discarded when the overlay closes. A window that cannot be captured still has a title and icon.

If switching works without a panel, check the service and its session environment.

```sh
systemctl --user status hypr-window-preview.service
journalctl --user -u hypr-window-preview.service -b -n 30
```

The systemd user manager needs the current `WAYLAND_DISPLAY` and `HYPRLAND_INSTANCE_SIGNATURE`. If your session does not export them to the manager, run these commands inside Hyprland.

```sh
systemctl --user import-environment WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE
systemctl --user restart hypr-window-preview.service
```

## Tests

Run these from the checkout with the runtime dependencies and a Lua interpreter installed. The tests use fake windows and a temporary home directory.

```sh
lua tests/switcher.lua
python -m unittest discover -s tests
bash tests/install.sh
```

## Uninstall

Remove the `require("config.switcher")` line, restore your preferred bindings and run `hyprctl reload`. Then run `./install.sh uninstall` from the same checkout to stop the service and remove its links.
