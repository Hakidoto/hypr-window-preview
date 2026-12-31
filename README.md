# hypr-window-preview

A window switcher for Hyprland with thumbnail previews across monitors and workspaces.

Tap **Alt+Tab** to return to your previous window. Keep **Alt** held to browse previews on the monitor where you started. Focus stays on your current window until you choose another one.

## Controls

| While holding Alt | Action |
| --- | --- |
| Tab | Move forward |
| Shift+Tab | Move backward |
| Click a preview | Focus that window immediately |
| Escape | Cancel and keep the current window |

Release **Alt** to focus the highlighted window. Selecting a floating window brings it to the front.

The switcher includes windows behind fullscreen apps. It skips hidden windows, pinned windows and special workspaces.

## Installation

You'll need Hyprland with Lua configuration, a systemd user session, Python 3.10+ at `/usr/bin/python3` and a version of `grim` that supports `-T`. Tested with Hyprland 0.57.2 and grim 1.5.0.

### 1. Install dependencies

On Arch Linux or CachyOS, run

```sh
sudo pacman -S --needed gtk3 gtk-layer-shell python-gobject python-cairo grim
```

### 2. Install the switcher

Run these commands inside your Hyprland session. Choose a permanent location for the repository because the installer links directly to the checkout.

```sh
git clone https://github.com/Hakidoto/hypr-window-preview.git
cd hypr-window-preview
./install.sh
```

The installer links the [Lua module](config/switcher.lua), [preview overlay](window-preview.py) and [user service](systemd/hypr-window-preview.service). It stops if a destination already contains an unrelated file or link.

### 3. Enable the bindings

Remove conflicting Alt+Tab bindings. Add the following line once to `~/.config/hypr/hyprland.lua` or a bindings file it loads.

```lua
require("config.switcher")
```

Reload Hyprland and check for configuration errors.

```sh
hyprctl reload
hyprctl configerrors
```

The installer starts the preview service for the current session. The Lua module starts it on subsequent logins.

## Previews and appearance

A quick tap switches windows without capturing thumbnails. After 85 ms, the overlay opens and captures the visible page of previews. Thumbnails refresh every 1.5 seconds, stay in memory and are discarded when the overlay closes. If a window can't be captured, its title and icon still appear.

The switcher looks up icons using each window's application ID, desktop entry and the active GTK icon theme. Games can display their own artwork when a matching icon is available. Otherwise, the switcher falls back to a launcher or generic icon.

[Dux Shell integration](dux_theme.py) is optional. When available, the overlay follows your Dux colors, font family, weight and scale. Otherwise, it uses a built-in dark theme.

## Troubleshooting

**Alt+Tab changes focus but no previews appear.** Hold Alt long enough for the panel to open. If it stays hidden, check the service and its recent logs.

```sh
systemctl --user status hypr-window-preview.service
journalctl --user -u hypr-window-preview.service -b -n 30
```

If the service is missing the current session's display or Hyprland instance, run these commands from a terminal inside Hyprland.

```sh
systemctl --user import-environment WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE
systemctl --user restart hypr-window-preview.service
```

**The panel shows icons but no thumbnails.** Check that `grim -h` lists the `-T` option for capturing individual windows.

## Updating

After updating the checkout, restart the overlay and reload the bindings.

```sh
./install.sh
hyprctl reload
```

## Uninstalling

Remove `require("config.switcher")` from your Hyprland configuration and restore your previous bindings. From the original checkout, run

```sh
hyprctl reload
./install.sh uninstall
```

You can now move or delete the checkout.

## Running the tests

With the runtime dependencies and a Lua interpreter installed, run these commands from the repository root.

```sh
lua tests/switcher.lua
python -m unittest discover -s tests
bash tests/install.sh
```
