"""Exercise overlay state without connecting to a compositor or taking screenshots."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

source = Path(__file__).resolve().parents[1] / "window-preview.py"
spec = importlib.util.spec_from_file_location("preview", source)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


class IconTests(unittest.TestCase):
    def setUp(self):
        desktop = patch.object(preview.GioUnix, "DesktopAppInfo")
        icons = patch.object(preview.Gtk, "IconTheme")
        self.desktop = desktop.start().new
        self.theme = icons.start().get_default.return_value
        self.addCleanup(desktop.stop)
        self.addCleanup(icons.stop)

    def test_named_proton_game_uses_its_desktop_icon(self):
        result = preview.icon_for("steam_app_ExampleGame")
        self.desktop.assert_called_once_with("steam_app_ExampleGame.desktop")
        self.assertIs(result, self.theme.lookup_by_gicon.return_value.load_icon.return_value)
        self.theme.lookup_icon.assert_not_called()

    def test_fallbacks_keep_game_icons_distinct(self):
        self.desktop.side_effect = TypeError("no desktop file")
        for app, expected in [("steam_app_OtherGame", "steam_app_OtherGame"),
                              ("steam_app_1091500", "steam_icon_1091500"),
                              ("steam_app_default", "steam"),
                              ("steam_proton", "steam"),
                              ("zen", "zen-browser")]:
            with self.subTest(app=app):
                item = Mock()
                self.theme.lookup_icon.side_effect = lambda name, *_: item if name == expected else None
                self.assertIs(preview.icon_for(app), item.load_icon.return_value)


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.overlay = preview.Switcher.__new__(preview.Switcher)
        self.overlay.win = Mock()
        self.overlay.win.get_visible.return_value = False
        self.overlay.generation = 0
        self.overlay.frames, self.overlay.items, self.overlay.icons = {}, {}, {}
        self.overlay.boxes, self.overlay.jobs = {}, {}
        self.overlay.ids = []
        self.overlay.pending = self.overlay.refresh = 0
        self.overlay.buf = b""
        self.overlay.sock = Mock()

    def test_quick_tap_cancels_delayed_open(self):
        overlay = self.overlay
        overlay.sock.recv.side_effect = [
            b"unrelated>>event\ncustom>>window-pre",
            b"view:show:2:2:a,b\n",
            b"custom>>window-preview:hide\n",
        ]
        with patch.object(preview.GLib, "timeout_add", return_value=42) as schedule, \
             patch.object(preview.GLib, "source_remove") as cancel:
            overlay.receive(None, None)
            schedule.assert_not_called()
            overlay.receive(None, None)
            self.assertEqual((overlay.screen, overlay.index, overlay.ids), (2, 1, ["a", "b"]))
            schedule.assert_called_once_with(85, overlay.open)
            overlay.receive(None, None)
            cancel.assert_called_once_with(42)
            self.assertFalse(overlay.ids)

    def test_last_page_centers_remaining_card(self):
        overlay = self.overlay
        overlay.ids = list("abcde")
        overlay.width, overlay.height = 300, 200
        overlay.cols, overlay.capacity, overlay.index = 2, 4, 4
        overlay.layout()
        self.assertEqual(overlay.boxes, {4: (preview.PAD + (300 + preview.GAP) / 2, preview.PAD)})

    def test_visible_refresh_updates_font_and_colors(self):
        overlay = self.overlay
        overlay.ids = ["a"]
        overlay.index = 0
        overlay.theme = preview.Theme()
        changed = preview.Theme(family="Inter", size=18, weight=600, accent=(0.1, 0.2, 0.3))
        with patch.object(preview, "load_theme", return_value=changed):
            self.assertTrue(overlay.update(refresh=True))
            self.assertEqual(overlay.theme, changed)
            self.assertEqual(overlay.font.get_family(), "Inter")
            self.assertEqual(overlay.font.get_size(), 18 * preview.Pango.SCALE)
            self.assertEqual(overlay.font.get_weight(), 600)
            overlay.update(refresh=True)
            overlay.win.queue_draw.assert_called_once()

    def test_title_spacing_follows_font_changes(self):
        overlay = self.overlay
        overlay.theme = None
        with patch.object(preview, "load_theme", side_effect=[
            preview.Theme(family="Google Sans Flex"), preview.Theme(family="Inter")
        ]):
            overlay.apply_theme()
            overlay.win.get_pango_context().set_round_glyph_positions.assert_called_with(False)
            self.assertEqual(overlay.font.get_variations(), "opsz=18")
            overlay.apply_theme()
            self.assertFalse(overlay.font.get_variations())

    def test_late_thumbnail_does_not_survive_hide(self):
        overlay = self.overlay
        old = overlay.generation
        job = Mock()
        overlay.jobs["a"] = job
        overlay.frames["b"] = object()
        overlay.hide()
        overlay.ready(old, "a", job)
        job.cancel.assert_called_once()
        job.result.assert_not_called()
        self.assertEqual(overlay.frames, {})
