#!/usr/bin/python
"""A non-focusable Hyprland switcher. Only capture while the switcher is open."""
import json
import math
import os
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GioUnix, GLib, Gtk, GtkLayerShell as Layer, Pango, PangoCairo

from dux_theme import Theme, load_theme

PREFIX = b"custom>>window-preview:"
GAP, PAD, HEADER = 12, 18, 42
POOL = ThreadPoolExecutor(max_workers=3)


def query(name):
    return json.loads(subprocess.check_output(["hyprctl", "-j", name], timeout=1))


def capture(identifier, width, height):
    # Hyprland's stableId is also the Wayland foreign toplevel identifier.
    raw = subprocess.run(["grim", "-T", identifier, "-s", "1", "-t", "ppm", "-"],
                         capture_output=True, timeout=1.5, check=True).stdout
    stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(raw))
    return GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream, width, height, True, None)


def icon_for(app):
    name = "zen-browser" if app == "zen" else app
    theme = Gtk.IconTheme.get_default()
    flags = Gtk.IconLookupFlags.FORCE_SIZE
    # Named Proton windows can have their own desktop file and absolute icon.
    try:
        info = GioUnix.DesktopAppInfo.new(name + ".desktop") if "/" not in name else None
        if info and (icon := info.get_icon()):
            item = theme.lookup_by_gicon(icon, 40, flags)
            if item:
                return item.load_icon()
    except (TypeError, GLib.Error):
        pass

    names = [name]
    if name.startswith("steam_app_") or name == "steam_proton":
        game_id = name.removeprefix("steam_app_")
        if game_id.isdecimal():
            names.append("steam_icon_" + game_id)
        names.append("steam")
    for candidate in names:
        try:
            item = theme.lookup_icon(candidate, 40, flags)
            if item:
                return item.load_icon()
        except GLib.Error:
            continue
    return theme.load_icon("application-x-executable", 40, flags)


def rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    for i, (cx, cy) in enumerate(((x+w-r,y+r), (x+w-r,y+h-r), (x+r,y+h-r), (x+r,y+r))):
        cr.arc(cx, cy, r, (i-1)*math.pi/2, i*math.pi/2)
    cr.close_path()


def paint_image(cr, image, x, y, width, height):
    if not image:
        return
    iw, ih = image.get_width(), image.get_height()
    scale = min(width / iw, height / ih)
    cr.save()
    cr.translate(x + (width - iw * scale)/2, y + (height - ih * scale)/2)
    cr.scale(scale, scale)
    Gdk.cairo_set_source_pixbuf(cr, image, 0, 0)
    cr.paint()
    cr.restore()


