"""Babbo Natale 3D in volo: fotogrammi resi da babbo3d/modello.py, nasi luminosi e scia di stelle."""
import ctypes
import json
import math
import os
import random
import signal
import sys
from pathlib import Path

os.environ['GDK_BACKEND'] = 'x11'

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkX11', '3.0')
from gi.repository import Gdk, GdkX11, GLib, Gtk

SPEED = 170                             # pixel al secondo
PAUSE = (20, 45)                        # secondi di attesa tra due passaggi (a caso)
TRAIL = 4.5                             # secondi di vita di una stella della scia
HALO = 10                               # raggio dell'alone attorno ai nasi

ART = Path(__file__).with_name('babbo3d')
DATA = json.loads((ART / 'dati.json').read_text())
FPS = DATA['fps']
FRAMES = len(DATA['nasi'])


def load(index):
    return cairo.ImageSurface.create_from_png(str(ART / ('f%04d.png' % index)))


SPRITES = [load(i) for i in range(FRAMES)]
SW, SH = SPRITES[0].get_width(), SPRITES[0].get_height()
WW, WH = SW + int(SPEED * TRAIL) + 80, SH + 220             # finestra: disegno più scia e curve
TAIL = (DATA['coda'][0] - SW / 2, DATA['coda'][1] - SH / 2)    # da dove escono le stelle

GOLD, GOLD_HI, WHITE, ICE = (1, .80, .12), (1, .95, .50), (1, 1, 1), (.62, .90, 1)
EDGE = (.80, .38, 0)                    # bordo che stacca le stelle dagli sfondi chiari


def star(cr, x, y, r, color, alpha=1.0):
    for i in range(8):
        angle, radius = i * math.pi / 4, r if i % 2 == 0 else r * .3
        cr.line_to(x + radius * math.cos(angle), y + radius * math.sin(angle))
    cr.close_path()
    cr.set_source_rgba(*color, alpha)
    if r < 5:
        cr.fill()
        return
    cr.fill_preserve()
    cr.set_source_rgba(*EDGE, alpha)
    cr.set_line_width(1.2)
    cr.stroke()


# ---------------------------------------------------------------- traiettoria

class Route:
    """Un passaggio: verso, quota e ondulazioni scelti a caso."""

    def __init__(self, left, right, height, rng=random):
        margin = SW / 2 + SPEED * TRAIL + 40
        self.direction = rng.choice((1, -1))
        self.x0, self.x1 = left - margin, right + margin
        if self.direction < 0:
            self.x0, self.x1 = self.x1, self.x0
        low, high = SH / 2 + 25, max(SH / 2 + 60, height * .48)
        self.y = [rng.uniform(low, high)]
        for _ in range(3):
            self.y.append(min(high, max(low, self.y[-1] + rng.uniform(-260, 260))))
        self.amplitude = rng.uniform(8, 30)
        self.waves = rng.uniform(1.5, 3.5)
        self.shift = rng.uniform(0, math.tau)
        self.duration = abs(self.x1 - self.x0) / SPEED

    def point(self, seconds):
        u = seconds / self.duration
        a, b, c, d = self.y
        v = 1 - u
        y = v ** 3 * a + 3 * v * v * u * b + 3 * v * u * u * c + u ** 3 * d
        return (self.x0 + (self.x1 - self.x0) * u,
                y + self.amplitude * math.sin(math.tau * self.waves * u + self.shift))

    def tilt(self, seconds):
        (ax, ay), (bx, by) = self.point(seconds - .1), self.point(seconds + .1)
        return math.atan((by - ay) / (bx - ax))


# ---------------------------------------------------------------- volo sul desktop

def stack_above(window, others):
    """Mette la finestra subito sopra la neve, quindi dietro a tutti i programmi."""
    x11 = ctypes.CDLL('libX11.so.6')
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x11.XDefaultRootWindow.restype = ctypes.c_ulong
    display = ctypes.c_void_p(x11.XOpenDisplay(None))
    root = x11.XDefaultRootWindow(display)

    def tree(xid):
        r, parent, children, count = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.POINTER(ctypes.c_ulong)(), ctypes.c_uint()
        x11.XQueryTree(display, ctypes.c_ulong(xid), ctypes.byref(r), ctypes.byref(parent),
                       ctypes.byref(children), ctypes.byref(count))
        return parent.value, [children[i] for i in range(count.value)]

    def top_level(xid):
        while tree(xid)[0] not in (root, 0):
            xid = tree(xid)[0]
        return xid

    class Changes(ctypes.Structure):
        _fields_ = [('x', ctypes.c_int), ('y', ctypes.c_int), ('width', ctypes.c_int),
                    ('height', ctypes.c_int), ('border', ctypes.c_int),
                    ('sibling', ctypes.c_ulong), ('mode', ctypes.c_int)]

    stacking = tree(root)[1]  # dal basso verso l'alto
    frames = [f for f in map(top_level, others) if f in stacking]
    if frames:
        changes = Changes(sibling=max(frames, key=stacking.index), mode=0)  # 0 = Above
        x11.XConfigureWindow(display, ctypes.c_ulong(window), 0x60, ctypes.byref(changes))
    x11.XCloseDisplay(display)


