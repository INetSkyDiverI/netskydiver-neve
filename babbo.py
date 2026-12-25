"""Babbo Natale in volo: slitta, renne al galoppo, saluto e scia di stelle."""
import ctypes
import math
import os
import random
import signal
import sys

os.environ['GDK_BACKEND'] = 'x11'

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkX11', '3.0')
from gi.repository import Gdk, GdkX11, GLib, Gtk

SCALE = 1.0                             # grandezza
SPEED = 170                             # pixel al secondo
FPS = 30                                # alzalo a 60 se la scheda video è potente
PAUSE = (20, 45)                        # secondi di attesa tra due passaggi (a caso)
STRIDE = .62                            # secondi per un ciclo di galoppo
BLINK = 8                               # pose tra accensione e spegnimento dei nasi
NOSES = ((.20, .55, 1), (.15, .95, .30), (1, .80, .05), (1, .12, .12))  # blu, verde, giallo, rosso
TRAIL = 3.2                             # secondi di vita di una stella della scia

UW, UH = 640, 170                       # dimensioni del disegno, prima della scala
SW, SH = int(UW * SCALE), int(UH * SCALE)
FRAMES = 48                             # due cicli di galoppo, un saluto completo
WW, WH = SW + 560, SH + 220             # finestra: disegno più scia e curve
TAIL = ((30 - UW / 2) * SCALE, (95 - UH / 2) * SCALE)  # da dove escono le stelle

OUT = (.16, .07, .05)                   # contorno
RED, RED_HI, RED_LO = (.86, .07, .10), (1, .33, .28), (.50, .02, .07)
GOLD, GOLD_HI, GOLD_LO = (.98, .74, .18), (1, .95, .62), (.66, .42, .05)
FUR, FUR_HI, FUR_LO = (.66, .42, .22), (.84, .62, .38), (.40, .23, .11)
CREAM, WHITE, SHADE = (.96, .88, .72), (1, 1, 1), (.80, .85, .93)
SKIN, BLUSH, BLACK = (1, .80, .66), (.96, .52, .48), (.07, .06, .08)
GREEN, GREEN_LO = (.10, .55, .28), (.04, .32, .16)

# Galoppo in otto pose: angoli in gradi rispetto alla verticale, positivo = in avanti.
# 0 volo disteso, 1-3 appoggio e spinta degli anteriori, 4-5 zampe raccolte,
# 6-7 spinta dei posteriori verso il volo disteso.
FORE = ((58, 66), (34, 24), (4, -4), (-30, -34), (-28, -104), (6, -122), (38, -80), (56, 10))
HIND = ((-52, -82, -62), (-30, -98, -44), (8, -82, -6), (50, -26, 36),
        (52, -12, 30), (26, -46, 6), (-12, -60, -22), (-44, -72, -48))


# ---------------------------------------------------------------- strumenti di disegno

def fill(cr, light, dark=None, edge=OUT, width=1.8):
    """Riempie il tracciato con una sfumatura verticale e ne disegna il contorno."""
    _, top, _, bottom = cr.path_extents()
    if dark:
        gradient = cairo.LinearGradient(0, top, 0, bottom)
        gradient.add_color_stop_rgb(0, *light)
        gradient.add_color_stop_rgb(1, *dark)
        cr.set_source(gradient)
    else:
        cr.set_source_rgb(*light)
    if edge:
        cr.fill_preserve()
        cr.set_source_rgb(*edge)
        cr.set_line_width(width)
        cr.stroke()
    else:
        cr.fill()


def ellipse(cr, x, y, rx, ry, light, dark=None, edge=OUT, angle=0):
    cr.save()
    cr.translate(x, y)
    cr.rotate(angle)
    cr.scale(rx, ry)
    cr.new_sub_path()
    cr.arc(0, 0, 1, 0, math.tau)
    cr.restore()
    fill(cr, light, dark, edge)


def path(cr, start, *curves, close=True):
    cr.move_to(*start)
    for curve in curves:
        (cr.curve_to if len(curve) == 6 else cr.line_to)(*curve)
    if close:
        cr.close_path()


def stroke(cr, color, width, *points, edge=OUT):
    for extra, paint in ((2.6, edge), (0, color)):
        if paint:
            cr.move_to(*points[0])
            for point in points[1:]:
                cr.line_to(*point)
            cr.set_source_rgb(*paint)
            cr.set_line_width(width + extra)
            cr.stroke()


