"""Rafiq retro TV body: makes every STL and checks the fit.

    pip install manifold3d numpy
    python build.py

All sizes in mm. "Body frame": x = width (right as you face the screen), y = height,
z = depth (z = 0 is the cabinet front, the back is negative). The whole body is then leaned back by LEAN.
"""
import math, os, struct, sys
import numpy as np
from manifold3d import Manifold as M, CrossSection as CS, Mesh, OpType

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------- sizes to check against the real parts (same values as 3d/pebble/build.py) ----------
SPK, SPK_D, SPK_HOLES = 53.0, 25.0, 43.0                   # speaker frame, depth, screw spacing
SCR_W, SCR_H = 75.0, 53.0                                  # screen board, landscape (measured; 87 with its pins)
LCD_W, LCD_H, LCD_T = 69.2, 50.0, 4.4                      # glass block and its height above the board. Typical 2.8 in, NOT measured
LIT_W, LIT_H = 57.6, 43.2                                  # lit area of a 2.8 in screen. NOT measured
MIC_D = 14.0                                               # size of the pocket; the mic measured 12 x 11, so it is loose on purpose
HOLD_L, HOLD_H, HOLD_W = 78.5, 21.5, 22.3                  # 18650 holder
CHG_W, CHG_L = 18.6, 23.6                                  # charger board
TOG_HOLE, TOG_L, TOG_W, TOG_H = 6.3, 13.2, 12.7, 10.0      # toggle switch (6 pins, 3 positions): hole for its M6 thread, body length, width, height
SEAT_D, SEAT_T, SEAT_WALL = 23.0, 1.2, 1.4                 # round seat for the switch disc and the knob: size, depth, wall left behind it
POT_HOLE, POT_D, POT_H, POT_TAB = 7.3, 17.0, 9.2, 7.8      # volume pot, 16 mm type WH148 (maker's drawing): hole for its M7 thread, body, depth, tab to centre
POT_THREAD, POT_SHAFT, POT_BORE = 6.2, 15.0, 6.2           # thread and shaft length from the mounting face; hole in the knob for the 6.0 shaft
USB_W, USB_H, USB_PLAY = 8.94, 3.16, 1.0                   # metal shell of a USB-C port, and the gap left on each side of it
ESP_UNDER = 22.0                                           # deck top to ESP32 board underside: room for its pins and the jumper plugs hanging on them
ESP_W, ESP_L = 26.0, 51.0                                  # ESP32 board (measured with a caliper)
ESP_HX, ESP_HZ, ESP_HD = 23.0, 48.0, 2.4                   # its 4 mounting holes: across, along, diameter. ESTIMATED FROM A PHOTO, measure them
AMP_W, AMP_L = 18.0, 17.0                                  # MAX98357A board, pins to terminal edge. From a photo, NOT measured
PORT_WALL, PORT_OUT = 1.2, 1.0                             # back wall around the ports; how far a port sticks out past its board
BED = 180.0                                                # printer bed to fit

# ---------- body ----------
LEAN = 15.0                                                # degrees the screen looks up
D = 135.0                                                  # total depth
WALL, FRONT = 2.0, 4.5                                     # shell, front wall
SHOULDER, GAP = 2.0, 0.25                                  # shadow line at the joint, play in the joint
PIL3, PIL2 = 2.5, 1.7                                      # pilot holes for self-tapping M3 / M2
FRAME_W, FRAME_H = 94.0, 90.0                              # visible screen frame
GL = -7.0                                                  # front of the screen glass
COVER_W, COVER_H, COVER_T = 102.0, 68.0, 2.6
OPEN_W, OPEN_H = 84.0, 58.0                                # opening the chassis slides through

# bolt: joint screws, x on top, x underneath, block length, distance behind the joint
# W, H: cabinet; F: depth of the full-size part; RW, RH, RY: size and lowest point of the back face
LAYOUTS = {
    'B_cube': dict(W=122, H=108, F=102, RW=112, RH=78, RY=18, frame=(0, 54), panel=None,
                   spk=None, knobs=[], stand=(86, -8, -132, 32, (-27, -82)), bolt=(41, 41, 8.6, 5)),
}
SIDE_SPK = (54.0, -63.0)                                   # layout B: speaker in the left wall (y, z)
SIDE_KNOBS = [(72.0, -38.0), (42.0, -38.0)]                # layout B: knobs in the right wall (y, z)

# ---------- helpers ----------
def box(x0, x1, y0, y1, z0, z1): return M.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))
def cyl(x, y, z0, z1, d, d2=None, n=64): return M.cylinder(z1 - z0, d / 2, (d2 or d) / 2, n).translate((x, y, z0))
def ycyl(x, z, y0, y1, d, d2=None, n=48): return M.cylinder(y1 - y0, d / 2, (d2 or d) / 2, n).rotate((-90, 0, 0)).translate((x, y0, z))
def add(*ms): return M.batch_boolean(list(ms), OpType.Add)
def outline(hw, hh, r, bx=0.0, by=0.0, by0=None, n=14, m=12):
    """Rounded rectangle with sides that bulge by bx / by (by0: the bottom side on its own)."""
    by0 = by if by0 is None else by0
    r = max(min(r, hw - .01, hh - .01), .05)
    p = []
    for cx, cy, a in ((hw - r, hh - r, 0), (-hw + r, hh - r, 90), (-hw + r, -hh + r, 180), (hw - r, -hh + r, 270)):
        for i in range(n + 1):
            t = math.radians(a + 90 * i / n)
            p.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        nx = {0: (-hw + r, hh), 90: (-hw, -hh + r), 180: (hw - r, -hh), 270: (hw, hh - r)}[a]
        s = p[-1]
        p += [(s[0] + (nx[0] - s[0]) * i / m, s[1] + (nx[1] - s[1]) * i / m) for i in range(1, m)]
    out = []
    for x, y in p:
        kx, ky = max(0, 1 - (y / hh) ** 2), max(0, 1 - (x / hw) ** 2)
        out.append((x + math.copysign(bx * kx, x) * min(1, abs(x) / (hw - r + .01)), y + math.copysign((by if y > 0 else by0) * ky, y) * min(1, abs(y) / (hh - r + .01))))
    return out
