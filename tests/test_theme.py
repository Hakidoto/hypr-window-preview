"""Switch Dux presets, fonts and modes in an isolated XDG environment."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dux_theme import Theme, load_theme, rgb


class ThemeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "shell"
        self.config = self.home / "config/dms/settings.json"
        self.session = self.home / "state/dms/session.json"
        self.colors = self.home / "cache/dms/dms-colors.json"
        self.fonts = self.colors.with_name("dms-typography.json")
        env = patch.dict(os.environ, {
            "XDG_CONFIG_HOME": str(self.home / "config"),
            "XDG_STATE_HOME": str(self.home / "state"),
            "XDG_CACHE_HOME": str(self.home / "cache"),
            "XDG_RUNTIME_DIR": str(self.home),
            "DMS_SHELL_DIR": "",
        })
        env.start()
        self.addCleanup(env.stop)

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    def test_standalone(self):
        self.assertEqual(load_theme(), Theme())

    def test_live_preset_and_font_change_ignores_stale_dynamic_cache(self):
        (self.root / "Common").mkdir(parents=True)
        (self.home / "dms.path").write_text(str(self.root))
        (self.root / "Common/StockThemes.js").write_text("""
            const StockThemes = {
              DARK: { purple: {primary: "#112233", surface: "#222222"} },
              LIGHT: { blue: {primary: "#0066ff", surfaceText: "#123456"} }
            };
        """)
        font = self.root / "DCommon/assets/fonts/google-sans-flex/GoogleSansFlex.ttf"
        font.parent.mkdir(parents=True)
        font.touch()
        self.write(self.colors, {"colors": {"dark": {"primary": "#abcdef"}}})
        self.write(self.config, {})
        dark = load_theme()
        self.assertEqual(dark.accent, rgb("#112233"))
        self.assertEqual(dark.font_file, font)
        self.write(self.config, {"currentThemeName": "blue"})
        self.write(self.session, {"isLightMode": True})
        self.write(self.fonts, {"fontFamily": "Inter", "fontWeight": 600, "fontScale": 1.25})
        light = load_theme(dark)
        self.assertEqual(light.accent, rgb("#0066ff"))
        self.assertEqual(light.title, rgb("#123456"))
        self.assertEqual((light.family, light.weight, light.size), ("Inter", 600, 18))
        self.assertIsNone(light.font_file)

    def test_dynamic_palette_uses_session_mode_and_recovers_after_partial_write(self):
        self.write(self.config, {"currentThemeName": "dynamic"})
        self.write(self.session, {"isLightMode": True})
        self.write(self.colors, {"mode": "dark", "colors": {
            "dark": {"primary": "#112233"},
            "light": {"primary": "#123456", "on_background": "#334455",
                      "surface_container_high": "#fedcba"},
        }})
        theme = load_theme()
        self.assertEqual(theme.accent, rgb("#123456"))
        self.assertEqual(theme.title, rgb("#334455"))
        self.assertEqual(theme.selected, rgb("#fedcba"))
        self.colors.write_text("{")
        self.assertEqual(load_theme(theme), theme)
        self.write(self.colors, {"colors": {"light": {"primary": "#987654"}}})
        self.assertEqual(load_theme(theme).accent, rgb("#987654"))

    def test_custom_theme_with_registry_variant(self):
        path = self.home / "custom.json"
        self.write(self.config, {"currentThemeName": "custom", "customThemeFile": str(path),
                                 "registryThemeVariants": {"test": "mint"}})
        self.write(path, {"id": "test", "dark": {"primary": "#110011", "surface": "#123123"},
                          "variants": {"options": [
                              {"id": "red", "dark": {"primary": "#ff0000"}},
                              {"id": "mint", "dark": {"primary": "#aaffbb"}},
                          ]}})
        theme = load_theme()
        self.assertEqual(theme.panel, rgb("#123123"))
        self.assertEqual(theme.accent, rgb("#aaffbb"))

    def test_registry_flavor_and_accent(self):
        path = self.home / "custom.json"
        self.write(self.config, {"currentThemeName": "custom", "customThemeFile": str(path)})
        self.write(path, {"variants": {
            "type": "multi",
            "defaults": {"dark": {"flavor": "night", "accent": "sea"}},
            "flavors": [{"id": "night", "dark": {"surface": "#121212"}}],
            "accents": [{"id": "sea", "night": {"primary": "#04cbd6"}}],
        }})
        theme = load_theme()
        self.assertEqual(theme.panel, rgb("#121212"))
        self.assertEqual(theme.accent, rgb("#04cbd6"))

    def test_invalid_colors_and_typography_keep_usable_defaults(self):
        self.write(self.config, {"currentThemeName": "dynamic"})
        self.write(self.colors, {"colors": {"dark": {"primary": "#00", "surface": []}}})
        self.write(self.fonts, {"fontFamily": [], "fontWeight": "bold", "fontScale": -10})
        theme = load_theme()
        self.assertEqual(theme.accent, Theme().accent)
        self.assertEqual((theme.family, theme.weight, theme.size), ("sans-serif", 400, 14))