def star(cr, x, y, r, color, alpha=1.0):
    for i in range(8):
        angle, radius = i * math.pi / 4, r if i % 2 == 0 else r * .3
        cr.line_to(x + radius * math.cos(angle), y + radius * math.sin(angle))
    cr.close_path()
    cr.set_source_rgba(*color, alpha)
    cr.fill()


def smooth(keys, phase):
    """Interpolazione ciclica (Catmull-Rom) tra le pose chiave."""
    n = len(keys)
    i, t = int(phase) % n, phase % 1
    p0, p1, p2, p3 = (keys[(i + k - 1) % n] for k in range(4))
    return tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                       + (3 * b - a - 3 * c + d) * t ** 3)
                 for a, b, c, d in zip(p0, p1, p2, p3))


# ---------------------------------------------------------------- renna

def limb(cr, x, y, angles, lengths, widths, color):
    """Zampa snodata: muscolo affusolato in alto, stinco sottile, zoccolo."""
    for angle, length, width in zip(angles, lengths, widths):
        a = math.radians(angle)
        nx, ny = x + length * math.sin(a), y + length * math.cos(a)
        stroke(cr, color, width, (x, y), (nx, ny))
        x, y = nx, ny
    a = math.radians(angles[-1])
    cr.save()
    cr.translate(x, y)
    cr.rotate(-a)
    path(cr, (-3, -1), (3, -1), (5, 6), (-3.5, 6))
    fill(cr, BLACK)
    cr.restore()


def antler(cr, x, y, color):
    for points in (((x, y), (x - 6, y - 14), (x - 1, y - 25), (x + 9, y - 30)),
                   ((x - 5, y - 12), (x - 16, y - 18), (x - 18, y - 27)),
                   ((x - 2, y - 22), (x - 8, y - 31)),
                   ((x - 2, y - 7), (x + 10, y - 16))):
        stroke(cr, color, 2.8, *points)


def reindeer(cr, x, y, phase, color, lit):
    """phase: posizione nel ciclo di galoppo, da 0 a 8. color, lit: il naso."""
    turn = math.tau * phase / 8
    y += -4.5 * math.cos(turn) + 1.5 * math.cos(2 * turn)    # su in volo, giù in appoggio
    pitch = math.radians(-7 * math.sin(turn))                # il corpo beccheggia
    cr.save()
    cr.translate(x, y)
    cr.rotate(pitch)
    lean = math.degrees(pitch)

    def legs(lag, dx, color, thin):
        hind = [a + lean for a in smooth(HIND, phase + lag)]
        fore = [a + lean for a in smooth(FORE, phase + lag)]
        limb(cr, -17 + dx, 3, hind, (15, 16, 15), (10 * thin, 5.5 * thin, 4 * thin), color)
        limb(cr, 17 + dx, 3, fore, (19, 20), (8 * thin, 4.2 * thin), color)

    legs(.7, 4, FUR_LO, .9)                                   # zampe lontane
    antler(cr, 41, -34, GOLD_LO)
    path(cr, (-27, -6), (-40, -18, -36, -2, -27, 2))          # coda
    fill(cr, CREAM, FUR)
    nod = 3 * math.sin(turn + .9)                             # testa e collo
    path(cr, (-29, -2), (-26, -17, 4, -13, 16, -12),
         (22, -22 + nod * .5, 28, -34 + nod, 36, -36 + nod),
         (40, -40 + nod, 52, -38 + nod, 55, -31 + nod),
         (64, -29 + nod, 66, -22 + nod, 57, -20 + nod),
         (50, -18 + nod, 45, -20 + nod, 42, -18 + nod),
         (38, -8, 37, 7, 22, 11),
         (6, 8, -12, 17, -20, 13),
         (-30, 12, -31, 6, -29, -2))
    fill(cr, FUR_HI, FUR_LO)
    cr.save()
    cr.set_operator(cairo.OPERATOR_ATOP)                      # luci solo sul mantello
    for cx, cy, r, alpha in ((-14, -5, 17, .34), (20, -4, 15, .30), (40, -32 + nod, 11, .26)):
        glow = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
        glow.add_color_stop_rgba(0, 1, .90, .70, alpha)
        glow.add_color_stop_rgba(1, 1, .90, .70, 0)
        cr.set_source(glow)
        cr.arc(cx, cy, r, 0, math.tau)
        cr.fill()
    for i in range(16):
        fx, fy = -22 + (i * 29) % 42, -8 + (i * 17) % 14
        cr.move_to(fx, fy)
        cr.line_to(fx - 4, fy + 1.5)
        cr.set_source_rgba(.30, .16, .07, .45)
        cr.set_line_width(1)
        cr.stroke()
    cr.restore()
    ellipse(cr, 0, 8, 16, 3.5, CREAM, edge=None)
    ellipse(cr, 33, -3, 5, 10, CREAM, edge=None, angle=.5)
    legs(0, 0, FUR, 1)                                        # zampe vicine
    ellipse(cr, 33, -37 + nod, 3.5, 8, FUR_HI, FUR, angle=-.8 - .15 * math.sin(turn))
    antler(cr, 47, -36 + nod, GOLD)
    ellipse(cr, 47, -30 + nod, 2.6, 3, BLACK, edge=None)
    ellipse(cr, 48, -31 + nod, .9, .9, WHITE, edge=None)
    nose_x, nose_y = 62.5, -24 + nod
    bright = tuple(c + (1 - c) * .45 for c in color) if lit else tuple(c * .55 for c in color)
    ellipse(cr, nose_x - .8, nose_y, 4.1, 3.8, bright, color if lit else tuple(c * .3 for c in color))
    if lit:
        ellipse(cr, nose_x - 2, nose_y - 1.3, 1.2, 1.1, WHITE, edge=None)
    stroke(cr, RED, 5, (23, -19), (39, -9))                   # collare e finimenti
    stroke(cr, GREEN, 4, (-3, -13), (1, 12))
    for bx, by in ((26, -15), (32, -11), (38, -8)):
        ellipse(cr, bx, by + 3 + .6 * math.sin(turn * 2 + bx), 2.8, 2.8, GOLD_HI, GOLD_LO)
    cr.restore()


