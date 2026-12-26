#!/usr/bin/env python3
"""Neve sul desktop. Eseguito una volta si accende, eseguito di nuovo si spegne."""
import math
import os
import random
import signal
import subprocess
import sys
from pathlib import Path

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkX11', '3.0')
from gi.repository import Gdk, GdkX11, GLib, Gtk

FLAKES = 100          # per monitor
FPS = 15
COLUMN = 3            # larghezza in pixel di ogni punto del manto
SETTLE = 68           # quanta neve lascia un fiocco (pixel x punto)
PILE_EVERY = 8        # il manto si ridisegna ogni tot fotogrammi della neve
MELT_SECONDS = 130    # più è alto, più lentamente si scioglie
MAX_DEPTH = 70        # spessore massimo del manto in pixel
SPREAD = [math.exp(-(i / 4) ** 2 / 2) for i in range(-10, 11)]  # cumulo a campana
SPREAD = [w / sum(SPREAD) for w in SPREAD]
PIDFILE = Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp')) / 'neve-desktop.pid'


def stop_running():
    """Spegne l'istanza già attiva; True se ce n'era una."""
    try:
        pid = int(PIDFILE.read_text())
        if b'neve.py' not in Path(f'/proc/{pid}/cmdline').read_bytes():
            return False
        os.kill(pid, signal.SIGTERM)
        return True
    except (OSError, ValueError):
        return False


class Layer(Gtk.Window):
    """Finestra sul desktop: sotto i programmi e trasparente ai clic."""

    def __init__(self, x, y, width, height):
        super().__init__(title='Neve')
        self.set_decorated(False)
        self.set_keep_below(True)
        self.set_accept_focus(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.stick()
        self.set_default_size(width, height)
        self.move(x, y)
        self.set_app_paintable(True)

    def present_layer(self):
        self.realize()
        self.get_window().input_shape_combine_region(cairo.Region(), 0, 0)
        self.show()


class Pile(Layer):
    """La neve posata: trasparenza vera, profilo sfumato."""

    def __init__(self, x, floor, width):
        super().__init__(x, floor - MAX_DEPTH, width, MAX_DEPTH)
        self.set_visual(self.get_screen().get_rgba_visual())
        self.depth = [0.0] * (width // COLUMN + 2)
        self.connect('draw', self.paint)
        self.present_layer()

    def settle(self, column, size):
        amount = SETTLE * size / 3
        for i, share in enumerate(SPREAD, column - len(SPREAD) // 2):
            if 0 <= i < len(self.depth):
                self.depth[i] = min(MAX_DEPTH - 1, self.depth[i] + amount * share)

    def melt(self, seconds):
        # scioglimento, più un assestamento che arrotonda il profilo
        keep = 1 - seconds / MELT_SECONDS
        d = self.depth
        self.depth = [(b + .3 * (a + c - 2 * b)) * keep
                      for a, b, c in zip([d[0]] + d[:-1], d, d[1:] + [d[-1]])]
        self.queue_draw()

    def paint(self, _widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.move_to(0, MAX_DEPTH + 2)
        for i, depth in enumerate(self.depth):
            cr.line_to(i * COLUMN, MAX_DEPTH - depth)
        cr.line_to(len(self.depth) * COLUMN, MAX_DEPTH + 2)
        cr.close_path()
        shade = cairo.LinearGradient(0, 0, 0, MAX_DEPTH)
        shade.add_color_stop_rgb(0, .97, .98, 1)
        shade.add_color_stop_rgb(1, .68, .79, .95)
        cr.set_source(shade)
        cr.fill()
        return True


class Snow(Layer):
    # La finestra è bianca e ritagliata sulla forma dei fiocchi: niente
    # trasparenze da ricalcolare su tutto lo schermo, quindi poca CPU.
    def __init__(self, area, screen_area):
        super().__init__(area.x, area.y, area.width, area.height)
        self.width = area.width
        self.floor = min(area.y + area.height, screen_area.y + screen_area.height) - area.y
        self.pile = Pile(area.x, area.y + self.floor, area.width)
        self.ticks = 0
        self.connect('draw', self.paint)
        self.flakes = [self.new_flake(random.uniform(0, self.floor)) for _ in range(FLAKES)]
        self.present_layer()
        self.tick()
        GLib.timeout_add(1000 // FPS, self.tick)

    def new_flake(self, y=-8):
        size = random.choice((3, 3, 3, 4, 4, 5, 7))
        return [random.uniform(0, self.width), y, size,
                size * random.uniform(.5, .8), random.uniform(0, math.tau)]

    def tick(self):
        rects = []
        pile = self.pile
        for flake in self.flakes:
            flake[1] += flake[3]
            flake[4] += .04
            x = int(flake[0] + math.sin(flake[4]) * 14)
            y, s = int(flake[1]), flake[2]
            column = min(max(x // COLUMN, 0), len(pile.depth) - 1)
            if y + s >= self.floor - pile.depth[column]:
                pile.settle(column, s)
                flake[:] = self.new_flake()
            elif s < 3:
                rects.append(cairo.RectangleInt(x, y, s, s))
            else:  # angoli smussati per i fiocchi più grandi
                rects.append(cairo.RectangleInt(x + 1, y, s - 2, s))
                rects.append(cairo.RectangleInt(x, y + 1, s, s - 2))
        self.get_window().shape_combine_region(cairo.Region(rects), 0, 0)
        self.ticks += 1
        if self.ticks % PILE_EVERY == 0:
            pile.melt(PILE_EVERY / FPS)
        return True

    def paint(self, _widget, cr):
        cr.set_source_rgb(.95, .97, 1)
        cr.paint()
        return True


def main():
    if stop_running():
        return
    PIDFILE.write_text(str(os.getpid()))
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)
    display = Gdk.Display.get_default()
    snows = [Snow(display.get_monitor(i).get_workarea(), display.get_monitor(i).get_geometry())
             for i in range(display.get_n_monitors())]
    windows = snows + [s.pile for s in snows]
    santa = subprocess.Popen([sys.executable, str(Path(__file__).with_name('babbo.py')),
                              *(str(w.get_window().get_xid()) for w in windows)])
    Gtk.main()
    santa.terminate()
    PIDFILE.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
