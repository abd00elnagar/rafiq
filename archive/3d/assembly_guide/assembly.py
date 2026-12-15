"""Step-by-step assembly pictures for ASSEMBLY.md, from the same solids that build.py prints.

    python assembly.py [draft] [name ...]
"""
import math, os, sys
import numpy as np
from PIL import ImageDraw
import build as b
import render as r

OUT = os.path.join(b.HERE, 'assembly'); os.makedirs(OUT, exist_ok=True)
GOLD = (.85, .55, .08)
DARK = (.10, .105, .115)                                   # a little lighter than in the other pictures, so the seats show
r.COL.update(chassis=DARK, screen_frame=DARK, stand=DARK, switch_disc=DARK, esp32=(.03, .28, .13))

tv = b.TV('B_cube')
shared = dict(frame=b.screen_frame(), clip=b.mic_clip(), knob=b.knob())
P = b.parts_of(tv, True, shared)
C = b.components(tv, True)
C['glass'] = r.glass(tv); r.COL['glass'] = (.006, .007, .008)
ALL = {**P, **C}

def move(m, d): return m.translate(tuple(float(q) for q in d))
def obj(k, d=(0, 0, 0), m=None): return (move(ALL[k] if m is None else m, d), r.COL[k])
def mid(m): return np.array(m.bounding_box()).reshape(2, 3).mean(0)

def screw(at, to, d, length):
    """A screw whose head sits at `at` and whose tip points along `to` ('+x', '-y' ...)."""
    s = b.add(b.cyl(0, 0, -d * .6, 0, d * 1.9), b.cyl(0, 0, -.1, length, d))
    s -= b.box(-d * .6, d * .6, -d * .18, d * .18, -d, -d * .25)
    turn = {'+z': (0, 0, 0), '-z': (180, 0, 0), '+y': (-90, 0, 0), '-y': (90, 0, 0), '+x': (0, 90, 0), '-x': (0, -90, 0)}[to]
    return (s.rotate(turn).translate(tuple(float(q) for q in at)), GOLD)

def label(im, cam, names):
    """Names down both edges, right-hand ones ending at the margin, so none runs off the picture."""
    d = ImageDraw.Draw(im); W, H = im.size; f = r.font(26)
    for side in 'lr':
        col = sorted([(cam.px(p), t) for t, p, s in names if s == side], key=lambda q: q[0][1])
        for i, ((x, y), t) in enumerate(col):
            ty = H * (.5 if len(col) == 1 else .08 + .84 * i / (len(col) - 1)); w = d.textlength(t, f)
            tx, ex = (30, 40 + w) if side == 'l' else (W - 30 - w, W - 40 - w)
            d.line([(x, y), (ex, ty)], fill=(60, 64, 70), width=2); d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 255, 255), outline=(60, 64, 70), width=2)
            d.text((tx, ty), t, font=f, fill=(28, 30, 34), anchor='lm')

def shoot(name, objs, yaw, pitch, names, screen=None, margin=1.5, size=(1500, 1000)):
    """names: (text, point, 'l' or 'r')."""
    lo = np.min([np.array(m.bounding_box()[:3]) for m, _ in objs], 0)
    hi = np.max([np.array(m.bounding_box()[3:]) for m, _ in objs], 0)
    c = (lo + hi) / 2
    cam = r.view(c, yaw, pitch, 1300, 10, size)
    t = 0
    for x in (lo[0], hi[0]):
        for y in (lo[1], hi[1]):
            for z in (lo[2], hi[2]):
                v = np.array([x, y, z]) - cam.p; depth = v @ cam.f
                t = max(t, abs(v @ cam.r) / depth, abs(v @ cam.u) / depth * size[0] / size[1] * .85)
    cam.fov = 2 * math.degrees(math.atan(t * margin))
    im = r.render(objs, cam, 80, screen, floor=False)
    label(im, cam, names)
    im.save(os.path.join(OUT, name + '.png')); print('  ', name, flush=True)

def body_screen(off=(0, 0, 0)):
    """The face on the screen, for a picture where the body is not leaned."""
    m = np.diag([32.4, 24.3, 1, 1.]); m[:3, 3] = np.array([tv.frame[0], tv.frame[1], b.GL + .03]) + off
    return m

fx, fy = tv.frame
cy = tv.cy
scr_z = b.GL - b.LCD_T - 1.6                               # back of the screen board

def mic():
    frame = P['screen_frame']
    o = [obj('screen_frame'), obj('mic', (0, 0, -22)), obj('mic_clip', (0, 0, -42))]
    for x in (-11.5, 11.5): o.append(screw((fx + x, fy + b.MIC_Y, b.GL - 62), '+z', 2, 6))
    shoot('01_mic', o, 140, 22, [('Screen frame (seen from behind)', (fx - 30, fy - 30, b.GL), 'l'), ('Microphone', (fx, fy + b.MIC_Y, -26), 'r'),
                                 ('Mic clip', (fx + 6, fy + b.MIC_Y, b.GL - 44), 'r'), ('2 x M2x6', (fx + 11.5, fy + b.MIC_Y, b.GL - 62), 'r')])