class Flight(Gtk.Window):
    def __init__(self, snow_windows):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.snow_windows = snow_windows
        screen = self.get_screen()
        self.composited = screen.is_composited()
        if self.composited:                         # trasparenza vera, bordi sfumati
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        display = Gdk.Display.get_default()
        areas = [display.get_monitor(i).get_geometry() for i in range(display.get_n_monitors())]
        self.left = min(a.x for a in areas)
        self.right = max(a.x + a.width for a in areas)
        self.height = min(a.height for a in areas)
        self.frames = SPRITES
        self.canvas = cairo.ImageSurface(cairo.FORMAT_ARGB32, WW, WH)
        self.route, self.start, self.next_start, self.stars, self.drawn = None, 0, 0, [], 0
        self.ribbon = []
        self.set_default_size(WW, WH)
        self.connect('draw', self.paint)
        self.realize()
        self.get_window().input_shape_combine_region(cairo.Region(), 0, 0)
        self.get_window().shape_combine_region(None if self.composited else cairo.Region(), 0, 0)
        self.move(self.left - WW - 100, 0)
        self.show()
        self.add_tick_callback(self.tick)

    def tick(self, _widget, clock):
        now = clock.get_frame_time() / 1e6
        if self.route is None:
            if now < self.next_start:
                return True
            self.route, self.start, self.stars = Route(self.left, self.right, self.height), now, []
            self.ribbon = []
            stack_above(self.get_window().get_xid(), self.snow_windows)
        if now - self.drawn < 1 / FPS - .004:      # ritmo regolare, senza sprechi
            return True
        self.drawn = now
        seconds = now - self.start
        if seconds > self.route.duration:
            self.route, self.next_start = None, now + random.uniform(*PAUSE)
            self.move(self.left - WW - 100, 0)
            return True
        x, y = self.route.point(seconds)
        direction, tilt = self.route.direction, self.route.tilt(seconds)
        # il disegno sta nella parte anteriore della finestra, dietro resta posto per la scia
        anchor_x = WW - SW / 2 - 20 if direction > 0 else SW / 2 + 20
        left, top = round(x - anchor_x), round(y - WH / 2)
        self.paint_scene(now, x - left, y - top, left, top, direction, tilt,
                         int(seconds * FPS) % FRAMES)
        self.get_window().move(left, top)
        if not self.composited:
            self.get_window().shape_combine_region(
                Gdk.cairo_region_create_from_surface(self.canvas), 0, 0)
        self.queue_draw()
        return True

    def paint_scene(self, now, cx, cy, left, top, direction, tilt, index):
        # nuove stelle all'uscita della slitta, in coordinate dello schermo
        tx, ty = TAIL[0] * direction, TAIL[1]
        sx = left + cx + tx * math.cos(tilt) - ty * math.sin(tilt)
        sy = top + cy + tx * math.sin(tilt) + ty * math.cos(tilt)
        for _ in range(6):
            self.stars.append((now - random.uniform(0, .016), sx + random.uniform(-6, 6),
                               sy + random.gauss(0, 15), random.choice((4, 5, 5.5, 6.5, 8, 10, 14)),
                               random.choice((GOLD_HI, GOLD_HI, WHITE, GOLD, ICE)), random.uniform(0, 6)))
        self.stars = [s for s in self.stars if now - s[0] < TRAIL]

        cr = cairo.Context(self.canvas)
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        # nastro luminoso lungo il percorso appena fatto
        self.ribbon.append((now, sx, sy))
        self.ribbon = [p for p in self.ribbon if now - p[0] < TRAIL * .8]
        cr.set_line_cap(cairo.LINE_CAP_BUTT)
        for (born, ax, ay), (_, bx, by) in zip(self.ribbon, self.ribbon[1:]):
            fade = max(0, 1 - (now - born) / (TRAIL * .8))
            for width, color, alpha in ((30, GOLD, .28), (14, GOLD_HI, .55), (5, WHITE, .95)):
                cr.move_to(ax - left, ay - top)
                cr.line_to(bx - left, by - top)
                cr.set_line_width(width * (.3 + .7 * fade))
                cr.set_source_rgba(*color, alpha * fade)
                cr.stroke()
        for born, x, y, size, color, phase in self.stars:
            age = (now - born) / TRAIL                      # 0 appena nata, 1 dissolta
            fade = (1 - age) ** .9
            twinkle = .8 + .2 * math.sin(now * 9 + phase)
            px, py = x - left, y - top + 26 * age * age + 10 * age * math.sin(phase + age * 5)
            radius = size * (1 - .55 * age) * twinkle
            if size > 9:                                    # alone attorno alle stelle grandi
                cr.set_source_rgba(*GOLD_HI, .22 * fade)
                cr.arc(px, py, radius * 1.3, 0, math.tau)
                cr.fill()
            star(cr, px, py, radius, color, fade)
        cr.translate(cx, cy)
        cr.rotate(tilt)
        cr.scale(direction, 1)
        cr.set_source_surface(self.frames[index], -SW / 2, -SH / 2)
        cr.paint()
        # aloni dei nasi: si disegnano qui perché il render trasparente non li conserva
        for x, y, glow, c in DATA['nasi'][index]:
            x, y, color = x - SW / 2, y - SH / 2, DATA['colori'][c]
            radius = HALO * (.6 + .6 * glow)
            light = cairo.RadialGradient(x, y, 0, x, y, radius)
            light.add_color_stop_rgba(0, *color, .35 + .5 * glow)
            light.add_color_stop_rgba(.4, *color, .15 + .3 * glow)
            light.add_color_stop_rgba(1, *color, 0)
            cr.set_source(light)
            cr.arc(x, y, radius, 0, math.tau)
            cr.fill()
        self.canvas.flush()

    def paint(self, _widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(self.canvas, 0, 0)
        cr.paint()
        return True


if __name__ == '__main__':
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    Flight([int(a) for a in sys.argv[1:]])
    Gtk.main()
