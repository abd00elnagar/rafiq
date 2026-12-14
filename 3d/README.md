# Rafiq retro TV body

The body for Rafiq: a small 1980s TV shaped like a cube, leaning back 15 degrees so the screen looks up. Approved 2026-12-13.

![The TV](renders/hero.png)

**Status: checked on the computer only, nothing has been printed yet.** No part touches another by accident,
every part is in one piece and fits a 180 x 180 mm bed.

- **Size with stand and knob:** 140 wide x 136 tall x 154 deep (mm). About 730 g with everything in it (estimate).
- **Power:** 18650 battery with a charger, on/off toggle switch. Volume knob under the switch.
- **Board and wiring:** [../PCB/README.md](../PCB/README.md)
- Older designs are in `../archive/`.

Pictures are in `renders/`: `hero`, `front`, `side`, `rear`, `cut` (cut in half), `open` (back off), `exploded`, `ports` and `switch`.

## What is inside

| Part | Where |
|---|---|
| Screen, 3.2 in | behind the frame, sideways, plug on the left seen from the front. Nothing covers it, so hold to talk still works |
| Microphone | in the frame above the screen, behind a 2.2 mm hole |
| Speaker, 53 x 53 mm | left wall, in its own sealed box |
| Circuit board, ESP32, amplifier | on top of the chassis, USB-C at the back (upper hole) |
| Battery holder and charger | under the chassis, charging USB-C at the back (lower hole) |
| Toggle switch, 6 pins, 3 positions | right side, in a round seat |
| Volume pot, 5K, 16 mm type (WH148) | right side, under the switch, with the printed `volume_knob` |
| BOOT and EN | inside, no holes. Pull the back out to reach them |

The back cover and the chassis are one part. Remove 4 screws and the electronics slide out like a drawer.

## Print

The files are in `stl/` and already lie the right way on the bed. Print each once.

| File | Colour | Supports |
|---|---|---|
| cabinet | cream | on |
| rear_housing | cream | on |
| screen_frame, chassis, stand, switch_disc | charcoal | off |
| speaker_box, mic_clip | any | off |
| volume_knob | light grey | off. Flat top on the bed, 0.12 mm layers look best |
| port_test | any | off. A small test piece, not part of the TV |

- **Material:** matte PLA is the easiest and looks best. Use PETG if it will sit in the sun or in a hot car.
- **Settings:** 0.2 mm layers, 3 walls, 15% infill. For `speaker_box` use 4 walls so it stays airtight.
- **Print `port_test` first** (the back end of the chassis) and check that both USB-C ports line up with their openings. See "USB-C openings" below.
- Then `screen_frame`, and try the screen and microphone in it, before the big parts.

## Screws

| Where | Screw | Count |
|---|---|---|
| Screen frame to cabinet | M3x6 + washer | 4 |
| Screen to frame | M3x6 on the right, M2.5x6 + washer on the left (plug side) | 2 + 2 |
| Microphone clip | M2x6 | 2 |
| Speaker box, through the speaker | M3x10 | 4 |
| Circuit board to chassis | M2x6 | 3. The fourth post is under the ESP32 and only supports the board |
| Battery holder to chassis | M3x6 countersunk | 1 |
| Rear housing to cabinet | M3x10 countersunk | 4 |
| Back cover to rear housing | M3x8 countersunk | 4 |
| Stand to cabinet, from below | M3x10 | 4 |

They screw straight into the plastic. Do not use longer ones in the frame or speaker: they would come out of the front.
Also: 4 round rubber feet, 10 mm; a thin strip of foam tape; hot glue.

## Put together

1. Microphone into its pocket, sound hole (the labelled side) to the front, then the clip.
2. Screen onto the frame, then the frame into the cabinet from behind.
3. Foam tape around the edge of the speaker box. Pass the speaker wires through the small hole and seal it with hot glue. Four long screws hold the box and the speaker together.
   The speaker sits on the side wall, so use a small L-shaped hex key and hex-socket screws.