class Switcher:
    def __init__(self):
        self.win = Gtk.Window()
        self.win.set_app_paintable(True)
        self.win.set_visual(self.win.get_screen().get_rgba_visual())
        self.win.set_accept_focus(False)
        self.win.set_decorated(False)
        Layer.init_for_window(self.win)
        Layer.set_namespace(self.win, "hypr-window-preview")
        Layer.set_layer(self.win, Layer.Layer.OVERLAY)
        Layer.set_exclusive_zone(self.win, -1)
        Layer.set_keyboard_mode(self.win, Layer.KeyboardMode.NONE)
        self.win.connect("draw", self.draw)
        self.win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.win.connect("button-press-event", self.click)
        self.theme = None
        self.apply_theme()
        self.ids = []
        self.pending = self.refresh = 0
        self.generation = 0
        self.jobs = {}
        self.frames, self.items, self.icons, self.boxes = {}, {}, {}, {}
        path = Path(os.environ["XDG_RUNTIME_DIR"]) / "hypr" / os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(path / ".socket2.sock"))
        self.buf = b""
        GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_DEFAULT,
                          GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.receive)

    def apply_theme(self):
        theme = load_theme(self.theme or Theme())
        if theme == self.theme:
            return
        if self.theme is None or theme.font_file != self.theme.font_file:
            # Use the shell's private font only for this widget. Older Pango
            # versions can still use the system's matching font or fallback.
            font_map = None
            if theme.font_file and hasattr(Pango.FontMap, "add_font_file"):
                try:
                    font_map = PangoCairo.FontMap.new()
                    font_map.add_font_file(str(theme.font_file))
                except GLib.Error:
                    font_map = None
            self.win.set_font_map(font_map)
            self.win.get_pango_context().set_round_glyph_positions(False)
        self.font = Pango.FontDescription()
        self.font.set_family(theme.family)
        if theme.family == "Google Sans Flex":
            # Keep the font's default optical size. Pango's small-text
            # optical sizing adds extra space between letters at 14 px.
            self.font.set_variations("opsz=18")
        self.font.set_weight(theme.weight)
        self.font.set_absolute_size(theme.size * Pango.SCALE)
        self.theme = theme
        self.win.queue_draw()

    def receive(self, _, condition):
        data = self.sock.recv(65536)
        if not data:
            Gtk.main_quit()
            return False
        *lines, self.buf = (self.buf + data).split(b"\n")
        for line in lines:
            if not line.startswith(PREFIX):
                continue
            message = line[len(PREFIX):].decode("ascii", "ignore")
            if message == "hide":
                self.hide()
            elif message.startswith("show:"):
                _, screen, index, ids = message.split(":", 3)
                ids = ids.split(",")
                if ids != self.ids:
                    self.hide()
                    self.ids = ids
                    self.screen = int(screen)
                    # Don't flash the overlay or capture for a quick two-key tap.
                    self.pending = GLib.timeout_add(85, self.open)
                self.index = int(index)-1
                if self.win.get_visible():
                    self.layout()
                    self.update()
        return True

    def hide(self):
        self.generation += 1
        self.win.hide()
        for source in (self.pending, self.refresh):
            if source:
                GLib.source_remove(source)
        self.pending = self.refresh = 0
        self.ids = []
        self.frames.clear()
        self.items.clear()
        self.icons.clear()
        self.boxes.clear()
        for job in self.jobs.values():
            job.cancel()
        self.jobs.clear()

    def open(self):
        self.pending = 0
        if not self.ids:
            return False
        self.apply_theme()
        self.items = {w["stableId"]: w for w in query("clients") if w["stableId"] in self.ids}
        outputs = query("monitors")
        out = next((m for m in outputs if m["id"] == self.screen), outputs[0])
        display = Gdk.Display.get_default()
        monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
        mon = next((m for m in monitors if (m.get_geometry().x, m.get_geometry().y)
                    == (out["x"], out["y"])), monitors[0])
        Layer.set_monitor(self.win, mon)
        g = mon.get_geometry()
        self.scale = mon.get_scale_factor()
        self.cols = min(5, max(1, int(g.width * .90 / 270)))
        self.rows = min(3, max(1, int(g.height * .82 / 218)))
        n = min(len(self.ids), self.cols * self.rows)
        rows = math.ceil(n / self.cols)
        self.cols = math.ceil(n / rows)
        self.width = min(346, (int(g.width * .91) - 2*PAD + GAP)//self.cols - GAP)
        self.height = min(round(self.width * .585) + HEADER,
                          (int(g.height * .85) - 2*PAD + GAP)//rows - GAP)
        self.capacity = self.cols * rows
        self.panel_w = 2*PAD + self.cols*(self.width+GAP)-GAP
        self.panel_h = 2*PAD + rows*(self.height+GAP)-GAP
        self.win.set_size_request(self.panel_w, self.panel_h)
        self.win.resize(self.panel_w, self.panel_h)
        self.layout()
        self.win.show_all()
        self.update()
        self.refresh = GLib.timeout_add(1500, self.update, True)
        return False

    def layout(self):
        self.boxes.clear()
        start = self.index // self.capacity * self.capacity
        end = min(start + self.capacity, len(self.ids))
        for i in range(start, end):
            row, col = divmod(i-start, self.cols)
            count = min(self.cols, end-start-row*self.cols)
            x = PAD + (self.cols-count)*(self.width+GAP)/2 + col*(self.width+GAP)
            self.boxes[i] = (x, PAD + row*(self.height+GAP))
        self.win.queue_draw()

    def update(self, refresh=False):
        if not self.ids:
            return False
        if refresh:
            self.apply_theme()
        for i in sorted(self.boxes, key=lambda j: abs(j-self.index)):
            token = self.ids[i]
            if token not in self.items or token in self.jobs or (not refresh and token in self.frames):
                continue
            job = POOL.submit(capture, token, self.width*self.scale, (self.height-HEADER)*self.scale)
            self.jobs[token] = job
            job.add_done_callback(lambda f, k=token, gen=self.generation:
                                  GLib.idle_add(self.ready, gen, k, f))
        return True

    def ready(self, gen, token, job):
        if gen != self.generation:
            return False
        self.jobs.pop(token, None)
        try:
            self.frames[token] = job.result()
        except (subprocess.SubprocessError, GLib.Error, OSError):
            pass  # A protected or closed window still has an icon and title.
        self.win.queue_draw()
        return False

    def click(self, _, event):
        for i, (x,y) in self.boxes.items():
            if x <= event.x < x+self.width and y <= event.y < y+self.height:
                if event.button == 1:
                    subprocess.Popen(["hyprctl", "eval",
                        f'require("config.switcher").finish(false, {i+1})'], stdout=subprocess.DEVNULL)
                break
        return True

    def draw(self, widget, cr):
        if not self.ids:
            return True
        rect(cr, .5, .5, self.panel_w-1, self.panel_h-1, 22)
        cr.set_source_rgba(*self.theme.panel, .975)
        cr.fill_preserve()
        cr.set_source_rgba(*self.theme.outline, .32)
        cr.set_line_width(1)
        cr.stroke()
        for i, (x,y) in self.boxes.items():
            token = self.ids[i]
            item = self.items.get(token, {})
            active = i == self.index
            w, h = self.width, self.height
            rect(cr, x,y,w,h,14)
            cr.set_source_rgb(*(self.theme.selected if active else self.theme.card))
            cr.fill_preserve()
            cr.set_source_rgba(*self.theme.accent, 1 if active else .12)
            cr.set_line_width(3 if active else 1)
            cr.stroke()
            name = item.get("class", "")
            if name not in self.icons:
                self.icons[name] = icon_for(name)
            icon = self.icons[name]
            paint_image(cr, icon, x+12,y+10,22,22)
            label = widget.create_pango_layout(item.get("title") or name or "Window closed")
            label.set_single_paragraph_mode(True)
            label.set_font_description(self.font)
            label.set_width((w-58)*Pango.SCALE)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            cr.set_source_rgb(*self.theme.title)
            cr.move_to(x+42, y+(HEADER-label.get_pixel_size()[1])/2)
            PangoCairo.show_layout(cr, label)
            cr.save()
            rect(cr,x+6,y+HEADER,w-12,h-HEADER-6,9)
            cr.clip()
            cr.set_source_rgb(*self.theme.preview)
            cr.paint()
            if token in self.frames:
                paint_image(cr,self.frames[token],x+6,y+HEADER,w-12,h-HEADER-6)
            else:
                paint_image(cr,icon,x+w/2-22,y+(h+HEADER)/2-22,44,44)
            cr.restore()
        return True


if __name__ == "__main__":
    app = Switcher()
    Gtk.main()
