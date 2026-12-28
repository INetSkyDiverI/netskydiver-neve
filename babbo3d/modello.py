"""Babbo Natale 3D con slitta e renne, ricalcato su santaclaus.png.

blender -b --python modello.py -- <cartella> [fotogramma di prova]
Coordinate: i pixel dell'immagine di riferimento (x, y) più la profondità d
(negativa = verso chi guarda).
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT = ARGS[0]
TEST = int(ARGS[1]) if len(ARGS) > 1 else None
N = 60                                   # fotogrammi del ciclo
CROP = (130, 590, 1810, 1450)            # zona dell'immagine inquadrata
SIZE = (416, 213)
NOSE_COLORS = ((1.0, .05, .04), (.08, 1.0, .18), (.10, .45, 1.0), (1.0, .75, .02))  # rosso verde blu giallo

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def V(x, y, d=0.0):
    return Vector(((x - 960) / 100, d, (960 - y) / 100))


def linear(c):
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)


def material(name, hexa, rough=.55, spec=.3, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    rgb = linear(tuple(int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Specular'].default_value = spec
    b.inputs['Metallic'].default_value = metal
    return m


RED = material('rosso', 'd3252a', .5)
RED_D = material('rosso_scuro', 'a5151c', .6)
WHITE = material('bianco', 'f6f3ee', .7, .15)
SKIN = material('pelle', 'f2bd9c', .6, .2)
BLUSH = material('guance', 'ea8a7c', .7, .1)
NOSE_S = material('naso_babbo', 'ea8a72', .45)
DARK = material('scuro', '4a2318', .5)
MOUTH = material('bocca', '6e1410', .6)
TONGUE = material('lingua', 'd9585a', .5)
BELT = material('cintura', '3a2420', .45)
GOLD = material('oro', 'e6a849', .32, .5, .35)
WOOD = material('oro_slitta', 'c98a45', .38, .4, .2)
GREEN = material('verde', '3c7d37', .42, .4)
GREEN_D = material('verde_scuro', '1f4a20', .6)
GREEN_G = material('verde_pacco', '4f8f3d', .5)
BLUE = material('blu', '3d72aa', .5)
FUR = material('pelo', 'bd8250', .72, .15)
FUR_L = material('pelo_chiaro', 'e8c49a', .75, .12)
FUR_D = material('pelo_scuro', '9a6038', .75, .12)
ANTLER = material('corna', '6b3d2b', .65, .2)
HOOF = material('zoccoli', '50251c', .4, .4)


def link(o, mat=None):
    scene.collection.objects.link(o)
    if mat:
        o.data.materials.append(mat)
    return o


def empty(name, pos, parent=None):
    e = bpy.data.objects.new(name, None)
    link(e)
    e['w'] = list(pos)
    if parent:
        e.parent = parent
        e.location = pos - Vector(parent['w'])
    else:
        e.location = pos
    return e


def child(o, parent):
    """o ha vertici/posizione in coordinate del mondo: li rende relativi a parent."""
    if parent:
        o.parent = parent
        o.location = o.location - Vector(parent['w'])
    return o


def mesh_obj(name, verts, faces, mat, parent=None, pos=Vector(), smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    for p in me.polygons:
        p.use_smooth = smooth
    o = bpy.data.objects.new(name, me)
    o.location = pos
    link(o, mat)
    return child(o, parent)


def ball(x, y, d, rx, rz, mat, parent=None, rd=None, tilt=0):
    """Ellissoide: rx, rz, rd in pixel; tilt in gradi antiorari."""
    seg, ring = 40, 20
    verts = [(0, 0, 1)]
    for j in range(1, ring):
        a = math.pi * j / ring
        verts += [(math.sin(a) * math.cos(math.tau * i / seg), math.sin(a) * math.sin(math.tau * i / seg),
                   math.cos(a)) for i in range(seg)]
    verts.append((0, 0, -1))
    faces = [(0, 1 + i, 1 + (i + 1) % seg) for i in range(seg)]
    for j in range(ring - 2):
        a, b = 1 + j * seg, 1 + (j + 1) * seg
        faces += [(a + i, b + i, b + (i + 1) % seg, a + (i + 1) % seg) for i in range(seg)]
    last, end = 1 + (ring - 2) * seg, len(verts) - 1
    faces += [(end, last + (i + 1) % seg, last + i) for i in range(seg)]
    rd = rd if rd is not None else min(rx, rz)
    verts = [(v[0] * rx / 100, v[1] * rd / 100, v[2] * rz / 100) for v in verts]
    o = mesh_obj('palla', verts, faces, mat, parent, V(x, y, d))
    o.rotation_euler.y = -math.radians(tilt)
    return o


def tube(points, mat, parent=None, closed=False, caps=True):
    """Tubo morbido lungo i punti (x, y, d, raggio in pixel)."""
    cu = bpy.data.curves.new('tubo', 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = 1.0
    cu.bevel_resolution = 6
    cu.resolution_u = 12
    cu.use_fill_caps = True
    s = cu.splines.new('BEZIER')
    s.bezier_points.add(len(points) - 1)
    for p, (x, y, d, r) in zip(s.bezier_points, points):
        p.co = V(x, y, d)
        p.radius = r / 100
        p.handle_left_type = p.handle_right_type = 'AUTO'
    s.use_cyclic_u = closed
    o = bpy.data.objects.new('tubo', cu)
    link(o, mat)
    child(o, parent)
    if caps and not closed:
        for x, y, d, r in (points[0], points[-1]):
            ball(x, y, d, r, r, mat, parent)
    return o


def box(x, y, d, w, h, depth, mat, parent=None, tilt=0, bevel=9):
    sx, sy, sz = w / 200, depth / 200, h / 200
    verts = [(i * sx, j * sy, k * sz) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    o = mesh_obj('scatola', verts, faces, mat, parent, V(x, y, d))
    o.rotation_euler.y = -math.radians(tilt)
    mod = o.modifiers.new('smusso', 'BEVEL')
    mod.width, mod.segments = bevel / 100, 4
    o.data.use_auto_smooth = True
    return o


def smooth_outline(pts, steps=8):
    n, out = len(pts), []
    for i in range(n):
        p0, p1, p2, p3 = (Vector(pts[(i + k - 1) % n]) for k in range(4))
        for s in range(steps):
            t = s / steps
            out.append(.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                             + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    return out


def slab(pts, d0, d1, mat, bevel=14):
    """Lastra bombata ricavata da un profilo dell'immagine."""
    line = smooth_outline(pts)
    n = len(line)
    verts = [V(p.x, p.y, d0) for p in line] + [V(p.x, p.y, d1) for p in line]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    faces += [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
    o = mesh_obj('lastra', verts, faces, mat, smooth=True)
    mod = o.modifiers.new('smusso', 'BEVEL')
    mod.width, mod.segments, mod.limit_method = bevel / 100, 5, 'ANGLE'
    o.data.use_auto_smooth = True
    return o


# ------------------------------------------------------------------ pacchi
def bow(x, y, d, s, tilt=0):
    for side in (-1, 1):
        pts = [(0, 0), (30, -34), (66, -36), (72, -12), (46, 2)]
        tube([(x + side * px * s, y + (py - side * px * math.tan(math.radians(tilt))) * s, d, 10 * s)
              for px, py in pts], GOLD, closed=True)
        tube([(x, y, d - .05, 9 * s), (x + side * 34 * s, y + 12 * s, d - .12, 8 * s),
              (x + side * 52 * s, y + 24 * s, d - .1, 5 * s)], GOLD)
    ball(x, y - 4 * s, d - .1, 19 * s, 17 * s, GOLD)


def gift(x, y, d, w, h, mat, tilt=0, depth=110, s=1.0):
    a = math.radians(tilt)

    def at(dx, dy):                       # punto ruotato attorno al centro del pacco
        return x + dx * math.cos(a) + dy * math.sin(a), y - dx * math.sin(a) + dy * math.cos(a)

    box(x, y, d, w, h, depth, mat, tilt=tilt)
    box(*at(0, -h / 2), d, w + 20, 40, depth + 16, mat, tilt=tilt)
    front = d - depth / 200
    box(*at(0, 8), front - .02, w * .17, h, 6, GOLD, tilt=tilt, bevel=2)
    box(*at(0, -h / 2), front - .10, w * .18, 43, 6, GOLD, tilt=tilt, bevel=2)
    box(*at(0, -h / 2 - 18), d, w * .17, 8, depth + 20, GOLD, tilt=tilt, bevel=2)
    bow(*at(0, -h / 2 - 30), front + .25, s, tilt)


gift(248, 735, .75, 150, 120, GREEN_G, 9, s=.88)
gift(432, 765, .85, 185, 150, GREEN_G, -3, s=1.02)
gift(505, 885, .65, 110, 120, GOLD, -4, s=.6)
gift(268, 880, .10, 185, 165, BLUE, 10, s=1.0)
gift(422, 965, -.15, 185, 190, RED, 1, s=1.04)

# ------------------------------------------------------------------ slitta
slab([(188, 940), (300, 960), (420, 1040), (520, 1080), (680, 1070), (780, 1030), (912, 1010),
      (920, 1180), (870, 1270), (500, 1290), (270, 1230), (222, 1130)], .72, 1.05, GREEN_D)
box(560, 1250, .15, 620, 90, 190, GREEN_D, bevel=25)
slab([(178, 940), (260, 958), (350, 1000), (405, 1062), (450, 1145), (495, 1200), (565, 1232),
      (625, 1218), (652, 1170), (662, 1085), (700, 1052), (800, 1055), (895, 1045), (922, 1120),
      (920, 1200), (895, 1262), (830, 1297), (700, 1308), (500, 1303), (350, 1272), (268, 1228),
      (232, 1140), (222, 1030), (205, 975)], -.95, -.55, GREEN)
tube([(158, 932, -.95, 19), (240, 928, -1.0, 20), (330, 962, -1.0, 21), (400, 1040, -1.0, 21),
      (455, 1145, -1.0, 21), (515, 1220, -1.0, 21), (585, 1238, -1.0, 21), (640, 1205, -1.0, 21),
      (652, 1120, -1.05, 21), (668, 1070, -1.15, 22), (710, 1053, -1.25, 23), (735, 1078, -1.3, 22),
      (728, 1102, -1.3, 20), (703, 1102, -1.3, 17), (697, 1086, -1.3, 14), (711, 1078, -1.3, 11)], WOOD)
tube([(722, 1062, -.55, 38), (820, 1035, -.3, 42), (912, 1014, .1, 42)], GREEN)
tube([(908, 990, .1, 11), (937, 1005, .1, 13), (935, 1035, .1, 13), (912, 1048, .1, 13),
      (892, 1038, .1, 11), (893, 1020, .1, 9), (908, 1015, .05, 8)], WOOD)
tube([(262, 1285, -.8, 19), (252, 1305, -.8, 19), (290, 1322, -.8, 20), (500, 1357, -.8, 20),
      (700, 1383, -.8, 21), (790, 1383, -.8, 23), (838, 1348, -.8, 25), (840, 1295, -.8, 25),
      (810, 1263, -.8, 23), (770, 1263, -.8, 20), (750, 1290, -.8, 18), (765, 1308, -.8, 15),
      (786, 1303, -.8, 11)], WOOD)
tube([(700, 1318, .85, 17), (850, 1335, .85, 18), (950, 1332, .85, 20), (1000, 1290, .85, 21),
      (1002, 1232, .85, 21), (970, 1212, .85, 19), (940, 1225, .85, 16), (935, 1250, .85, 13),
      (952, 1262, .85, 10)], WOOD)
tube([(360, 1255, -.75, 17), (330, 1325, -.8, 17)], WOOD)
tube([(640, 1290, -.75, 18), (668, 1372, -.8, 18)], WOOD)
tube([(880, 1270, .6, 15), (905, 1330, .85, 15)], WOOD)

# ------------------------------------------------------------------ Babbo Natale
ball(628, 1000, 0, 135, 135, RED, rd=62)                                   # busto
ball(590, 1085, .05, 112, 95, RED, rd=60)
ball(590, 1165, 0, 75, 65, RED_D, rd=60)
tube([(478, 1078, -.35, 27), (545, 1100, -.55, 30), (640, 1110, -.55, 30), (720, 1095, -.3, 27)], WHITE)
tube([(493, 1030, -.3, 24), (585, 1056, -.64, 25), (690, 1042, -.66, 25), (772, 1005, -.3, 23)], BELT)
box(735, 1030, -.70, 56, 50, 20, GOLD, tilt=14, bevel=7)
box(735, 1030, -.83, 28, 24, 8, BELT, tilt=14, bevel=3)
tube([(712, 940, -.55, 17), (730, 985, -.68, 19), (738, 1035, -.62, 19)], WHITE)

ball(622, 852, -.15, 102, 100, SKIN, rd=88)                                # testa
ball(545, 838, -.45, 27, 34, SKIN, rd=20)
ball(548, 840, -.66, 12, 18, BLUSH, rd=6)
for x, y, rx, rz, d in ((656, 926, 102, 66, -.68), (600, 892, 46, 56, -.72), (688, 952, 58, 44, -.66),
                        (714, 894, 44, 54, -.70), (628, 946, 60, 40, -.70), (568, 850, 27, 45, -.45),
                        (735, 850, 22, 40, -.55), (672, 952, 45, 34, -.80)):
    ball(x, y, d, rx, rz, WHITE, rd=48)
ball(668, 874, -1.20, 30, 27, MOUTH, rd=12)
ball(668, 888, -1.29, 20, 11, TONGUE, rd=7)
tube([(662, 848, -1.30, 17), (632, 866, -1.33, 21), (598, 860, -1.18, 14), (580, 838, -1.05, 5)], WHITE)
tube([(668, 846, -1.30, 17), (694, 848, -1.31, 20), (716, 830, -1.18, 13), (720, 808, -1.05, 5)], WHITE)
ball(662, 824, -1.30, 26, 23, NOSE_S, rd=26)
ball(604, 830, -.99, 20, 11, BLUSH, rd=7, tilt=10)
ball(708, 808, -.93, 14, 10, BLUSH, rd=8, tilt=20)
tube([(594, 810, -1.10, 4), (611, 795, -1.15, 6.5), (630, 800, -1.14, 4)], DARK)
tube([(672, 792, -1.17, 4), (686, 779, -1.19, 6), (701, 787, -1.10, 4)], DARK)
tube([(590, 784, -1.02, 5), (608, 770, -1.11, 8), (628, 771, -1.07, 5)], WHITE)
tube([(664, 757, -1.05, 4), (678, 751, -1.07, 7.5), (692, 759, -.96, 4)], WHITE)
tube([(618, 736, .4, 70), (596, 722, .15, 64), (540, 735, -.2, 46), (490, 765, -.25, 30),
      (452, 780, -.3, 20)], RED)
ball(432, 772, -.35, 31, 30, WHITE, rd=30)
tube([(530, 792, -.45, 25), (548, 756, -.95, 29), (598, 724, -1.12, 31), (650, 710, -1.02, 30),
      (692, 724, -.55, 25)], WHITE)

tube([(560, 955, -.45, 48), (575, 1022, -.95, 42), (625, 1032, -1.15, 36)], RED)  # braccio redini
tube([(612, 1000, -1.15, 24), (620, 1048, -1.15, 24)], WHITE)
ball(662, 1024, -1.12, 44, 33, RED_D, rd=32, tilt=12)
ball(668, 998, -1.14, 20, 15, RED_D)

CLOSED = [o for o in scene.collection.objects if o.type == 'CURVE' and o.data.materials[0] == DARK]
before = set(scene.collection.objects)
IRIS = material('iride', '6e4326', .35, .4)
EYE = material('sclera', 'eee3da', .5, .2)
LID = material('ciglio', '6a3524', .6, .1)
for ex, ey in ((614, 803), (687, 788)):
    a = math.radians(12)                                  # la testa e' inclinata

    def p(dx, dy):
        return ex + dx * math.cos(a) + dy * math.sin(a), ey - dx * math.sin(a) + dy * math.cos(a)

    ball(*p(0, 1), -1.10, 14, 8.5, EYE, rd=8, tilt=12)        # occhio a mandorla
    ball(*p(1.5, 1), -1.16, 7.5, 7.5, IRIS, rd=5)
    ball(*p(1.5, 1), -1.20, 4, 4.3, DARK, rd=3)
    ball(*p(3.5, -1.5), -1.24, 1.8, 1.8, WHITE, rd=1.5)
    tube([(*p(-16, 1), -1.14, 2), (*p(-7, -7.5), -1.19, 3.6), (*p(5, -8.5), -1.20, 3.6), (*p(16, -1), -1.13, 2)], LID)
    tube([(*p(-11, 8), -1.11, 1.5), (*p(1, 10.5), -1.13, 2.4), (*p(12, 7), -1.10, 1.5)], SKIN)
OPEN = [o for o in scene.collection.objects if o not in before]
CLOSED += [o for o in scene.collection.objects if o.type == 'MESH' and o not in OPEN
           and o.data.materials and o.data.materials[0] == DARK]

arm = empty('braccio', V(728, 938, -.3))                                   # braccio che saluta
tube([(722, 945, -.3, 46), (765, 905, -.45, 40), (795, 845, -.5, 33)], RED, arm)
tube([(766, 812, -.5, 27), (792, 830, -.62, 29), (820, 844, -.5, 27)], WHITE, arm)
ball(815, 780, -.52, 40, 48, RED, arm, rd=28, tilt=-20)
tube([(800, 800, -.55, 19), (780, 778, -.55, 17), (776, 756, -.55, 16)], RED, arm)

# ------------------------------------------------------------------ renne


HIND_LEN = (50, 48, 40)                   # coscia, gamba, stinco
HOOF_LEN = 24
REAR = []                                 # zampe posteriori di ogni renna
HIP_SINK = (-.22, .06)                    # quanto l'anca (lontana, vicina) affonda nel corpo
DEPTH = [0.0]                             # profondita' della renna in lavorazione


def hind_points(hip, angles):
    """Anca, ginocchio, garretto e nodello dagli angoli (dalla verticale, avanti = positivo)."""
    pts = [hip]
    for length, angle in zip(HIND_LEN, angles):
        a = math.radians(angle)
        x, y, d = pts[-1]
        pts.append((x + length * math.sin(a), y + length * math.cos(a), d))
    x, y, d = pts[-1]
    a = math.radians(angles[-1])
    hx, hy, hd = hip
    pts[0] = (hx, hy - 6, hd + HIP_SINK[0 if hd > DEPTH[0] else 1])
    return pts, (x + HOOF_LEN * math.sin(a), y + HOOF_LEN * math.cos(a), d)


def hind_leg(root, hip, radii, mat):
    """Una sola zampa morbida, senza giunture separate: si piega come un arto vero."""
    pts, toe = hind_points(hip, (-14, -48, -20))
    skin = tube([(*p, r) for p, r in zip(pts, radii)], mat, root, caps=False)
    hoof = tube([(*pts[-1], 14), (*toe, 19)], HOOF, root, caps=False)
    caps = [ball(*p, r, r, m, root) for p, r, m in
            ((pts[0], radii[0], mat), (pts[-1], 14, HOOF), (toe, 19, HOOF))]
    thigh = ball(hip[0], hip[1], hip[2], radii[0] + 3, 47, mat, root, rd=radii[0] - 3)
    return skin, hoof, caps, thigh


def reindeer(i, ox, oy, d):
    root = empty('renna%d' % i, V(1150 + ox, 1220 + oy, d))
    head = empty('testa%d' % i, V(1220 + ox, 1100 + oy, d), root)

    def T(points, mat, parent, closed=False):
        return tube([(x + ox, y + oy, d + q, r) for x, y, q, r in points], mat, parent, closed)

    def B(x, y, q, rx, rz, mat, parent, rd=None, tilt=0):
        return ball(x + ox, y + oy, d + q, rx, rz, mat, parent, rd, tilt)

    B(1118, 1222, 0, 120, 70, FUR, root, rd=55, tilt=6)                    # corpo
    B(1195, 1222, 0, 68, 78, FUR, root, rd=55)
    B(1050, 1222, 0, 70, 66, FUR, root, rd=55)
    T([(1190, 1225, 0, 58), (1215, 1155, 0, 45), (1225, 1090, 0, 42)], FUR, root)
    B(1232, 1197, -.40, 30, 78, FUR_L, root, rd=22, tilt=14)
    B(1138, 1268, -.30, 48, 21, FUR_L, root, rd=35, tilt=5)
    T([(1040, 1182, 0, 27), (1020, 1148, 0, 22), (1008, 1122, 0, 8)], FUR_L, root)

    B(1232, 1045, -.05, 76, 68, FUR, head, rd=60)                          # testa
    B(1283, 1068, -.20, 52, 40, FUR, head, rd=45, tilt=10)
    B(1270, 1090, -.22, 42, 20, FUR_L, head, rd=36, tilt=6)
    for ex, ey, q, tilt in ((1140, 1017, -.05, -20), (1256, 966, .25, 55)):
        B(ex, ey, q, 40, 23, FUR, head, rd=18, tilt=tilt)
        B(ex + 2, ey + 2, q - .14, 26, 13, FUR_D, head, rd=8, tilt=tilt)
    for x0, y0 in ((1215, 1030), (1278, 1012)):                            # occhi chiusi
        T([(x0, y0 + 8, -.68, 3.5), (x0 + 14, y0 - 4, -.72, 6), (x0 + 30, y0 + 3, -.66, 3.5)], DARK, head)
    T([(1268, 1083, -.63, 3), (1284, 1094, -.66, 4), (1303, 1085, -.60, 3)], DARK, head)
    nose = material('naso%d' % i, '7a3a2a', .3, .5)
    B(1310, 1054, -.55, 19, 16, nose, head, rd=19, tilt=12)

    T([(1192, 995, .1, 15), (1150, 968, .1, 14), (1112, 940, .1, 13), (1090, 895, .1, 11)], ANTLER, head)
    T([(1135, 958, .1, 11), (1108, 965, .1, 10), (1085, 958, .1, 9)], ANTLER, head)
    T([(1112, 938, .1, 10), (1122, 918, .1, 10), (1128, 900, .1, 9)], ANTLER, head)
    T([(1228, 985, .15, 15), (1242, 940, .15, 13), (1228, 900, .15, 12), (1197, 860, .15, 11)], ANTLER, head)
    T([(1238, 932, .15, 11), (1253, 915, .15, 10), (1257, 892, .15, 9)], ANTLER, head)
    T([(1225, 896, .15, 10), (1208, 896, .15, 10), (1190, 886, .15, 9)], ANTLER, head)

    T([(1172, 1135, -.35, 17), (1210, 1172, -.62, 19), (1268, 1190, -.45, 18), (1258, 1162, .35, 16),
       (1215, 1130, .5, 15), (1178, 1117, .25, 15)], RED, root, closed=True)
    T([(1165, 1150, -.45, 13), (1126, 1190, -.62, 17), (1140, 1262, -.62, 17), (1185, 1292, -.3, 14),
       (1190, 1250, .55, 12), (1172, 1170, .5, 12)], RED_D, root, closed=True)

    rear = []
    DEPTH[0] = d
    for hip, radii, q, lag, mat in (((1066, 1232), (31, 19, 13.5, 12.5), .34, .7, FUR_D),
                                    ((1066, 1238), (35, 21, 15, 14), -.40, 0, FUR)):
        start = (hip[0] + ox, hip[1] + oy, d + q)
        rear.append((start, lag, hind_leg(root, start, radii, mat)))
    REAR.append(rear)
    legs = []
    for name, hip, lengths, radii, q, lag, mat in (
            ('al', (1196, 1240), (60, 58), (28, 18, 14), .34, .7, FUR_D),
            ('av', (1204, 1244), (60, 58), (31, 19, 15), -.42, 0, FUR)):
        hx, hy = hip
        joints, parent, y = [], root, hy
        for k, length in enumerate(lengths):
            j = empty('%s%d_%d' % (name, i, k), V(hx + ox, y + oy, d + q), parent)
            T([(hx, y, q, radii[k]), (hx, y + length, q, radii[k + 1])], mat, j)
            joints.append(j)
            parent, y = j, y + length
        T([(hx, y, q, 17), (hx + 2, y + 24, q, 20)], HOOF, parent)
        legs.append((joints, lag))
    return root, head, legs, nose


DEER = [reindeer(0, 0, 0, -.35), reindeer(1, 222, -72, .65), reindeer(2, 446, -147, 1.65)]

# ------------------------------------------------------------------ redini
RED_REIN = material('redini', 'b8262b', .45)
# ogni punto: (x, y, d, renna che lo trascina o None)
REINS = [
    [(725, 1032, -1.45, None), (850, 1125, -1.3, None), (1000, 1180, -1.1, None), (1165, 1168, -1.05, 0)],
    [(838, 1007, -.9, None), (960, 1090, -.8, None), (1090, 1135, -.5, None), (1180, 1140, -.2, 0)],
    [(1262, 1137, -.6, 0), (1345, 1128, -.1, None), (1420, 1092, .2, 1)],
    [(1490, 1068, .4, 1), (1560, 1050, .9, None), (1630, 1014, 1.2, 2)],
]
reins = [tube([(x, y, d, 7) for x, y, d, _ in pts], RED_REIN, caps=False) for pts in REINS]

# ------------------------------------------------------------------ luci e camera
cam = bpy.data.cameras.new('camera')
cam.type = 'ORTHO'
cam.ortho_scale = (CROP[2] - CROP[0]) / 100
cam_o = bpy.data.objects.new('camera', cam)
link(cam_o)
cam_o.location = V((CROP[0] + CROP[2]) / 2, (CROP[1] + CROP[3]) / 2, -40)
cam_o.rotation_euler = (math.radians(90), 0, 0)
scene.camera = cam_o

for name, energy, direction, angle, shadow in (('chiave', 2.9, (.35, .72, -.6), 35, True),
                                              ('riempimento', .7, (-.7, .65, -.15), 60, False),
                                              ('contorno', 1.6, (-.3, -.35, -.85), 20, False)):
    sun = bpy.data.lights.new(name, 'SUN')
    sun.energy, sun.angle, sun.use_shadow = energy, math.radians(angle), shadow
    sun.use_contact_shadow = shadow
    o = bpy.data.objects.new(name, sun)
    link(o)
    o.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()

world = bpy.data.worlds.new('cielo')
scene.world = world
world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
bg.inputs['Color'].default_value = (.82, .84, .92, 1)
bg.inputs['Strength'].default_value = .5

scene.render.engine = 'BLENDER_EEVEE'
ee = scene.eevee
ee.taa_render_samples = 24
ee.use_gtao, ee.gtao_distance, ee.gtao_factor = True, .9, 1.3
ee.use_soft_shadows = True
ee.shadow_cube_size = ee.shadow_cascade_size = '2048'
scene.view_settings.view_transform = 'Standard'
scene.render.resolution_x, scene.render.resolution_y = SIZE
scene.render.film_transparent = True
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.frame_start, scene.frame_end, scene.render.fps = 0, N - 1, 25

# ------------------------------------------------------------------ animazione


def key(o, f, loc=None, rot=None):
    if loc is not None:
        o.location = loc
        o.keyframe_insert('location', frame=f)
    if rot is not None:
        o.rotation_euler.y = rot
        o.keyframe_insert('rotation_euler', frame=f)


# galoppo in otto pose: angoli dalla verticale, positivo = in avanti
FORE = ((58, 66), (34, 24), (4, -4), (-30, -34), (-24, -86), (8, -98), (38, -80), (56, 10))
HIND = ((-38, -68, -52), (-20, -66, -38), (8, -46, -12), (32, -14, 16),
        (34, -8, 14), (18, -28, 0), (-8, -46, -20), (-30, -60, -42))


def pose(keys, phase):
    n = len(keys)
    i, t = int(phase) % n, phase % 1
    p0, p1, p2, p3 = (keys[(i + k - 1) % n] for k in range(4))
    return [.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
            for a, b, c, d in zip(p0, p1, p2, p3)]


def glow_at(f, i):
    return .5 + .5 * math.sin(math.tau * 2 * f / N - i * math.tau / 3)


def color_at(f, i):
    return (f % N // 15 + i) % len(NOSE_COLORS)          # cambia ogni 0,6 secondi


base = {o: o.location.copy() for r, h, legs, n in DEER for o in (r, h)}
noses = []
for f in range(N + 1):
    t = f / N
    key(arm, f, rot=math.radians(-4 + 17 * math.sin(math.tau * 3 * t)))
    closed = 44 <= f <= 47                       # battito di ciglia
    for group, hidden in ((OPEN, closed), (CLOSED, not closed)):
        for o in group:
            o.hide_render = o.hide_viewport = hidden
            o.keyframe_insert('hide_render', frame=f)
            o.keyframe_insert('hide_viewport', frame=f)
    move = []
    for i, (root, head, legs, nose) in enumerate(DEER):
        phase = (24 * t + i * .9) % 8            # tre falcate per ciclo
        turn = math.tau * phase / 8
        bob = Vector((0, 0, .13 * math.cos(turn) - .04 * math.cos(2 * turn)))
        pitch = -6 * math.sin(turn)
        move.append(bob)
        key(root, f, loc=base[root] + bob, rot=math.radians(pitch))
        key(head, f, rot=math.radians(4 * math.sin(turn + .9) - pitch * .5))
        for joints, lag in legs:
            above = pitch                        # rotazione gia' ereditata
            for joint, angle in zip(joints, pose(FORE, phase + lag)):
                key(joint, f, rot=math.radians(-angle - above))
                above = -angle
        origin = Vector(root['w'])
        DEPTH[0] = root['w'][1]
        for hip, lag, (skin, hoof, caps, thigh) in REAR[i]:
            # il corpo beccheggia: lo si compensa per tenere giusti gli angoli a terra
            pts, toe = hind_points(hip, [a + pitch for a in pose(HIND, phase + lag)])
            for obj, line in ((skin, pts), (hoof, [pts[-1], toe])):
                for bp, xyd in zip(obj.data.splines[0].bezier_points, line):
                    bp.co = V(*xyd)
                    bp.handle_left_type = bp.handle_right_type = 'AUTO'
                for bp in obj.data.splines[0].bezier_points:
                    for attr in ('co', 'handle_left', 'handle_right'):
                        bp.keyframe_insert(attr, frame=f)
            for cap, xyd in zip(caps, (pts[0], pts[-1], toe)):
                key(cap, f, loc=V(*xyd) - origin)
            # centrata poco sotto l'anca, lungo il primo osso
            (x0, y0, d0), (x1, y1, d1) = pts[0], pts[1]
            swing = math.atan2(x1 - x0, y1 - y0)
            key(thigh, f, loc=V(x0 + 18 * math.sin(swing), y0 + 18 * math.cos(swing), d1) - origin, rot=-swing)
        bsdf = next(n for n in nose.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        color = (*NOSE_COLORS[color_at(f, i)], 1)
        for socket, value in (('Base Color', color), ('Emission', color),
                              ('Emission Strength', .45 + 1.1 * glow_at(f, i))):
            bsdf.inputs[socket].default_value = value
            bsdf.inputs[socket].keyframe_insert('default_value', frame=f)
    for obj, pts in zip(reins, REINS):
        for p, (x, y, d, who) in zip(obj.data.splines[0].bezier_points, pts):
            p.co = V(x, y, d) + (move[who] if who is not None else Vector())
            p.handle_left_type = p.handle_right_type = 'AUTO'
            for attr in ('co', 'handle_left', 'handle_right'):
                p.keyframe_insert(attr, frame=f)

# posizione dei nasi in pixel del fotogramma, per l'alone disegnato sul desktop
scale = SIZE[0] / (CROP[2] - CROP[0])
for f in range(N):
    scene.frame_set(f)
    row = []
    for i, (root, head, legs, nose) in enumerate(DEER):
        o = next(c for c in head.children if nose.name in [m.name for m in c.data.materials])
        p = o.matrix_world.translation
        glow = glow_at(f, i)
        row.append([round((p.x * 100 + 960 - CROP[0]) * scale, 1),
                    round((960 - p.z * 100 - CROP[1]) * scale, 1), round(glow, 3), color_at(f, i)])
    noses.append(row)

os.makedirs(OUT, exist_ok=True)
json.dump({'colori': NOSE_COLORS, 'nasi': noses, 'coda': [(215 - CROP[0]) * scale, (1270 - CROP[1]) * scale],
           'fps': 25}, open(os.path.join(OUT, 'dati.json'), 'w'))

if TEST is not None:
    scene.render.resolution_x, scene.render.resolution_y = SIZE[0] * 2, SIZE[1] * 2
    scene.frame_set(TEST)
    scene.render.filepath = os.path.join(OUT, 'prova.png')
    bpy.ops.render.render(write_still=True)
else:
    scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'babbo3d.blend'))
    scene.render.filepath = os.path.join(OUT, 'f')
    bpy.ops.render.render(animation=True)