def loft(secs):
    """Solid through a list of (z, cx, cy, points), front (high z) to back."""
    n = len(secs[0][3]); v = []; f = []
    for z, cx, cy, p in secs: v += [(x + cx, y + cy, z) for x, y in p]
    for i in range(len(secs) - 1):
        a, b = i * n, (i + 1) * n
        for j in range(n):
            k = (j + 1) % n
            f += [(a + j, b + k, a + k), (a + j, b + j, b + k)]
    v += [(secs[0][1], secs[0][2], secs[0][0]), (secs[-1][1], secs[-1][2], secs[-1][0])]
    c0, c1 = len(v) - 2, len(v) - 1; e = (len(secs) - 1) * n
    for j in range(n):
        k = (j + 1) % n
        f += [(c0, j, k), (c1, e + k, e + j)]
    m = M(Mesh(np.array(v, np.float32), np.array(f, np.uint32)))
    assert not m.is_empty() and m.volume() > 0, (m.status(), m.volume())
    return m
def plate(cx, cy, w, h, r, z0, z1, bx=0, by=0):
    p = outline(w / 2, h / 2, r, bx, by)
    return loft([(z1, cx, cy, p), (z0, cx, cy, p)])
def slot(x, y, w, h, z0, z1): return plate(x, y, w, h, h / 2 - .02, z0, z1)
def lean(m): return m.rotate((-LEAN, 0, 0))

BULGE = 1.6                                                # soft swell of the cabinet sides and top