# ---------------------------------------------------------------- Babbo Natale e slitta

def gift(cr, x, y, w, h, color, dark):
    cr.rectangle(x, y, w, h)
    fill(cr, color, dark)
    stroke(cr, GOLD, 3, (x + w / 2, y), (x + w / 2, y + h), edge=None)
    for side in (-1, 1):
        ellipse(cr, x + w / 2 + side * 4.5, y - 2, 4.5, 3, GOLD_HI, GOLD_LO, angle=side * .5)


def santa(cr, t):
    """t: avanzamento del saluto, da 0 a 1."""
    wave = 1.6 + 1.6 * math.sin(math.tau * 2 * t)
    gift(cr, 38, 48, 18, 17, GREEN, GREEN_LO)
    gift(cr, 67, 40, 16, 20, (.20, .45, .90), (.08, .20, .55))
    path(cr, (30, 92), (12, 76, 22, 52, 46, 58), (50, 50, 66, 50, 64, 60),         # sacco
         (84, 66, 88, 86, 80, 94))
    fill(cr, (.72, .50, .28), (.38, .24, .12))
    stroke(cr, GOLD, 3, (44, 61), (66, 63))
    stroke(cr, RED_LO, 10, (112, 62), (128, 74), (144, 70))                        # braccio con le redini
    ellipse(cr, 148, 69, 6, 5.5, GREEN, GREEN_LO)
    path(cr, (84, 96), (76, 70, 82, 48, 102, 46), (122, 44, 134, 64, 128, 96))     # busto
    fill(cr, RED_HI, RED_LO)
    path(cr, (111, 49), (116, 62, 117, 78, 116, 94), close=False)
    cr.set_source_rgb(*WHITE)
    cr.set_line_width(6)
    cr.stroke()
    stroke(cr, BLACK, 7, (83, 82), (129, 82), edge=None)
    cr.rectangle(110, 77.5, 10, 9)
    fill(cr, GOLD_HI, GOLD_LO)
    ellipse(cr, 109, 32, 12, 12, SKIN, (.90, .62, .50))
    path(cr, (97, 34), (90, 56, 100, 66, 108, 62), (112, 70, 124, 66, 124, 58),    # barba
         (134, 54, 130, 40, 122, 36), (116, 46, 104, 44, 97, 34))
    fill(cr, WHITE, SHADE)
    for dx, angle in ((-6, .35), (6, -.35)):
        ellipse(cr, 116 + dx, 40, 7.5, 3.6, WHITE, SHADE, angle=angle)
    ellipse(cr, 112, 36, 3.4, 3, BLUSH, edge=None)
    ellipse(cr, 120, 34, 4, 3.6, (1, .66, .56), BLUSH)
    ellipse(cr, 113, 29, 1.7, 2, BLACK, edge=None)
    stroke(cr, WHITE, 3, (108, 24), (117, 23), edge=None)
    path(cr, (96, 22), (99, 0, 122, -2, 123, 18))                                  # cappello
    fill(cr, RED_HI, RED)
    path(cr, (104, 6), (88, 6, 80, 14 + wave, 70, 24 + wave * 2),
         (82, 22 + wave, 90, 16, 100, 20))
    fill(cr, RED_HI, RED_LO)
    ellipse(cr, 69, 26 + wave * 2, 7, 7, WHITE, SHADE)
    stroke(cr, WHITE, 8, (96, 21), (123, 19))


