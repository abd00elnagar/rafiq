"""Writes openscad/tv.scad: the TV put together, in colour."""
import os
import build as b

OUT = os.path.join(b.HERE, 'openscad')
CREAM, CHAR, GREY = [.93, .88, .76], [.2, .21, .23], [.78, .77, .72]
COL = dict(foot_left=CHAR, foot_right=CHAR, amp_clamp=CHAR, **{f'screen_clamp_{i}': CHAR for i in (1, 2, 3, 4)}, cabinet=CREAM, rear_housing=CREAM, screen_frame=CHAR, control_panel=CHAR, stand=CHAR, chassis=[.3, .31, .34], knob=GREY, volume_knob=GREY, pot=[.8, .7, .4], switch_disc=CHAR, ports=[.8, .81, .83], speaker_box=[.55, .6, .68], mic_clip=[.2, .65, .7],
           screen=[.75, .15, .12], mic=[.45, .25, .8], speaker=[.28, .28, .3], esp32=[.15, .16, .2], amp=[.5, .25, .8], battery=[.2, .6, .9], charger=[.95, .6, .1], switch=[.7, .71, .74], glass=[.03, .03, .04], face=[.3, .9, 1])
ELEC = ('amp_clamp', 'chassis', 'esp32', 'amp', 'battery', 'charger', 'ports')
MOVE = dict(**{f'screen_clamp_{i}': .3 for i in (1, 2, 3, 4)}, cabinet=1.75, knob=2.5, volume_knob=2.5, pot=2.5, switch=2.5, switch_disc=2.5, screen_frame=1.1, control_panel=1.1, screen=.5, glass=.5, face=.5, mic=.72, mic_clip=.58, speaker=.5, speaker_box=0, rear_housing=-.95, stand=1.75, **{k: -2.15 for k in ELEC})

def face():
    """Glass and the idle face, with the numbers of drawFace() in the landscape sketch (320 x 240 pixels)."""
    k = 64.8 / 320; px = lambda x, y: ((x - 160) * k, (120 - y) * k)
    z0, z1 = b.GL + .02, b.GL + .12
    m = [b.plate(*px(40 + cx, 62), 46 * k, 62 * k, 16 * k, z0, z1) for cx in (68, 172)]
    m += [b.cyl(*px(160 + x, 140 + 18 * (1 - (x / 36) ** 2)), z0, z1, 8 * k, n=24) for x in range(-36, 37, 2)]
    g = b.box(b.LCD_X - b.LCD_W / 2, b.LCD_X + b.LCD_W / 2, -b.LCD_H / 2, b.LCD_H / 2, b.GL - 1, b.GL)
    return dict(glass=g, face=b.add(*m))

def main():
    sh = dict(frame=b.screen_frame(), clip=b.mic_clip(), knob=b.knob())
    for name in b.LAYOUTS:
        tv = b.TV(name); h = tv.lift()
        solids = {**b.parts_of(tv, True, sh), **{k: v for k, v in b.components(tv, True).items() if k != 'screws, screen'}}
        solids.update({k: m.translate((*tv.frame, 0)) for k, m in face().items()})
        t = [f'// Rafiq {name}, battery version, put together. For looking only: print the files in ../stl', '// F5 shows it. Change these and press F5 again:',
             'explode = 0;            // 0 = together, 100 = pulled apart', 'cut = false;            // true = cut in half to see inside', 'show_cabinet = true;', 'show_rear_housing = true;', '', '$vpr = [72, 0, -32]; $vpt = [0, 50, 70]; $vpd = 620;',
             f'module part(file, c, m) translate([0, -m * explode * cos({b.LEAN}), m * explode * sin({b.LEAN})]) color(c) rotate([90, 0, 0]) import(str("parts/", file, ".stl"), convexity = 10);',
             'module halved() if (cut) difference() { children(); translate([22, -600, -50]) cube([300, 1200, 500]); } else children();', '']
        for k, m in solids.items():
            b.save(m if k.startswith('foot') else b.lean(m).translate((0, h, 0)), os.path.join(OUT, 'parts', k + '.stl'))
            mv = MOVE.get(k, 0)
            if not tv.panel: mv = {'volume_knob': 0, 'pot': 0, 'switch': 0, 'switch_disc': 0, 'cabinet': 0, 'stand': 0, 'screen_frame': -1.3, 'mic': -1.5, 'mic_clip': -1.65, 'screen': -1.8, **{f'screen_clamp_{i}': -1.9 for i in (1, 2, 3, 4)}, 'glass': -1.8, 'face': -1.8, 'speaker': -2.0, 'speaker_box': -2.0, 'rear_housing': -2.9}.get(k, -4.2)
            if k.startswith('foot'): mv = 0 if not tv.panel else 1.75
            call = f'part("{k}", {COL[k]}, {mv});'
            if k in ('cabinet', 'rear_housing'): call = f'if (show_{k}) halved() ' + call
            elif k in ('screen_frame', 'control_panel'): call = 'halved() ' + call
            t.append(call)
        with open(os.path.join(OUT, 'tv.scad'), 'w') as f: f.write('\n'.join(t) + '\n')
        print(name, len(solids), 'parts')
main()
