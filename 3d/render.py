"""Pictures of the TV body, ray traced from the same solids that build.py prints.

    pip install mitsuba pillow manifold3d numpy
    python render.py [draft]
"""
import math, os, sys, time
import numpy as np
import mitsuba as mi
from PIL import Image, ImageDraw, ImageFont
mi.set_variant('scalar_rgb')
from mitsuba import ScalarTransform4f as X
import build as b

OUT = os.path.join(b.HERE, 'renders'); os.makedirs(OUT, exist_ok=True)
DRAFT = 'draft' in sys.argv
CREAM, CHAR = (.86, .79, .64), (.032, .034, .038)
COL = dict(foot_left=CHAR, foot_right=CHAR, amp_clamp=CHAR, **{f'screen_clamp_{i}': CHAR for i in (1, 2, 3, 4)}, cabinet=CREAM, rear_housing=CREAM, screen_frame=CHAR, control_panel=CHAR, stand=CHAR, chassis=CHAR, knob=(.62, .60, .55), volume_knob=(.62, .60, .55), pot=(.45, .46, .48), knob_2=(.62, .60, .55), switch_disc=CHAR, ports=(.62, .64, .66),
           speaker_box=(.36, .40, .46), mic_clip=(.1, .45, .5), screen=(.50, .05, .04), mic=(.25, .12, .55), speaker=(.10, .10, .11), esp32=(.07, .08, .10),
           amp=(.30, .14, .55), battery=(.10, .42, .70), charger=(.75, .42, .05), switch=(.45, .46, .48))

def font(n, bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/' + ('seguisb.ttf' if bold else 'segoeui.ttf'), n)

def face_image():
    """The idle face, drawn with the same numbers as drawFace() in the landscape sketch (320 x 240)."""
    k = 4; im = Image.new('RGB', (320 * k, 240 * k)); d = ImageDraw.Draw(im); c = (70, 222, 255)
    for cx in (68, 172): d.rounded_rectangle([(40 + cx - 23) * k, (62 - 31) * k, (40 + cx + 23) * k, (62 + 31) * k], 16 * k, fill=c)
    for x in np.arange(-36, 36.1, .5):
        y = 140 + 18 * (1 - (x / 36) ** 2); x += 160
        d.ellipse([(x - 4) * k, (y - 4) * k, (x + 4) * k, (y + 4) * k], fill=c)
    d.text((160 * k, 220 * k), 'Hold to talk', font=font(22 * k), fill=c, anchor='mm')
    return im
FACE = (np.asarray(face_image(), np.float32) / 255) ** 2.2

def mesh(m, color, rough=.32):
    m = m.calculate_normals(32.0)
    me = m.to_mesh(); v = np.asarray(me.vert_properties); t = np.asarray(me.tri_verts)
    p = mi.Properties(); p['bsdf'] = mi.load_dict({'type': 'roughplastic', 'diffuse_reflectance': {'type': 'rgb', 'value': list(color)}, 'alpha': rough, 'nonlinear': True})
    o = mi.Mesh('m', len(v), len(t), has_vertex_normals=True, props=p)
    q = mi.traverse(o)
    q['vertex_positions'] = v[:, :3].ravel().astype(np.float32).tolist()
    q['vertex_normals'] = v[:, 3:6].ravel().astype(np.float32).tolist()
    q['faces'] = t.ravel().astype(np.uint32).tolist()
    q.update()
    return o

class Cam:
    def __init__(s, pos, at, fov, size):
        s.p, s.a, s.fov, s.size = np.array(pos, float), np.array(at, float), fov, size
        f = s.a - s.p; s.f = f / np.linalg.norm(f)
        r = np.cross(s.f, (0, 1, 0)); s.r = r / np.linalg.norm(r); s.u = np.cross(s.r, s.f)
    def px(s, q):
        d = np.array(q, float) - s.p; z = d @ s.f; k = s.size[0] / 2 / math.tan(math.radians(s.fov / 2))
        return s.size[0] / 2 + d @ s.r / z * k, s.size[1] / 2 - d @ s.u / z * k
def view(center, yaw, pitch, dist, fov, size):
    y, p = math.radians(yaw), math.radians(pitch)
    return Cam(np.array(center) + dist * np.array([math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p)]), center, fov, size)