def glove(cr):
    """Guanto bianco aperto, visto di palmo; il polso è nell'origine, le dita verso l'alto."""
    shade = cairo.LinearGradient(-7, -20, 8, 0)
    shade.add_color_stop_rgb(0, 1, 1, 1)
    shade.add_color_stop_rgb(1, .80, .85, .94)
    cr.set_source(shade)
    fingers = (((-3.9, -9), (-6.0, -17.0), 3.0), ((-1.4, -10), (-2.1, -20.2), 3.2),
               ((1.3, -10), (2.0, -20.6), 3.2), ((3.8, -9), (6.0, -17.6), 2.9))
    for base, tip, width in fingers:
        cr.set_line_width(width)
        cr.move_to(*base)
        cr.line_to(*tip)
        cr.stroke()
    cr.set_line_width(3.6)                                    # pollice, curvo e aperto
    cr.move_to(-3, -3.5)
    cr.curve_to(-7, -5, -9, -8, -10.2, -11.8)
    cr.stroke()
    path(cr, (-3.6, 0), (-6, -3, -6.2, -8, -5.2, -11), (-2, -12.6, 2, -12.6, 5.2, -11),
         (6.2, -7, 5.6, -2.6, 3.6, 0))
    cr.fill()
    cr.set_source_rgba(.45, .55, .75, .55)                    # pieghe tra le dita e del palmo
    cr.set_line_width(.7)
    for x0, x1 in ((-2.7, -3.6), (0, 0), (2.6, 3.5)):
        cr.move_to(x0, -10.2)
        cr.line_to(x1, -14.6)
        cr.stroke()
    cr.move_to(-3.6, -4)
    cr.curve_to(-1.5, -5.5, -1, -8, -1.6, -9.6)
    cr.stroke()


def waving_arm(cr, seconds):
    """Braccio sempre alzato: l'avambraccio oscilla dal gomito e il polso lo segue."""
    beat = math.tau * 1.45 * seconds
    # angoli dalla verticale: positivo verso il senso di marcia
    upper = math.radians(74 + 3 * math.sin(beat - .4))
    fore = math.radians(17 + 21 * math.sin(beat))
    wrist = fore + math.radians(15 * math.sin(beat - .9))
    shoulder = (123, 65)
    elbow = (shoulder[0] + 20 * math.sin(upper), shoulder[1] - 20 * math.cos(upper))
    hand = (elbow[0] + 18 * math.sin(fore), elbow[1] - 18 * math.cos(fore))
    stroke(cr, RED, 12.5, shoulder, elbow, edge=None)
    stroke(cr, RED, 11, elbow, hand, edge=None)
    cr.save()
    cr.translate(*hand)
    cr.rotate(wrist)
    cr.scale(.95, .95)
    glove(cr)
    ellipse(cr, 0, .5, 6, 3.4, GOLD_HI, GOLD_LO, edge=None)   # polsino
    cr.restore()