class TV:
    def __init__(s, name):
        s.name = name
        for k, v in LAYOUTS[name].items(): setattr(s, k, v)
        s.cy = s.RY + s.RH / 2                             # middle of the back cover
        s.cab = s.cab_solid(0, 0, -s.F)
        s.rear = s.rear_solid(SHOULDER, -s.F, -D)

    # ----- shapes -----
    def cab_solid(s, w, z1, z0):
        ws = []
        for z in [0, -.4, -1, -2, -3, -4.5, -6, -s.F]:
            e = 4 * (1 - math.sqrt(max(0, 1 - ((6 + max(z, -6)) / 6) ** 2)))
            ws.append((z, e))
        secs = []
        zs = sorted({min(z1, max(z0, z)) for z, _ in ws} | {z1, z0}, reverse=True)
        for z in zs:
            e = np.interp(-z, [-q for q, _ in ws], [e for _, e in ws]) if w == 0 else 0
            i = max(w, e)
            secs.append((z, 0, s.H / 2, outline(s.W / 2 - i, s.H / 2 - i, 16 - min(i, 12), BULGE, BULGE, 0)))
        return loft(secs)
    def rear_sec(s, z, w):
        t = min(1, max(0, (-z - s.F) / (D - s.F)))
        k = t ** 1.35
        hw = (s.W / 2 - SHOULDER) * (1 - k) + s.RW / 2 * k
        top = (s.H - SHOULDER) * (1 - k) + (s.RY + s.RH) * k
        bot = SHOULDER * (1 - k) + s.RY * k
        e = max(0, 5 + (-z - D)) / 5                       # rounded back edge
        e = 3.5 * (1 - math.sqrt(max(0, 1 - e * e)))
        i = w + (e if w == 0 else 0)
        b = BULGE * (1 - k)
        return (z, 0, (top + bot) / 2, outline(hw - i, (top - bot) / 2 - i, 15 - min(i, 11), b, b, 0))
    def rear_solid(s, _, z1, z0):
        zs = list(np.linspace(z1, z0 + 5, 24)) + [z0 + 3.6, z0 + 2.4, z0 + 1.4, z0 + .7, z0 + .25, z0]
        return loft([s.rear_sec(z, 0) for z in zs])

    # ----- printed parts -----
    def cabinet(s):
        F = s.F
        m = s.cab - s.cab_solid(WALL, -FRONT, -F - 1).trim_by_plane((0, 0, -1), FRONT)
        i1, i2 = SHOULDER + WALL + GAP, SHOULDER + WALL + GAP + 1.8
        def ring(a, b, z1, z0): return s.cab_solid(a, z1, z0) if b is None else s.cab_solid(a, z1, z0) - s.cab_solid(b, z1 + 1, z0 - 1)
        ext = lambda i, z1, z0: loft([(z, 0, s.H / 2, outline(s.W / 2 - i, s.H / 2 - i, 16 - i, BULGE, BULGE, 0)) for z in (z1, z0)])
        ledge = ext(WALL - .2, -F + 9, -F) - loft([(z, 0, s.H / 2, outline(s.W / 2 - i, s.H / 2 - i, 16 - i, BULGE, BULGE, 0))
                                                  for z, i in ((-F + 9.1, WALL - .1), (-F + 4, i2), (-F - .1, i2))])
        tongue = ext(i1, -F + 1, -F - 4) - ext(i2, -F + 2, -F - 5)
        parts = [m, ledge, tongue]
        zs = np.linspace(-F, -F - s.bolt[2], 8)                   # blocks that the joint screws bite into, following the rear housing's inside
        inner = loft([s.rear_sec(z, WALL + .45) for z in zs])
        bl = s.bolt[2]
        for sx in (-1, 1):
            for y0, y1 in ((0, 16), (s.H - 16, s.H)):
                x = sx * s.bolt[y0 == 0]
                near = M.batch_hull([box(x - 5, x + 5, y0, y1, -F - bl, -F), box(x - 5, x + 5, *((y0, y1 - 7) if y0 == 0 else (y0 + 7, y1)), -F - 1, -F + 10)])
                parts.append(near ^ add(inner, ext(WALL - .2, -F + 12, -F)))
        sx, zs = s.stand[3], s.stand[4]
        for x in (-sx, sx):                                # screw bosses for the stand
            for z in zs: parts.append(M.batch_hull([ycyl(x, z, .5, 8, 8), ycyl(x, z + 5, .5, 2.8, 8)]) ^ s.cab)
        if not s.panel:                                    # layout B: thick speaker seat on the left wall
            y, z = SIDE_SPK; w = s.W / 2
            parts.append(M.batch_hull([box(-w - 1, -w + 7, y - 28, y + 28, z - 28, z + 28), box(-w - 1, -w + 2.9, y - 28, y + 28, z - 28, z + 35)]) ^ s.cab)
        if not s.panel:                                    # the walls are thin: thicken them behind the switch and pot seats
            for y, z in SIDE_KNOBS: parts.append(cyl(0, 0, -SEAT_T - SEAT_WALL - .0, -.5, SEAT_D + 4, n=96).rotate((0, 90, 0)).translate((s.W / 2 + s.side_bulge(y), y, z)) ^ s.cab)
        m = add(*parts)
        fx, fy = s.frame
        m -= plate(fx, fy, FRAME_W + .6, FRAME_H + .6, 20, -20, 9)
        for x, y in s.frame_screws(): m -= cyl(x, y, -20, -1.1, PIL3, n=24)
        if s.panel:
            px, py, pw, ph = s.panel
            m -= plate(px, py, pw + .6, ph + .6, 14, -20, 9)
            for x, y in s.panel_screws(): m -= cyl(x, y, -20, -1.1, PIL3, n=24)
        else:
            m -= s.side_grille()
            m = m - s.knob_at(s.knob_cut(), 1) - s.knob_at(s.pot_cut(SIDE_KNOBS[1][0]), 0)
        for a in (-1, 1): m -= ycyl(a * s.bolt[1], -F - s.bolt[3], 4, 15, PIL3, n=24) + ycyl(a * s.bolt[0], -F - s.bolt[3], s.H - 15, s.H - 4, PIL3, n=24)
        for x in (-sx, sx):
            for z in zs: m -= ycyl(x, z, -1, 7, PIL3, n=24)
        return m
    def side_bulge(s, y): return BULGE * max(0, 1 - ((y - s.H / 2) / (s.H / 2)) ** 2)
    def side_grille(s):
        y0, z0 = SIDE_SPK; w = s.W / 2 + BULGE
        c = [cyl(0, 0, -7.2 - BULGE, -2.6 - BULGE, 50, n=96).rotate((0, -90, 0)).translate((-w, y0, z0))]
        for i in range(-6, 7):
            y = i * 4.0
            h = math.sqrt(max(0, 23.5 ** 2 - y * y))
            b = s.side_bulge(y0 + y)
            c.append(box(-s.W / 2 - b - 1, -s.W / 2 - b + .9, y0 + y - .9, y0 + y + .9, z0 - 30, z0 + 30))
            c.append(box(-w - 1, -w + 5, y0 + y - .9, y0 + y + .9, z0 - h, z0 + h))
        for a in (-1, 1):
            for b in (-1, 1): c.append(M.batch_hull([cyl(0, 0, -20, -1.5 - BULGE, PIL3, n=24).rotate((0, -90, 0)).translate((-w, y0 + a * (SPK_HOLES / 2 + d), z0 + b * (SPK_HOLES / 2 + d))) for d in (-1, 1)]))
        return add(*c)
    def knob_cut(s):
        """Round seat with a 6 mm hole, around the origin, front at z = 0. Takes the toggle switch or the printed knob."""
        return add(cyl(0, 0, -SEAT_T, 3, SEAT_D + .6, n=96), cyl(0, 0, -9, 3, TOG_HOLE), cyl(0, 0, -30, -SEAT_T - SEAT_WALL, 19.6, n=96))
    def pot_cut(s, y0):
        """Layout B: seat for the volume pot (body behind the wall, pins down) and the volume dots around it."""
        z = -SEAT_T - SEAT_WALL
        c = [cyl(0, 0, -SEAT_T, 3, SEAT_D + .6, n=96), cyl(0, 0, -9, 3, POT_HOLE), cyl(-POT_TAB, 0, -9, 0, 3.2, n=24), cyl(0, 0, -30, z, 19.6, n=96), box(-8.5, 8.5, -24, 0, -30, z)]
        for i in range(11):                                # small = quiet, big = loud; the pot turns 300 degrees
            a = math.radians(-150 + 30 * i); x, y = 15 * math.sin(a), 15 * math.cos(a)
            c.append(cyl(x, y, s.side_bulge(y0 + y) - s.side_bulge(y0) - .6, 3, .9 + .15 * i, n=24))
        return add(*c)
    def frame_screws(s): return [(s.frame[0] + a * 45, s.frame[1] + b * 43) for a in (-1, 1) for b in (-1, 1)]
    def panel_screws(s):
        px, py, pw, ph = s.panel
        return [(px + a * (pw / 2 - 1.5), py + b * (ph / 2 - 1.5)) for a in (-1, 1) for b in (-1, 1)]

    def control_panel(s):
        px, py, pw, ph = s.panel; kx, ky = s.spk
        m = add(plate(px, py, pw, ph, 14, GL, .6), plate(px, py, pw - 1.8, ph - 1.8, 13, 0, 1.5),
                plate(px, py, pw + 5, ph + 5, 7, GL, -FRONT - .05))
        m -= cyl(kx, ky, GL - 1, -1.3, 50, n=96)
        for i in range(-6, 7):
            y = i * 4.0; h = math.sqrt(max(0, 23.5 ** 2 - y * y))
            x0, x1 = (px - pw / 2 + 4, px + pw / 2 - 4) if ph > pw else (px - pw / 2 + 4, kx + 25)
            m -= slot((x0 + x1) / 2, ky + y, x1 - x0, 1.8, .5, 9)
            m -= box(kx - h, kx + h, ky + y - .9, ky + y + .9, -3, 2)
        for a in (-1, 1):
            for b in (-1, 1): m -= cyl(kx + a * SPK_HOLES / 2, ky + b * SPK_HOLES / 2, GL - 1, -.6, PIL3, n=24)
        for x, y in s.knobs: m -= s.knob_cut().translate((x, y, 1.5))
        for x, y in s.panel_screws(): m -= cyl(x, y, -20, 0 - FRONT + .5, 3.4, n=24)
        return m

    def speaker_box(s):
        """Open side at z = GL, cut short for layout B. Same local shape for every layout (centre at the origin)."""
        d = 41.0 if s.panel else 32.5
        i, o = 55.2 / 2, 59.4 / 2
        m = plate(0, 0, 2 * o, 2 * o, 5, -d, 0) - plate(0, 0, 2 * i, 2 * i, .4, -d + 2.4, 1)
        c = SPK_HOLES / 2
        for a in (-1, 1):
            for b in (-1, 1):
                t = add(cyl(a * c, b * c, -d, -1.6, 9.2), box(*sorted((a * c, a * (i + 1))), *sorted((b * c, b * (i + 1))), -d + .5, -1.6))
                m = m + (t ^ plate(0, 0, 2 * o, 2 * o, 5, -d, 0))
        for a in (-1, 1):
            for b in (-1, 1): m = m - M.batch_hull([cyl(a * (c + q), b * (c + q), -d - 1, -4.6, 6.6) for q in (-1, 1)]) - M.batch_hull([cyl(a * (c + q), b * (c + q), -9, 1, 3.4, n=24) for q in (-1, 1)])
        return m - cyl(0, -12, -d - 1, -d + 5, 4, n=24)    # wires: seal with hot glue
    def at_speaker(s, m):
        """Move something built around the speaker (seat at z = 0, front is +z) to its place."""
        if s.panel: return m.translate((s.spk[0], s.spk[1], GL))
        y, z = SIDE_SPK
        return m.rotate((0, -90, 0)).translate((-s.W / 2 + 7, y, z))

    def rear_housing(s):
        F, zb = s.F, -D + 5.5
        zs = list(np.linspace(-F + .01, -D + 24, 18))
        full = [s.rear_sec(z, WALL) for z in zs]
        op = outline(OPEN_W / 2, OPEN_H / 2, 7)
        last = full[-1]
        def mix(t): return [((1 - t) * a[0] + t * b[0], (1 - t) * (a[1] + last[2] - s.cy) + t * b[1]) for a, b in zip(s.rear_sec(-D + 24 - 18.5 * t, WALL)[3], op)]
        # the last part funnels to the opening so the back wall prints without support
        cav = loft(full + [(-D + 24 - 18.5 * t, 0, s.cy, mix(t)) for t in (.25, .5, .75, 1)])
        m = s.rear - cav
        g = SHOULDER + WALL - .02                          # room for the cabinet's tongue
        m -= loft([(z, 0, s.H / 2, outline(s.W / 2 - g, s.H / 2 - g, 16 - g, BULGE, BULGE, 0)) for z in (-F + .5, -F - 4.4)])
        m -= plate(0, s.cy, OPEN_W, OPEN_H, 7, -D - 1, zb + 1)
        m -= plate(0, s.cy, COVER_W, COVER_H, 8, -D - 1, -D + COVER_T)
        for x, y in s.cover_screws(): m -= cyl(x, y, -D, -D + 9.5, PIL3, n=24)
        for a in (-1, 1):                                  # small flush screws into the cabinet's blocks, two on top, two underneath
            z = -F - s.bolt[3]; q = s.rear_sec(z, 0)
            x = a * s.bolt[0]; hi = q[2] + max(p[1] for p in q[3] if abs(p[0] - x) < 6)
            m = m - ycyl(x, z, s.H / 2, 300, 3.4, n=24) - ycyl(x, z, hi - 2.1, hi - .2, 3.2, 6.6) - ycyl(x, z, hi - .21, 300, 6.6)
            x = a * s.bolt[1]; lo = q[2] + min(p[1] for p in q[3])
            m = m - ycyl(x, z, -50, s.H / 2, 3.4, n=24) - ycyl(x, z, lo + .2, lo + 2.1, 6.6, 3.2) - ycyl(x, z, -50, lo + .21, 6.6)
        return m
    def cover_screws(s): return [(a * 46.5, s.cy + b * 24) for a in (-1, 1) for b in (-1, 1)]

    def stand_part(s):
        w, z1, z0, sx, zs = s.stand
        h = s.lift()
        foot = M.extrude(CS([outline(w / 2, (z1 - z0) / 2, 16, 0, 0)]), 80).rotate((-90, 0, 0)).translate((0, 0, (z0 + z1) / 2))
        foot = foot - M.batch_hull([ycyl(0, 0, -5, -4, 1)])
        up = lambda m, g: M.batch_hull([lean(m).translate((0, h - g, 0)), lean(m).translate((0, h + 200, 0))])
        m = foot - up(s.cab, 0) - up(s.rear, .8)
        floor = lean(box(-200, 200, -200, 0, -300, 100)).translate((0, h, 0)) + box(-200, 200, -5, 5, -300, 100)
        m ^= floor
        for x in (-sx, sx):
            for z in zs:
                t = add(ycyl(x, z, -60, 1, 3.4, n=24), ycyl(x, z, -60, -4, 7))
                m -= lean(t).translate((0, h, 0))
        for x in (-w / 2 + 14, w / 2 - 14):
            for z in (z1 - 14, z0 + 14): m -= ycyl(x, z, -1, 1, 10.5)
        return m
    def lift(s):
        """Height that leaves 4 mm of stand under the lowest point of the leaned body."""
        return 4.8 - min(lean(m).bounding_box()[1] for m in (s.cab, s.rear))

