"""Read Dux Shell's local theme data without starting the shell or running its JS."""
import json
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path


def rgb(value):
    return tuple(channel / 255 for channel in bytes.fromhex(value.removeprefix("#")))


@dataclass(frozen=True)
class Theme:
    # Standalone appearance when Dux is absent.
    panel: tuple = rgb("#181520")
    outline: tuple = rgb("#ffffff")
    card: tuple = rgb("#25222e")
    selected: tuple = rgb("#3c3055")
    accent: tuple = rgb("#c4b0ff")
    title: tuple = rgb("#faf6ff")
    preview: tuple = rgb("#110f16")
    family: str = "Noto Sans"
    weight: int = 500
    size: int = 14
    font_file: Path | None = None


BUNDLED_FONTS = {
    "Google Sans Flex": "google-sans-flex/GoogleSansFlex.ttf",
    "DM Serif Display": "dm-serif-display/DMSerifDisplay-Regular.ttf",
    "Notable": "notable/Notable-Regular.ttf",
    "Gochi Hand": "gochi-hand/GochiHand-Regular.ttf",
    "FiraCode Nerd Font": "nerd-fonts/FiraCodeNerdFont-Regular.ttf",
}


def _object(value):
    return value if isinstance(value, dict) else {}


def _json(path):
    if not path.is_file():
        return {}
    return _object(json.loads(path.read_text(encoding="utf-8")))


def _shell_dir():
    root = os.environ.get("DMS_SHELL_DIR")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not root and runtime:
        pointer = Path(runtime) / "dms.path"
        if pointer.is_file():
            root = pointer.read_text(encoding="utf-8").strip()
    if root and Path(root).is_absolute() and Path(root).is_dir():
        return Path(root)


def _stock(root, name, mode):
    # Dux 2.2 publishes stock presets as literal color fields, not in the
    # dynamic wallpaper cache. Read just the chosen block as data.
    if not root or not (path := root / "Common/StockThemes.js").is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    dark, _, light = text.partition("LIGHT:")
    section = light if mode == "light" else dark
    match = re.search(r"\b" + re.escape(name) + r":\s*\{([^{}]*)\}", section)
    if not match:
        return {}
    return dict(re.findall(r'(\w+):\s*"(#[\da-fA-F]{6})"', match[1]))


def _variant(options, key):
    if not key or not isinstance(options, list):
        return {}
    choices = [_object(item) for item in options]
    return next((it for it in choices if it.get("id") == key), next(iter(choices), {}))


def _custom(settings, mode):
    path = settings.get("customThemeFile")
    if not isinstance(path, str) or not path:
        return {}
    theme = _json(Path(path).expanduser())

    def colors(data):
        return _object(data.get(mode) or data.get("dark") or data.get("light") or data)

    base = colors(theme)
    variants = _object(theme.get("variants"))
    saved = _object(settings.get("registryThemeVariants")).get(str(theme.get("id", "")))
    if variants.get("type") == "multi":
        defaults = _object(variants.get("defaults"))
        choice = _object(defaults.get(mode) or defaults.get("dark"))
        choice = choice | _object(_object(saved).get(mode, saved))
        flavor = _variant(variants.get("flavors"), choice.get("flavor"))
        accent = _variant(variants.get("accents"), choice.get("accent"))
        return base | colors(flavor) | _object(accent.get(str(flavor.get("id", ""))))
    variant = _variant(variants.get("options"), saved or variants.get("default"))
    return base | colors(variant)


def _number(value, default):
    if type(value) in (float, int) and 0 < value <= 1000 and math.isfinite(value):
        return value
    return default


def _read(previous):
    config = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "dms/settings.json"
    state = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "dms/session.json"
    cache = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "dms"
    root = _shell_dir()
    typography = _json(cache / "dms-typography.json")
    if not (root or config.is_file() or typography):
        return Theme()

    settings = _json(config)
    name = settings.get("currentThemeName", "purple")
    if not isinstance(name, str) or not name:
        name = "purple"
    mode = "light" if _json(state).get("isLightMode") is True else "dark"
    if name == "dynamic":
        data = _json(cache / "dms-colors.json")
        if not state.is_file() and data.get("mode") == "light":
            mode = "light"
        palette = _object(_object(data.get("colors")).get(mode))
    elif name == "custom":
        palette = _custom(settings, mode) or _stock(root, "purple", mode)
    else:
        palette = _stock(root, name, mode)

    def color(fallback, *keys):
        for key in keys:
            value = palette.get(key)
            if isinstance(value, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
                return rgb(value)
        return fallback

    fonts = settings | typography
    family = fonts.get("fontFamily", "Google Sans Flex")
    if not isinstance(family, str) or not family.strip() or "\x00" in family:
        family = "sans-serif"
    font_file = None
    if root and family in BUNDLED_FONTS:
        path = root / "DCommon/assets/fonts" / BUNDLED_FONTS[family]
        if path.is_file():
            font_file = path

    weight = _number(fonts.get("fontWeight"), 400)
    scale = _number(fonts.get("fontScale"), 1)
    return Theme(
        panel=color(previous.panel, "surface"),
        outline=color(previous.outline, "outline"),
        card=color(previous.card, "surfaceContainer", "surface_container", "surface"),
        selected=color(previous.selected, "surfaceContainerHigh", "surface_container_high", "surface"),
        accent=color(previous.accent, "primary"),
        title=color(previous.title, "surfaceText", "on_background", "on_surface"),
        preview=color(previous.preview, "surfaceContainerLowest", "surface_container_lowest", "surface"),
        family=family.strip(), weight=min(900, max(100, round(weight / 100) * 100)),
        size=min(28, max(8, math.floor(14 * scale + 0.5))), font_file=font_file,
    )


def load_theme(previous=Theme()):
    try:
        return _read(previous)
    except (OSError, ValueError, RuntimeError, RecursionError):
        # Files can disappear or be only partly written during theme changes.
        return previous