def screen():
    d = np.array([0, 0, -34.])
    o = [obj('screen_frame'), obj('mic'), obj('mic_clip'), obj('screen', d), obj('glass', d)]
    for a in (-1, 1):
        for s in (-1, 1):
            o.append(screw((fx + b.BRD_X + a * b.SCR_HX / 2, fy + s * b.SCR_HY / 2, scr_z - 62), '+z', 3 if a > 0 else 2.5, 6))
    shoot('02_screen', o, 142, 20, [('Screen frame', (fx + 40, fy - 36, b.GL), 'l'), ('Screen, plug pins on this side', (fx + b.BRD_X - b.SCR_W / 2 + 2, fy, scr_z - 50), 'r'),
                                    ('2 x M2.5x6 + washer (plug side)', (fx + b.BRD_X - b.SCR_HX / 2, fy + b.SCR_HY / 2, scr_z - 62), 'r'),
                                    ('2 x M3x6', (fx + b.BRD_X + b.SCR_HX / 2, fy + b.SCR_HY / 2, scr_z - 62), 'l')])

def frame():
    d = np.array([0, 0, -115.])
    o = [obj('cabinet'), obj('screen_frame', d), obj('screen', d), obj('glass', d), obj('mic', d), obj('mic_clip', d)]
    for a in (-1, 1):
        for s in (-1, 1): o.append(screw((fx + a * 45, fy + s * 43, b.GL - 150), '+z', 3, 6))
    shoot('03_frame', o, 122, 20, [('Cabinet', (30, 100, -20), 'l'), ('Frame with screen and mic', (fx - 20, fy - 38, b.GL - 115), 'r'),
                                   ('4 x M3x6 + washer', (fx + 45, fy + 43, b.GL - 150), 'r')])

def speaker():
    cab = P['cabinet'].trim_by_plane((-1, 0, 0), 30)          # only the left wall
    spk, box = C['speaker'], P['speaker_box']
    o = [obj('cabinet', m=cab), obj('speaker', (32, 0, 0)), obj('speaker_box', (74, 0, 0))]
    y, z = b.SIDE_SPK
    x = -tv.W / 2 + 7 + 118
    for a in (-1, 1):
        for s in (-1, 1): o.append(screw((x, y + s * b.SPK_HOLES / 2, z + a * b.SPK_HOLES / 2), '-x', 3, 10))
    shoot('04_speaker', o, 30, 16, [('Left wall with the grille', (-tv.W / 2 + 6, y + 32, z), 'l'), ('Speaker, magnet inward', mid(spk) + [32, -20, 0], 'l'),
                                    ('Speaker box (wire hole at the bottom)', mid(box) + [74, -24, 0], 'r'), ('4 x M3x10', (x, y + b.SPK_HOLES / 2, z + b.SPK_HOLES / 2), 'r')])

def controls():
    cab = P['cabinet'].trim_by_plane((1, 0, 0), 30)           # only the right wall
    o = [obj('cabinet', m=cab), obj('switch', (-34, 0, 0)), obj('pot', (-34, 0, 0)), obj('switch_disc', (24, 0, 0)), obj('volume_knob', (40, 0, 0))]
    shoot('05_switch_pot', o, -12, 16, [('Toggle switch, from inside', mid(C['switch']) + [-34, 0, 0], 'l'), ('Volume pot 5K, pins down', mid(C['pot']) + [-34, 5, 0], 'l'),
                                        ('switch_disc, then the switch nut', mid(P['switch_disc']) + [24, 8, 0], 'r'), ('volume_knob, pushed on', mid(P['volume_knob']) + [40, 0, 0], 'r')])

def on_chassis(x, y, z): return np.array([x, y + cy, z])

def esp32():
    o = [obj('chassis'), obj('esp32', (0, 30, 0))]
    for x, z in b.ESP_HOLES: o.append(screw(on_chassis(x, b.ESP_Y + 56, z), '-y', 2, 6))
    top = b.ESP_Y + 31.6
    shoot('06_esp32', o, -40, 30, [('Back cover + chassis', on_chassis(-35, 25, -b.D + 2), 'l'), ('4 posts', on_chassis(b.ESP_HOLES[1][0] - 0, b.ESP_Y, b.ESP_HOLES[1][1]), 'l'),
                                   ('4 x M2x6', on_chassis(b.ESP_HOLES[3][0], b.ESP_Y + 56, b.ESP_HOLES[3][1]), 'r'), ('ESP32, USB-C toward the back', on_chassis(b.ESP_X, top + 2, b.ESP_Z0 + 36), 'r')])

def amp():
    o = [obj('chassis'), obj('esp32'), obj('amp', (0, 36, 0))]
    for x, z in b.AMP_HOLES: o.append(screw(on_chassis(x, b.DECK1 + 68, z), '-y', 2, 6))
    shoot('07_amp', o, -48, 52, [('Screw terminal, toward the speaker', on_chassis(b.AMP_XT + 2, b.DECK1 + 36 + 13, b.AMP_ZC), 'l'),
                                 ('2 x M2x6', on_chassis(b.AMP_HOLES[0][0], b.DECK1 + 68, b.AMP_HOLES[0][1]), 'r'), ('Amplifier, chip side up', on_chassis(b.AMP_XT + 9, b.DECK1 + 40, b.AMP_ZC + 6), 'r'),
                                 ('ESP32', on_chassis(b.ESP_X, b.ESP_Y + 4, b.ESP_Z0 + 40), 'r')])