def screen_frame():
    """Same part for every layout, centred on the picture."""
    steps = 10
    secs = []
    for i in range(steps + 1):                             # curved funnel, like the mask around a picture tube
        t = i / steps; z = 3.01 - t * 9.0
        k = t ** .8
        secs.append((z, 0, 0, outline(40.5 * (1 - k) + (LIT_W / 2 + 1) * k, 33.0 * (1 - k) + (LIT_H / 2 + 1) * k, 12 * (1 - k) + 6 * k, 1.5, 1.2)))
    secs.append((GL - 1, 0, 0, secs[-1][3]))
    m = add(plate(0, 0, FRAME_W, FRAME_H, 20, GL, 1.6), plate(0, 0, FRAME_W - 2.4, FRAME_H - 2.4, 18.8, 1.5, 2.4), plate(0, 0, FRAME_W - 4, FRAME_H - 4, 18, 2.3, 3),
            plate(0, 0, 98, 94, 6, GL, -FRONT - .05))
    m -= loft(secs)
    posts = add(*[cyl(x, y, GL - LCD_T - 1.6, GL + .5, 5.5) for x, y in CLAMPS])
    m += posts
    for x, y in CLAMPS: m -= cyl(x, y, -30, -2.5, PIL2, n=20)
    for a in (-1, 1):
        for b in (-1, 1): m -= cyl(a * 45, b * 43, -30, -FRONT + .5, 3.4, n=24)
    m -= cyl(0, MIC_Y, -30, -2, MIC_D + .6) - (cyl(0, MIC_Y, -2.9, 0, 6.6) - cyl(0, MIC_Y, -3, 0, 4.6))
    m -= cyl(0, MIC_Y, -3, 9, 2.2, n=24)
    for x in (-11.5, 11.5): m -= cyl(x, MIC_Y, -30, -1.5, PIL2, n=20)
    return m