def render(objs, cam, spp, screen=None, floor=True):
    """objs: list of (solid, colour). screen: 4x4 matrix that puts the picture (unit square) in place."""
    if DRAFT: spp = max(8, spp // 8)
    sc = {'type': 'scene', 'integrator': {'type': 'path', 'max_depth': 7},
          'sensor': {'type': 'perspective', 'fov': cam.fov, 'fov_axis': 'x', 'near_clip': 5, 'far_clip': 9000,
                     'to_world': X().look_at(origin=cam.p.tolist(), target=cam.a.tolist(), up=[0, 1, 0]),
                     'film': {'type': 'hdrfilm', 'width': cam.size[0], 'height': cam.size[1], 'rfilter': {'type': 'gaussian'}},
                     'sampler': {'type': 'multijitter', 'sample_count': spp}},
          'env': {'type': 'constant', 'radiance': {'type': 'rgb', 'value': [.62, .63, .66]}}}
    s = math.copysign(1, cam.p[2]) if abs(cam.p[2]) > 1 else 1
    def lamp(p, size, e):
        return {'type': 'rectangle', 'to_world': X().look_at(origin=p, target=[0, 60, -50], up=[0, 1, 0.01]) @ X().scale([size, size, 1]), 'emitter': {'type': 'area', 'radiance': {'type': 'rgb', 'value': e}}}
    side = cam.r
    k = -side * 480 + np.array([0, 620, 0]) - cam.f * 420
    sc['key'] = lamp([float(q) for q in k], 190, [7.5, 7.0, 6.3])
    k = side * 650 + np.array([0, 330, 0]) + cam.f * 250
    sc['rim'] = lamp([float(q) for q in k], 150, [4.2, 4.6, 5.4])
    if floor:                                              # studio sweep: floor that curves up into a wall behind the model
        p = [(-2600, -1.6), (900, -1.6)] + [(900 + 500 * math.sin(t), 498.4 - 500 * math.cos(t)) for t in np.linspace(.05, math.pi / 2, 40)] + [(1400, 3000), (1430, 3000), (1430, -40), (-2600, -40)]
        yaw = math.degrees(math.atan2(-cam.f[0], -cam.f[2]))
        m = b.M.extrude(b.CS([p[::-1]]), 8000).translate((0, 0, -4000)).rotate((0, 90, 0)).rotate((0, yaw, 0))
        sc['floor'] = mesh(m, (.84, .85, .86), .6)
    for i, (m, c) in enumerate(objs): sc[f'o{i}'] = mesh(m, c)
    for i, screen in enumerate([] if screen is None else screen if isinstance(screen, list) else [screen]):
        sc[f'lcd{i}'] = {'type': 'rectangle', 'to_world': mi.ScalarTransform4f(screen.tolist()), 'bsdf': {'type': 'plastic', 'diffuse_reflectance': {'type': 'rgb', 'value': [.004, .005, .006]}},
                     'emitter': {'type': 'area', 'radiance': {'type': 'bitmap', 'bitmap': mi.Bitmap(FACE[::-1].copy() * 1.5), 'raw': True, 'filter_type': 'bilinear'}}}
    t = time.time(); im = np.array(mi.render(mi.load_dict(sc)))[:, :, :3]
    im = im * .92; im = np.clip((im * (2.51 * im + .03)) / (im * (2.43 * im + .59) + .14), 0, 1) ** (1 / 2.2)      # filmic tone curve
    print(f'    {time.time() - t:.0f} s', flush=True)
    return Image.fromarray((im * 255).astype(np.uint8))

def mat(tv, off=(0, 0, 0)):
    """Body frame to world, as a 4x4 matrix."""
    t = math.radians(b.LEAN); c, s = math.cos(t), math.sin(t)
    r = np.array([[1, 0, 0, 0], [0, c, s, tv.lift()], [0, -s, c, 0], [0, 0, 0, 1.]])
    o = np.eye(4); o[:3, 3] = off
    return r @ o
def screen_mat(tv, off=(0, 0, 0)):
    m = np.diag([32.4, 24.3, 1, 1.]); m[:3, 3] = [tv.frame[0], tv.frame[1], b.GL + .03]
    return mat(tv, off) @ m
def glass(tv): return b.box(b.LCD_X - b.LCD_W / 2, b.LCD_X + b.LCD_W / 2, -b.LCD_H / 2, b.LCD_H / 2, b.GL - 4, b.GL).translate((*tv.frame, 0))
def place(tv, m, off=(0, 0, 0)): return m.transform(mat(tv, off)[:3])

def label(im, cam, left, right):
    """Leader lines from points on the model to a tidy column of names on each side."""
    d = ImageDraw.Draw(im); W, H = im.size
    for items, r in ((left, False), (right, True)):
        pts = sorted([(cam.px(p), t) for t, p in items], key=lambda q: q[0][1])
        n = len(pts)
        for i, ((x, y), t) in enumerate(pts):
            ty = H * (.5 if n == 1 else .14 + .72 * i / (n - 1))
            w = d.textlength(t, font(24)); tx = W - 335 if r else 36; ex = tx - 10 if r else tx + w + 10
            d.line([(x, y), (ex, ty)], fill=(60, 64, 70), width=2); d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 255, 255), outline=(60, 64, 70), width=2)
            d.text((tx, ty), t, font=font(24), fill=(28, 30, 34), anchor='lm')
    return im