def power():
    o = [obj('chassis'), obj('esp32'), obj('amp'), obj('battery', (0, -34, 0))]
    ch = C['charger']
    o.append((move(ch, (0, -3, 62)), r.COL['charger']))
    bx, bz = b.BAT_X0 + b.HOLD_W / 2, b.BAT_Z0 + b.HOLD_L / 2
    o.append(screw(on_chassis(bx, b.DECK0 - 86, bz), '+y', 3, 6))
    stop = (b.CHG_B + 1.6, b.CHG_Z0 + b.CHG_L + 1.6)
    o.append(screw(on_chassis(72, stop[0], stop[1]), '-x', 2, 25))
    shoot('08_battery_charger', o, 42, -32, [('18650 holder', on_chassis(bx, b.DECK0 - 52, bz + 20), 'l'), ('1 x M3x6 countersunk, from inside the holder', on_chassis(bx, b.DECK0 - 86, bz), 'l'),
                                             ('Charger slides in, USB-C first', mid(ch) + [0, -3, 62], 'r'), ('1 x M2x25 across the rails, after the charger', on_chassis(60, stop[0], stop[1]), 'r')])

def parts():
    """Everything that sits on the chassis, pulled straight off its place."""
    o = [obj('chassis'), obj('esp32', (0, 42, 0)), obj('amp', (-30, 30, 0)), obj('battery', (0, -44, 0)), (move(C['charger'], (0, -6, 70)), r.COL['charger'])]
    ch = mid(C['charger']) + [0, -6, 70]
    shoot('00_electronics', o, -40, 14, [('Amplifier MAX98357A', mid(C['amp']) + [-30, 30, 0], 'l'), ('Back cover + chassis', on_chassis(-35, 25, -b.D + 2), 'l'),
                                         ('ESP32', mid(C['esp32']) + [0, 50, 0], 'r'), ('Charger module', ch, 'r'), ('18650 battery holder', mid(C['battery']) + [0, -44, 0], 'r')])

def where():
    o = [obj('chassis'), obj('esp32'), obj('amp')]
    shoot('09_where_top', o, 0.01, 89, [('Amplifier', on_chassis(b.AMP_XT + 6, 8, b.AMP_ZC), 'l'), ('Back cover', on_chassis(-35, 30, -b.D + 2), 'l'),
                                        ('ESP32', on_chassis(b.ESP_X, b.ESP_Y + 5, b.ESP_Z0 + 36), 'r'), ('Deck, battery holder under it', on_chassis(4, b.DECK1, -68), 'r')])

def housing():
    keys = ('cabinet', 'screen_frame', 'screen', 'glass')
    o = [obj(k) for k in keys] + [obj('rear_housing', (0, 0, -80)), obj('stand', (0, -55, 0), m=unleaned_stand())]
    z = -tv.F - tv.bolt[3]
    for a in (-1, 1):
        o.append(screw((a * tv.bolt[0], tv.H + 40, z - 80), '-y', 3, 10))
        o.append(screw((a * tv.bolt[1], -30, z - 80), '+y', 3, 10))
    sx, zs = tv.stand[3], tv.stand[4]
    shoot('10_housing_stand', o, 118, 14, [('Cabinet', (30, 90, -20), 'l'), ('Stand, 4 x M3x10 from below', mid(unleaned_stand()) + [sx, -55, 0], 'l'),
                                           ('Rear housing', (30, 60, -b.D - 60), 'r'), ('Its screws: 2 on top, 2 underneath (M3x10 countersunk)', (tv.bolt[0], tv.H + 40, z - 80), 'r')])

def unleaned_stand():
    """The stand is modelled flat on the table; turn it back to sit under the body as drawn here."""
    return P['stand'].translate((0, -tv.lift(), 0)).rotate((-b.LEAN, 0, 0))

def close():
    keys = ('cabinet', 'rear_housing', 'screen_frame', 'screen')
    o = [obj(k) for k in keys] + [obj(k, (0, 0, -130)) for k in ('chassis', 'esp32', 'amp', 'battery', 'charger')]
    for a in (-1, 1):
        for s in (-1, 1): o.append(screw((a * 46.5, cy + s * 24, -b.D - 165), '+z', 3, 8))
    shoot('11_close', o, 122, 18, [('The closed front half', (30, 90, -60), 'l'), ('Chassis slides in', (20, cy, -b.D - 80), 'r'),
                                   ('4 x M3x8 countersunk', (46.5, cy + 24, -b.D - 165), 'r')])

STEPS = dict(parts=parts, mic=mic, screen=screen, frame=frame, speaker=speaker, controls=controls, esp32=esp32, amp=amp, power=power, where=where, housing=housing, close=close)

if __name__ == '__main__':
    for n in [a for a in sys.argv[1:] if a != 'draft'] or STEPS: STEPS[n]()