BRD_X, LCD_X = 0.0, 0.0                                    # slide the screen sideways until the lit area is centred, then tighten
CLAMPS = [(a * 25.0, b * (SCR_H / 2 + 3.5)) for a in (-1, 1) for b in (-1, 1)]
def screen_clamp(x, y):
    """Tab that presses one edge of the screen board onto its post."""
    sy = 1 if y > 0 else -1
    z = GL - LCD_T - 1.6
    y0, y1 = sorted((sy * (SCR_H / 2 - 2.5), y + sy * 3))
    return box(x - 3.5, x + 3.5, y0, y1, z - 2, z) - cyl(x, y, z - 5, z + 1, 2.4, n=20)
MIC_Y = 37.5

def mic_clip():
    m = plate(0, MIC_Y, 29, 5.2, 2.4, GL - 3, GL - .05)
    m += box(-6.6, 6.6, MIC_Y - 2.6, MIC_Y + 2.6, GL - 1, -4.75)
    m -= box(-5.4, 5.4, MIC_Y - 5, MIC_Y + 5, GL - 1.4, 0)
    for x in (-11.5, 11.5): m -= cyl(x, MIC_Y, -20, 0, 2.3, n=24)
    return m

# ---------- chassis, built around the middle of the back cover (y = 0) ----------
ESP_X, CHG_X = 20.8, 19.6
DECK0, DECK1 = -5.0, -2.0                                  # underside and top of the deck
ZI = -D + COVER_T                                          # inner face of the cover
ESP_Z0 = -D + PORT_WALL + .2                               # USB end of the ESP32, just behind the thin wall, so the port fills its opening
BAT_X0, BAT_Z0 = -16.3, ZI + 1.2
CHG_B = DECK0 - 8.1                                        # underside of the charger board
CHG_Z0 = -D + PORT_WALL + .2
ESP_Y = DECK1 + ESP_UNDER                                  # underside of the ESP32 board
USB_Y, CHG_Y = ESP_Y + 1.6 + USB_H / 2, CHG_B + 1.6 + USB_H / 2
AMP_XT, AMP_ZC = -13.5, -115.0                             # amplifier: edge by its screw terminal (terminal points left, to the speaker), middle along the back
ESP_HOLES = [(ESP_X + a * ESP_HX / 2, ESP_Z0 + 1.5 + b * ESP_HZ) for a in (-1, 1) for b in (0, 1)]
AMP_POSTS = [(AMP_XT + AMP_L / 2, AMP_ZC + a * (AMP_W / 2 + 3.5)) for a in (-1, 1)]   # beside the board, for the clamp bar
def post(x, z, y0, y1, d):
    """Round standoff along y; the chassis prints on its back, so it stands upright."""
    return ycyl(x, z, y0, y1, d)
def port(x, y, z0, z1, play=USB_PLAY): return slot(x, y, USB_W + 2 * play, USB_H + 2 * play, z0, z1)
def port_shell(x, y, z):
    return port(x, y, z, z + 7.3, 0) - port(x, y, z - 1, z + 6, -.32) + box(x - 3.3, x + 3.3, y - .35, y + .35, z + .6, z + 6.5)
def cross(x, z, y0, y1, d=PIL2, r=1.0):
    """Pilot hole shaped like a plus: the screw can sit up to r off, along or across."""
    return add(M.batch_hull([ycyl(x - r, z, y0, y1, d, n=20), ycyl(x + r, z, y0, y1, d, n=20)]),
               M.batch_hull([ycyl(x, z - r, y0, y1, d, n=20), ycyl(x, z + r, y0, y1, d, n=20)]))
def amp_clamp():
    """Bar over the amplifier: presses the two side edges, hollow over the chip."""
    x, top = AMP_XT + AMP_L / 2, DECK1 + 1.65
    m = box(x - 2.5, x + 2.5, top, top + 3, AMP_ZC - AMP_W / 2 - 6.5, AMP_ZC + AMP_W / 2 + 6.5)
    m -= box(x - 4, x + 4, top - 1, top + 1.6, AMP_ZC - 6.5, AMP_ZC + 6.5)
    for px, pz in AMP_POSTS: m -= ycyl(px, pz, top - 1, top + 5, 2.4, n=20)
    return m