def callouts(im, cam, items):
    """Names above or below each part of the exploded view."""
    d = ImageDraw.Draw(im); H = im.size[1]
    for t, p, up, row in items:
        x, y = cam.px(p); ty = 60 + 44 * row if up else H - 60 - 44 * row
        d.line([(x, y), (x, ty + (18 if up else -18))], fill=(60, 64, 70), width=2); d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 255, 255), outline=(60, 64, 70), width=2)
        d.text((x, ty), t, font=font(24), fill=(28, 30, 34), anchor='mm')
    return im
def dim(d, p, q, text, off=(0, 0)):
    (x0, y0), (x1, y1) = p, q; c = (40, 44, 50)
    d.line([p, q], fill=c, width=3)
    h = abs(x1 - x0) > abs(y1 - y0)
    for x, y in (p, q): d.line([(x, y - 11), (x, y + 11)] if h else [(x - 11, y), (x + 11, y)], fill=c, width=3)
    mx, my = (x0 + x1) / 2 + off[0], (y0 + y1) / 2 + off[1]
    d.text((mx, my), text, font=font(28, True), fill=c, anchor='mm')

def run(name, shared):
    tv = b.TV(name); letter = name[0]
    parts = b.parts_of(tv, True, shared); comps = b.components(tv, True)
    usb = None
    comps['glass'] = glass(tv); COL['glass'] = (.006, .007, .008)
    wld = lambda k, m, off=(0, 0, 0): m if k.startswith('foot') else place(tv, m, off)
    skip = ('screws, screen',)
    everything = [(wld(k, m), COL[k]) for k, m in parts.items()] + [(wld(k, m), COL[k]) for k, m in comps.items() if k not in skip]
    bb = b.add(*[m for m, _ in everything[:len(parts)]]).bounding_box()
    ctr = [0, (bb[1] + bb[4]) / 2, (bb[2] + bb[5]) / 2]
    wide, tall, deep = bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]
    big = max(wide, tall * 1.28, deep * .95)
    S = screen_mat(tv)
    print(name, 'outside', round(wide), round(tall), round(deep), flush=True)
    def out(n, im): im.save(os.path.join(OUT, f'{n}.png')); print('  ', n, flush=True)
    size = (1280, 1000)
    dist = 1150; f = lambda s: 2 * math.degrees(math.atan(big * s / 2 / dist))
    yaw = -32 if letter != 'B' else -34
    out('hero', render(everything, view(ctr, yaw, 14, dist, f(1.5), size), 144, S))
    # straight views with sizes
    cam = view(ctr, 0, 0, 2600, 2 * math.degrees(math.atan(big * 1.5 / 2 / 2600)), size)
    im = render(everything, cam, 80, S); d = ImageDraw.Draw(im)
    y = cam.px((0, 0, 0))[1] + 55; a, c = cam.px((bb[0], 0, ctr[2])), cam.px((bb[3], 0, ctr[2]))
    dim(d, (a[0], y), (c[0], y), f'{wide:.0f} mm', (0, 28))
    x = c[0] + 45; dim(d, (x, cam.px((0, 0, ctr[2]))[1]), (x, cam.px((0, bb[4], ctr[2]))[1]), f'{tall:.0f}', (44, 0))
    out('front', im)
    sg = 90
    cam = view(ctr, sg, 0, 2600, cam.fov, size)
    im = render(everything, cam, 80, S); d = ImageDraw.Draw(im)
    p = sorted([cam.px((0, 0, bb[2]))[0], cam.px((0, 0, bb[5]))[0]])
    dim(d, (p[0], y), (p[1], y), f'{deep:.0f} mm', (0, 28))
    d.text((60, 60), f'Leans back {b.LEAN:.0f}°', font=font(30, True), fill=(40, 44, 50))
    out('side', im)
    out('rear', render(everything, view(ctr, 180 + 28, 10, dist, f(1.5), size), 112))
    if letter == 'B':                                      # close-ups: the two USB-C ports and the switch
        w = lambda p: (mat(tv) @ np.array([*p, 1]))[:3]
        out('ports', render(everything, view(w((20, tv.cy + 4, -b.D)), 180 + 22, 4, 420, 11.5, size), 112))
        out('switch', render(everything, view(w((tv.W / 2, 57, -38)), 58, 16, 520, 13, size), 112, S))
    # cut in half
    if letter in 'AC': xc = 22.0
    else: xc = 22.0
    cut = []
    for k, m in parts.items():
        if 'knob' in k or k == 'switch_disc': continue
        w = -13.0 if (letter == 'C' and k == 'speaker_box') else xc
        if letter == 'A' and k in ('speaker_box', 'control_panel'): continue
        cut.append((wld(k, m.trim_by_plane((-1, 0, 0), -w)), COL[k] if k not in ('chassis', 'stand', 'screen_frame', 'control_panel') else (.10, .105, .115)))
    for k, m in comps.items():
        if k in skip or k in ('switch', 'pot') or (letter == 'A' and k == 'speaker'): continue
        if letter == 'C' and k == 'speaker': m = m.trim_by_plane((-1, 0, 0), 13.0)
        cut.append((wld(k, m), COL[k]))
    cam = view([0, ctr[1], ctr[2] + 2], 78, 9, 1500, 2 * math.degrees(math.atan(max(tall * 2.0, deep * 2.0) / 2 / 1500)), (1500, 1000))
    cm = {k: np.array(m.bounding_box()).reshape(2, 3).mean(0) for k, m in comps.items()}
    w = lambda p: (mat(tv) @ np.array([*p, 1]))[:3]
    mid = lambda k, dx=0: w(cm[k] + np.array([dx, 0, 0]))
    left = [('Screen and its plug', w((xc, tv.frame[1] - 8, b.GL - 5))), ('Microphone', w((min(xc, tv.frame[0] + 7), tv.frame[1] + b.MIC_Y, -4)))]
    items = [('ESP32, USB-C at the back', w((35, tv.cy + b.ESP_Y + 6, b.ESP_Z0 + 8))), ('Amplifier, 2 screws', w((b.AMP_XT + 6, tv.cy + b.DECK1 + 6, b.AMP_ZC))),
             ('Charger, USB-C at the back', w((28.6, tv.cy + b.CHG_B + .8, b.CHG_Z0 + 10))), ('Battery (18650)', w((7, tv.cy + b.DECK0 - 14, b.BAT_Z0 + 45)))]
    if letter == 'C': left.append(('Speaker, sealed box', w((0, tv.spk[1], -22))))
    if letter == 'B': left.append(('Speaker box, far wall', w((-21, b.SIDE_SPK[0] - 18, -44))))
    out('cut', label(render(cut, cam, 96, S), cam, left, items))
    # electronics side: rear housing taken off
    opened = [(wld(k, m), COL[k] if k not in ('chassis',) else (.10, .105, .115)) for k, m in parts.items() if k not in ('rear_housing',)] + [(wld(k, m), COL[k]) for k, m in comps.items() if k not in skip]
    cam = view([0, ctr[1], ctr[2]], 180 + (40 if letter != 'B' else -38), 24, dist, f(1.95), (1500, 1000))
    items = [('Amplifier', w(cm['amp'] + [0, 5, 0])), ('Back cover + chassis', w((-30, tv.cy + 26, -b.D)))]
    if letter != 'B': items += [('ESP32', w((b.ESP_X, tv.cy + b.ESP_Y + 6, b.ESP_Z0 + 12))), ('Speaker box', tv_pt(tv, w, (-20 if letter == 'C' else 0, 22, -41))),
                                ('Back of the screen', w((tv.frame[0] + (6 if letter == 'C' else 12), tv.frame[1] + (-6 if letter == 'C' else 14), b.GL - 9)))]
    else: items += [('Speaker box', w((-21, 81, -90))), ('Power switch', w((tv.W / 2 + 9, 73, -38))), ('Volume knob', w((tv.W / 2 + 15, 42, -38)))]
    out('open', label(render(opened, cam, 96), cam, [], items))
    # all parts pulled apart, in the order they go together (everything enters the cabinet from behind)
    elec = ('chassis', 'esp32', 'amp', 'battery', 'charger', 'ports')
    push = dict(cabinet=175, knob=255, volume_knob=255, pot=255, switch=255, switch_disc=255, screen_frame=110, control_panel=110, screen=50, glass=50, mic=72, mic_clip=58, speaker=50, speaker_box=0, rear_housing=-95, amp_clamp=-215, **{f'screen_clamp_{i}': 40 for i in (1, 2, 3, 4)}, **{k: -215 for k in elec})
    off = {k: np.array([0, 0, float(v)]) for k, v in push.items()}
    if not tv.panel:
        off.update(cabinet=np.array([0, 0, 225.]), volume_knob=np.array([75., 0, 225]), pot=np.array([-25., 0, 225]), switch=np.array([60., 0, 225]), switch_disc=np.array([60., 0, 225]), speaker=np.array([0, 0, 15.]), speaker_box=np.array([0, 0, -35.]))
    ex = []; at = {}
    for k, m in [*parts.items(), *comps.items()]:
        if k in skip: continue
        if k.startswith('foot'): m = m.translate((0, -45, 170 if tv.panel else 220)); at[k] = np.array(m.bounding_box()).reshape(2, 3).mean(0); ex.append((m, COL[k])); continue
        q = place(tv, m, off[k]); at[k] = np.array(m.bounding_box()).reshape(2, 3).mean(0) + off[k]; ex.append((q, COL[k]))
    top = lambda k, dx=0, f=.5: w(at[k] + np.array([dx, (parts.get(k) or comps[k]).bounding_box()[4] * f - (parts.get(k) or comps[k]).bounding_box()[1] * f, 0]))
    cam = view([0, ctr[1] - 24, ctr[2] + (20 if tv.panel else 45)], 62, 17, 1900, 2 * math.degrees(math.atan(max(690 if tv.panel else 760, tall * 3.7) / 2 / 1900)), (1800, 1000))
    it = [('Back cover + chassis', top('chassis'), True, 1), ('Rear housing', top('rear_housing', f=.45), True, 0), ('Speaker box', top('speaker_box', f=.0), False, 2), ('Speaker', top('speaker', f=-.45), False, 1),
          ('Screen', top('screen', f=.3), True, 1), ('Screen frame', top('screen_frame', f=.49), True, 0), ('Cabinet', top('cabinet', f=.49), True, 1), ('Knob, switch' if tv.panel else 'Switch, volume knob', w(at['switch']), bool(tv.panel), 0 if tv.panel else 2), ('Two feet', at['foot_left'], False, 0)]
    out('exploded', callouts(render(ex, cam, 96, screen_mat(tv, (0, 0, 50)), floor=False), cam, it))