def sleigh(cr):
    for x in (52, 128):
        stroke(cr, GOLD_LO, 4, (x, 122), (x + 4, 108))
    stroke(cr, GOLD, 5.5, (22, 116), (30, 126), (158, 126), (174, 120), (180, 108),
           (174, 100), (166, 102), (168, 109))
    path(cr, (16, 64), (26, 62, 30, 72, 30, 80), (50, 96, 82, 82, 118, 84),        # scocca
         (148, 84, 146, 58, 166, 56), (180, 56, 180, 70, 170, 72),
         (176, 108, 140, 112, 96, 112), (50, 114, 12, 104, 16, 64))
    fill(cr, RED_HI, RED_LO, edge=GOLD, width=4.5)
    path(cr, (30, 94), (60, 108, 116, 108, 156, 90), close=False)
    cr.set_source_rgb(*GOLD_HI)
    cr.set_line_width(2)
    cr.stroke()
    path(cr, (18, 65), (8, 54, 26, 50, 26, 60), close=False)
    cr.set_source_rgb(*GOLD)
    cr.set_line_width(4)
    cr.stroke()
    star(cr, 92, 98, 9, GOLD_HI)
    for x in (62, 122):
        star(cr, x, 99, 4.5, GOLD)


def frame(index):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, SW, SH)
    cr = cairo.Context(surface)
    cr.scale(SCALE, SCALE)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.translate(8, 18)
    gallop = index * 8 / (FRAMES / 2)
    spots = [(228 + i * 102, 82) for i in range(4)]
    path(cr, (150, 66), (185, 98, 215, 84, spots[0][0], spots[0][1]), close=False)  # redini
    for x, y in spots[1:]:
        cr.line_to(x, y)
    cr.line_to(spots[-1][0] + 34, spots[-1][1] - 10)
    cr.set_source_rgb(*GOLD)
    cr.set_line_width(2.6)
    cr.stroke()
    for order, (x, y) in enumerate(spots):
        # ogni renna segue di poco quella davanti: l'onda percorre il traino
        lit = (index // BLINK + order) % 2 == 0              # nasi accesi a turno
        reindeer(cr, x, y, (gallop + order * .9) % 8, NOSES[order], lit)
    santa(cr, index / FRAMES)
    sleigh(cr)
    surface.flush()
    return surface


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
        self.frames = [frame(i) for i in range(FRAMES)]
        self.canvas = cairo.ImageSurface(cairo.FORMAT_ARGB32, WW, WH)
        self.route, self.start, self.next_start, self.stars, self.drawn = None, 0, 0, [], 0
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
                         self.frames[int(seconds / STRIDE * FRAMES / 2) % FRAMES])
        self.get_window().move(left, top)
        if not self.composited:
            self.get_window().shape_combine_region(
                Gdk.cairo_region_create_from_surface(self.canvas), 0, 0)
        self.queue_draw()
        return True

    def paint_scene(self, now, cx, cy, left, top, direction, tilt, sprite):
        # nuove stelle all'uscita della slitta, in coordinate dello schermo
        tx, ty = TAIL[0] * direction, TAIL[1]
        sx = left + cx + tx * math.cos(tilt) - ty * math.sin(tilt)
        sy = top + cy + tx * math.sin(tilt) + ty * math.cos(tilt)
        for _ in range(120 // FPS):
            self.stars.append((now - random.uniform(0, .016), sx + random.uniform(-6, 6),
                               sy + random.gauss(0, 9), random.uniform(2.5, 7.5),
                               random.choice((GOLD_HI, GOLD_HI, WHITE, GOLD)), random.uniform(0, 6)))
        self.stars = [s for s in self.stars if now - s[0] < TRAIL]

        cr = cairo.Context(self.canvas)
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        for born, x, y, size, color, phase in self.stars:
            age = (now - born) / TRAIL                      # 0 appena nata, 1 dissolta
            fade = (1 - age) ** 1.6
            twinkle = .8 + .2 * math.sin(now * 9 + phase)
            px, py = x - left, y - top + 26 * age * age + 10 * age * math.sin(phase + age * 5)
            star(cr, px, py, size * (1 - .7 * age) * twinkle, color, fade)
        cr.translate(cx, cy)
        cr.rotate(tilt)
        cr.scale(direction, 1)
        cr.set_source_surface(sprite, -SW / 2, -SH / 2)
        cr.paint()
        # il braccio si disegna a ogni fotogramma, con un ritmo indipendente dal galoppo
        cr.translate(-SW / 2, -SH / 2)
        cr.scale(SCALE, SCALE)
        cr.translate(8, 18)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        waving_arm(cr, now)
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