def chassis(battery):
    z1 = BAT_Z0 + HOLD_L + 1.5
    parts = [plate(0, 0, COVER_W - .6, COVER_H - .6, 7.7, -D, ZI), box(-19.8, 39.6, DECK0, DECK1, ZI - .5, z1),
             box(-19.8, -17.7, DECK1 - 1, DECK1 + 8, ZI - .5, z1), box(37.4, 39.6, DECK1 - 1, DECK1 + 8, ZI - .5, z1),
             box(-19.8, -17.7, DECK0 - 9, DECK0 + 1, ZI - .5, z1), box(37.4, 39.6, DECK0 - 9, DECK0 + 1, ZI - .5, z1)]
    for x, z in ESP_HOLES: parts.append(post(x, z, DECK1 - .5, ESP_Y, 6.0))           # ESP32 stands on 4 posts, one M2 screw each
    for x, z in AMP_POSTS: parts.append(post(x, z, DECK1 - .5, DECK1 + 1.6, 5.5))      # amplifier lies flat on the deck between these, under a clamp bar
    for a in (-1, 1): parts.append(box(AMP_XT + AMP_L + .75, AMP_XT + AMP_L + 2.25, DECK1 - .5, DECK1 + 2.5, AMP_ZC + a * 7 - 2, AMP_ZC + a * 7 + 2))  # end stop
    if battery:
        parts += [box(7.2, 12.4, CHG_B - 2.2, DECK0 + .5, ZI - .5, CHG_Z0 + CHG_L + 8), box(7.2, 9.2, DECK0 - 9, DECK0 + .5, ZI - .5, z1),
                  box(26.8, 31, CHG_B - 2.2, DECK0 + .5, ZI - .5, CHG_Z0 + CHG_L + 8)]
        parts.append(ycyl(BAT_X0 + HOLD_W / 2, BAT_Z0 + HOLD_L / 2, DECK1 - .5, DECK1 + 1, 7))
    m = add(*parts)
    for x, z in ESP_HOLES: m -= cross(x, z, ESP_Y - 10, ESP_Y + .01)       # pilot holes for the M2 screws
    for x, z in AMP_POSTS: m -= ycyl(x, z, DECK0 + .6, DECK1 + 1.7, PIL2, n=20)
    m -= box(ESP_X - 15, ESP_X + 15, ESP_Y, ESP_Y + 8, -D + PORT_WALL, ZI + .01)    # room for the ESP32's USB end behind a thin wall
    m -= port(ESP_X, USB_Y, -D - 1, ZI)
    if battery:
        m -= box(CHG_X - 10, CHG_X + 10, CHG_B, DECK0, -D + PORT_WALL, CHG_Z0 + CHG_L + 9)
        m -= box(CHG_X - 7.4, CHG_X + 7.4, CHG_B - 7.8, DECK0, -D + PORT_WALL, ZI + .01)
        m -= port(CHG_X, CHG_Y, -D - 1, ZI)
        # one M2x25 screw across the rails stops the charger: clearance in the right rail, thread in the left one
        stop = (CHG_B + 1.6, CHG_Z0 + CHG_L + 1.6)
        for dz in (0, 3.5):                                    # second stop position for a longer board
            m -= cyl(0, 0, 0, 40, 2.4, n=20).rotate((0, 90, 0)).translate((12.0, stop[0], stop[1] + dz)) + cyl(0, 0, 0, 12, PIL2, n=20).rotate((0, 90, 0)).translate((4.0, stop[0], stop[1] + dz))
        m -= M.batch_hull([ycyl(BAT_X0 + HOLD_W / 2, BAT_Z0 + HOLD_L / 2 + q, DECK0 - 1, DECK1 + 2, PIL3, n=24) for q in (-2, 2)])
    for a in (-1, 1):
        for b in (-1, 1): m = m - cyl(a * 46.5, b * 24, -D - 1, 0, 3.4, n=24) - cyl(a * 46.5, b * 24, -D - .01, -D + 1.7, 6.4, 3.2)
    return m

def knob():
    """Decoration for a seat without a switch. Front of the mounting surface at z = 0."""
    m = add(cyl(0, 0, -SEAT_T - SEAT_WALL - 1, -SEAT_T + .1, TOG_HOLE - .3), cyl(0, 0, -SEAT_T, .6, SEAT_D, SEAT_D - .8, n=96), cyl(0, 0, .5, 9.4, 18.6, 17.2, n=96), cyl(0, 0, 9.3, 10.2, 17.2, 15.4, n=96))
    grips = [cyl(9.9 * math.cos(a), 9.9 * math.sin(a), 1.4, 12, 1.5, n=16) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
    return m - add(*grips) - box(-.8, .8, 2.5, 8.5, 9.2, 12)

def volume_knob():
    """Push-on TV knob for the pot: round skirt, fluted grip, pointer line. Cabinet surface at z = 0."""
    m = add(cyl(0, 0, -.4, 1.4, 22.6, n=96), cyl(0, 0, 1.39, 2.2, 22.6, 21, n=96), cyl(0, 0, 2.1, 14, 18.4, 17.2, n=96), cyl(0, 0, 13.99, 14.8, 17.2, 15.6, n=96))
    m -= add(*[cyl(9.2 * math.cos(a), 9.2 * math.sin(a), 3, 16, 1.7, n=16) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)])
    m -= cyl(0, 0, 14.3, 16, 13.4, n=96) - cyl(0, 0, 14, 16, 12.2, n=96)
    m -= box(-.7, .7, 2.5, 12, 14, 16) + box(-.7, .7, 7.9, 12, 2.2, 16) + box(-.7, .7, 8.5, 12, 1.5, 16)
    m -= cyl(0, 0, -1, 4.3, 14, n=96) + cyl(0, 0, 4.29, 5, 7.2, POT_BORE) + cyl(0, 0, 4.29, 12.9, POT_BORE)
    ribs = [box(POT_BORE / 2 - .35, POT_BORE / 2 + .3, -.25, .25, 5.4, 12.95).rotate((0, 0, 60 * i)) for i in range(6)]   # bite between the shaft's 18 teeth
    return add(m, *ribs)

def switch_disc():
    """Round plate that the switch's nut clamps into the seat."""
    return add(cyl(0, 0, -SEAT_T, 0, SEAT_D, n=96), cyl(0, 0, -.01, .3, SEAT_D, SEAT_D - .6, n=96)) - cyl(0, 0, -5, 5, TOG_HOLE) - (cyl(0, 0, .05, 5, SEAT_D - 3, n=96) - cyl(0, 0, 0, 5, SEAT_D - 4.2, n=96))