def tv_pt(tv, w, p):
    return w((tv.spk[0] + p[0], tv.spk[1] + p[1], b.GL + p[2]))

def lineup(shared):
    """All three side by side, at the same scale."""
    objs, screens = [], []
    for name, x in zip(b.LAYOUTS, (-180, -6, 160)):
        tv = b.TV(name); comps = b.components(tv, True); comps['glass'] = glass(tv); COL['glass'] = (.006, .007, .008)
        for k, m in [*b.parts_of(tv, True, shared).items(), *comps.items()]:
            if k in COL: objs.append(((m if k.startswith('foot') else place(tv, m)).translate((x, 0, 0)), COL[k]))
        t = np.eye(4); t[0, 3] = x; screens.append(t @ screen_mat(tv))
    render(objs, view([-8, 78, -50], -16, 12, 1500, 24.5, (1800, 860)), 160, screens).save(os.path.join(OUT, 'lineup.png'))

if __name__ == '__main__':
    shared = dict(frame=b.screen_frame(), clip=b.mic_clip(), knob=b.knob())
    pick = [n for n in b.LAYOUTS if not any(len(a) == 1 for a in sys.argv[1:]) or n[0] in sys.argv[1:]]
    if 'lineup' in sys.argv or len(pick) == 3: lineup(shared)
    if 'lineup' not in sys.argv:
        for n in pick: run(n, shared)