4. Volume pot: push it through from the inside, pins down, its small tab in the small hole, nut outside, then press `volume_knob` on.
5. Switch from the inside, then `switch_disc` in the round seat and the switch's nut on top.
   The disc replaces the big washer. The toothed washer goes inside, between the switch and the wall, if the thread is long enough.
6. Chassis: plug the ESP32 into the circuit board first, slide the board back until the port fills its opening, then 3 screws. Holder underneath, charger slid into its rails the same way, then a 25 mm piece of 1.75 mm filament through the side holes to stop it.
7. Rear housing onto the cabinet, 4 small screws. Then the stand, 4 screws from below: it covers the two lower ones.
8. Connect the wires through the back opening (see `../PCB/README.md`), slide the chassis in, 4 screws.

Changing the battery: 4 back screws, slide the chassis out, the cell is underneath.

## USB-C openings

Each opening is the metal shell of a USB-C port, 8.94 x 3.16 mm, plus 0.2 mm on each side so it can slide in (`USB_PLAY`).
The wall is 1.2 mm thin there, so the port ends 0.4 mm behind the surface and any normal cable plugs in fully.
An opening this tight only works if the port is at the right height. Measure these two before printing:

- **ESP32:** from the top of the circuit board to the underside of the ESP32 board, plugged in. The design uses 11.0 mm (`HEAD`).
- **ESP32, depth:** from the middle of the header pin nearest the USB-C end to the front of the port. The design needs 10.4 mm:
  on the circuit board that pin is 9.4 mm from the edge, and the port should stick out 1.0 mm past the edge (`PORT_OUT`).
  If yours is shorter, the port sits too deep and the cable may not plug in fully.
- **Charger:** how far the port sticks out past its own board. The design uses 1.0 mm.

The board in `../PCB/` fits as it is. Only the ESP32 depth above could call for a change (moving its two sockets a little).

## Closed body

The only openings are the two USB-C ports at the back, the speaker grille on the left side, and the small microphone hole above the screen (without it Rafiq cannot hear).
There are no air vents, so feel the back after 15 minutes of use and while charging the first few times. PLA softens at about 55 °C; print in PETG if it gets warm.

## Volume pot

Buy the **5K** one, linear if there is a choice (marked **B5K**). Sizes are from a maker's drawing of this type (KLS WH148, 15 mm shaft).

Wiring is in `../PCB/README.md`. The sketch still uses a fixed volume, so the knob turns but does nothing until the code reads GPIO34.

- Knob too tight or too loose on the shaft: change `POT_BORE` by 0.1. To line up the pointer, turn the shaft fully left, then press the knob on pointing at the smallest dot.

## Measure before printing the big parts

These sizes are not confirmed:

- Speaker screw spacing: 43 (`SPK_HOLES`)
- Toggle switch: 6.3 hole for its thread (`TOG_HOLE`). At least 5 mm of thread is needed
- Charger board: 18.6 x 23.6 slot (`CHG_W`, `CHG_L`). The body is closed, so its level lights are not visible.
- Screen glass thickness above its board: up to 4.4 (`LCD_T`)

Change a number at the top of `build.py` and run `python build.py` (needs `pip install manifold3d numpy`).
It remakes every file and reports any part that collides. `LEAN` changes the angle, and the stand follows it.
`python render.py` redraws the pictures (also needs `pip install mitsuba pillow`).

The picture on the screen comes from the landscape sketch, `esp32/rafiq_landscape`, which has not been tried on the real screen yet.

## Look at it in OpenSCAD

Open `openscad/tv.scad`: the whole TV put together, in colour.
At the top, `explode = 100` pulls it apart and `cut = true` cuts it in half; press F5 after a change.
It is for looking only. Print the files in `stl/`. After changing `build.py`, run `python openscad_view.py` again.