# ---------- stand-ins for the real parts ----------
def components(tv, battery):
    c = {}
    at = lambda m: m.translate((tv.frame[0], tv.frame[1], 0))
    z = GL - LCD_T
    c['screen'] = at(add(box(BRD_X - SCR_W / 2, BRD_X + SCR_W / 2, -SCR_H / 2, SCR_H / 2, z - 1.6, z - .02),
                         box(LCD_X - LCD_W / 2, LCD_X + LCD_W / 2, -LCD_H / 2, LCD_H / 2, z - .02, GL - .05),
                         box(-28, 28, -20, 20, z - 4.6, z - 1.6),
                         box(BRD_X - SCR_W / 2 - 12, BRD_X - SCR_W / 2 + 3, -18, 18, z - 4.5, z - 1.6)))
    c['mic'] = at(cyl(0, MIC_Y, -4.7, -2.95, 12.0))
    c['speaker'] = tv.at_speaker(add(box(-SPK / 2, SPK / 2, -SPK / 2, SPK / 2, -1.5, -.05), cyl(0, 0, -12, -1, 34, 49.5), cyl(0, 0, -SPK_D, -11, 40))
                                 - add(*[cyl(a * SPK_HOLES / 2, b * SPK_HOLES / 2, -9, 1, 4) for a in (-1, 1) for b in (-1, 1)]))
    up = lambda m: m.translate((0, tv.cy, 0))
    e, z0 = ESP_Y, ESP_Z0
    esp = add(box(ESP_X - ESP_W / 2, ESP_X + ESP_W / 2, e, e + 1.6, z0, z0 + ESP_L), box(ESP_X - 9, ESP_X + 9, e + 1.6, e + 4.8, z0 + 26, z0 + 51))
    pins = [box(ESP_X + a * 12 - 1.27, ESP_X + a * 12 + 1.27, DECK1 + 1, e - .01, z0 + 9.5 + i * 2.54 - 1.27, z0 + 9.5 + i * 2.54 + 1.27) for a in (-1, 1) for i in range(15)]
    esp -= add(*[ycyl(x, z, e - 1, e + 3, ESP_HD, n=24) for x, z in ESP_HOLES])
    c['esp32'] = up(add(esp, *pins))                                   # the long pins of the header hang down; the jumper plugs go on them
    c['ports'] = up(port_shell(ESP_X, USB_Y, z0 - PORT_OUT))
    b0 = DECK1 + .02                                                   # amplifier: board, terminal at the left end, pins and jumper plugs up at the right
    c['amp'] = up(add(box(AMP_XT, AMP_XT + AMP_L, b0, b0 + 1.6, AMP_ZC - AMP_W / 2, AMP_ZC + AMP_W / 2),
                      box(AMP_XT + AMP_L - 2.6, AMP_XT + AMP_L, b0 + 1.6, b0 + 17, AMP_ZC - 8.9, AMP_ZC + 8.9),
                      box(AMP_XT - .8, AMP_XT + 5.5, b0 + 1.6, b0 + 11.1, AMP_ZC - 4.1, AMP_ZC + 4.1),
                      box(AMP_XT + 6.5, AMP_XT + 10.5, b0 + 1.6, b0 + 2.7, AMP_ZC - 2, AMP_ZC + 2)))
    if battery:
        c['battery'] = up(box(BAT_X0, BAT_X0 + HOLD_W, DECK0 - HOLD_H, DECK0 - .05, BAT_Z0, BAT_Z0 + HOLD_L))
        b = CHG_B
        c['charger'] = up(add(box(CHG_X - 9, CHG_X + 9, b + .05, b + 1.6, CHG_Z0, CHG_Z0 + 23), box(CHG_X - 6.8, CHG_X + 6.8, b - 7.2, b + .05, CHG_Z0, CHG_Z0 + 14)))
        c['ports'] += up(port_shell(CHG_X, CHG_Y, CHG_Z0 - PORT_OUT))
        z0 = -SEAT_T - SEAT_WALL - .05                     # toggle: body, pins, thread, nut, lever flicked up
        sw = add(box(-TOG_W / 2, TOG_W / 2, -TOG_L / 2, TOG_L / 2, z0 - TOG_H, z0), *[box(i - .4, i + .4, j - 1, j + 1, z0 - TOG_H - 5, z0 - TOG_H + .1) for i in (-2.4, 2.4) for j in (-4.7, 0, 4.7)],
                 cyl(0, 0, z0 - .1, 4.6, 5.9), cyl(0, 0, .35, 2.4, 9.2, n=6), cyl(0, 0, 0, 10, 2.6, 3.2, n=32).rotate((-13, 0, 0)).translate((0, 0, 4.2)))
        c['switch'] = tv.knob_at(sw, 1)
    if not tv.panel:
        f = -SEAT_T - SEAT_WALL - .03                      # pot: body, pin board, pins, thread, nut, shaft, tab
        c['pot'] = tv.knob_at(add(cyl(0, 0, f - POT_H, f, POT_D), box(-7.5, 7.5, -13, 0, f - 4.8, f - 3), *[box(i - .8, i + .8, -21.5, -12, f - 4.3, f - 3.5) for i in (-5, 0, 5)],
                                      cyl(0, 0, f - .1, f + POT_THREAD, 6.9), cyl(0, 0, -SEAT_T + .03, 1, 11.4, n=6), cyl(0, 0, f, f + POT_SHAFT, 5.4), box(-POT_TAB, -6.4, -1.4, 1.4, f - .1, f + 1.9)), 0)
    return c
def knob_at(s, m, i):
    if s.panel: return m.translate((*s.knobs[i], 1.5))
    y, z = SIDE_KNOBS[1 - i]
    return m.rotate((0, 90, 0)).translate((s.W / 2 + s.side_bulge(y), y, z))
TV.knob_at = knob_at

def parts_of(tv, battery, shared):
    p = dict(cabinet=tv.cabinet(), screen_frame=shared['frame'].translate((*tv.frame, 0)), mic_clip=shared['clip'].translate((*tv.frame, 0)),
             speaker_box=tv.at_speaker(tv.speaker_box()), rear_housing=tv.rear_housing(), stand=tv.stand_part(),
             chassis=chassis(battery).translate((0, tv.cy, 0)))
    full = p.pop('stand')                                  # only two wedge feet of the old stand are printed
    for side, a in (('left', -1), ('right', 1)):
        x = a * tv.stand[3]
        p[f'foot_{side}'] = full ^ box(x - 8, x + 8, -50, 200, -300, 100)
    for i, (x, y) in enumerate(CLAMPS): p[f'screen_clamp_{i + 1}'] = screen_clamp(x, y).translate((*tv.frame, 0))
    p['amp_clamp'] = amp_clamp().translate((0, tv.cy, 0))
    if tv.panel: p['knob'] = tv.knob_at(shared['knob'], 0)
    else: p['volume_knob'] = tv.knob_at(volume_knob().rotate((0, 0, -30)), 0)
    if tv.panel: p['control_panel'] = tv.control_panel()
    if battery: p['switch_disc'] = tv.knob_at(switch_disc(), 1)
    else: p['knob_2'] = tv.knob_at(shared['knob'], 1)
    return p

def save(m, path):
    me = m.to_mesh()
    v, t = np.asarray(me.vert_properties)[:, :3].astype(np.float64), np.asarray(me.tri_verts)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    n = np.cross(b - a, c - a); L = np.linalg.norm(n, axis=1); n = n / np.where(L == 0, 1, L)[:, None]
    rec = np.zeros(len(t), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    rec['n'] = n; rec['v'] = np.stack([a, b, c], 1)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'Rafiq retro TV'.ljust(80)); f.write(struct.pack('<I', len(t))); f.write(rec.tobytes())
def on_bed(m):
    b = m.bounding_box()
    return m.translate((-(b[0] + b[3]) / 2, -(b[1] + b[4]) / 2, -b[2]))

FLIP = lambda m: m.rotate((180, 0, 0))
def lay(tv, k, m):
    """Turn a part the way it lies on the printer."""
    if k.startswith('foot'): return m.rotate((90, 0, 0))
    if k == 'chassis': return m
    if k == 'speaker_box': return tv.speaker_box()
    if k.startswith('screen_clamp'): return m
    if k == 'amp_clamp': return m.rotate((-90, 0, 0))
    if k.startswith('knob'): return FLIP(knob())
    if k == 'volume_knob': return FLIP(volume_knob())
    if k == 'switch_disc': return switch_disc()
    return FLIP(m)

GRAMS = {'screen': 60, 'speaker': 95, 'esp32': 12, 'amp': 4, 'battery': 58, 'charger': 6, 'switch': 8, 'pot': 9, 'mic': 1}
FILL = {'foot_left': .35, 'foot_right': .35, 'screen_frame': .6, 'control_panel': .6}       # how solid a part ends up with 3 walls and 15% infill

def main():
    bad = 0
    shared = dict(frame=screen_frame(), clip=mic_clip(), knob=knob())
    for name in LAYOUTS:
        tv = TV(name); h = tv.lift()
        for battery in (True,):
            ver = 'battery' if battery else 'usb'
            parts = parts_of(tv, battery, shared); comps = components(tv, battery)
            print(f'\n{name} / {ver}')
            world = {k: (m if k.startswith('foot') else lean(m).translate((0, h, 0))) for k, m in {**parts, **comps}.items()}
            for k, m in parts.items():
                pieces = len([p for p in m.decompose() if p.volume() > .5])
                p = on_bed(lay(tv, k, m)); b = p.bounding_box(); s = [b[i + 3] - b[i] for i in range(3)]
                ok = pieces == 1 and max(s) <= BED
                bad += not ok
                print(f'  {k:14s} {s[0]:5.0f} x {s[1]:4.0f} x {s[2]:4.0f} high  {m.volume() * 1.27e-3 * FILL.get(k, .9):5.0f} g' + ('' if ok else f'   PROBLEM pieces {pieces}'))
                if k != 'knob_2' or not tv.panel: save(p, os.path.join(HERE, 'stl', ('screen_clamp' if k.startswith('screen_clamp') else k.replace('_2', '')) + '.stl'))
            items = list(world.items())
            for i, (k, a) in enumerate(items):
                for q, b in items[i + 1:]:
                    v = (a ^ b).volume()
                    if v > .5:
                        bad += 1; bb = (a ^ b).bounding_box()
                        print(f'  COLLISION {k} / {q}: {v:.1f} mm3 at', [round(x, 1) for x in bb])
            hull = add(world['cabinet'], world['rear_housing'])
            allb = add(*[world[k] for k in parts]).bounding_box()
            # tipping: weight against a push on the screen centre, about the back feet
            tot = mz = 0
            for k, m in world.items():
                g = GRAMS.get(k) or (m.volume() * 1.27e-3 * FILL.get(k, .9) if k in parts else 0)
                if not g: continue
                bb = np.array(m.bounding_box())
                z = cz(m); tot += g; mz += g * z
            zc = mz / tot; back = tv.stand[2] + 14 - 5; front = tv.stand[1] - 14 + 5
            t = math.radians(LEAN); fy, fz = tv.frame[1], GL
            hy, hz = fy * math.cos(t) + fz * math.sin(t) + h, fz * math.cos(t) - fy * math.sin(t)
            arm = hy * math.cos(t) - (hz - back) * math.sin(t)
            push = tot * .00981 * (zc - back) / arm
            print(f'  outside, with feet: {allb[3] - allb[0]:.0f} wide x {allb[4]:.0f} tall x {allb[5] - allb[2]:.0f} deep; about {tot:.0f} g; tips back at a {push:.1f} N push ({push / .00981:.0f} g)')
            if push < 2: bad += 1; print('  UNSTABLE')
    print('\nPROBLEMS:', bad)
    return bad
def cz(m):
    me = m.to_mesh(); v = np.asarray(me.vert_properties)[:, :3].astype(float); t = np.asarray(me.tri_verts)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    w = np.einsum('ij,ij->i', a, np.cross(b, c))
    return float((w * (a + b + c)[:, 2] / 4).sum() / w.sum())

if __name__ == '__main__':
    sys.exit(1 if main() else 0)
