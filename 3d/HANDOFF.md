# Rafiq TV body: notes for whoever finishes the design (15 December 2026)

It has passed computer checks only (parts in one piece, no collisions). Nothing has been printed.

## Files
- `stl/`: parts, already lying the right way. Print `screen_clamp` 4 times, everything else once.
- `build.py`: source of every part. All sizes are at the top. Run `python build.py` (needs `manifold3d`, `numpy`).
- `openscad/tv.scad`: the whole TV put together, for looking only.
- `WIRING.md`: hand wiring, no circuit board.

## Forgiving mounts (new)
| Part | How it is held | Tolerance |
|---|---|---|
| Screen | 4 `screen_clamp` tabs on its top and bottom edges, M2 screws | slides sideways to centre the window |
| Amplifier | lies flat under `amp_clamp`, 2 M2 screws (about M2x8) | board about 1 mm off |
| ESP32 | 4 posts with plus-shaped pilot holes, M2x6 | holes up to 1 mm off in one direction |
| Speaker | slotted holes, looser box | screw spacing 41 to 45, body about 1 mm off |
| Battery holder | slotted screw hole, looser rails | 2 mm along, about 1 mm wide |
| Charger | wider slot (use foam tape), two stop positions | 1 mm wide, 3.5 mm long |
| USB-C openings | 1 mm gap all round | about 0.8 mm off |

Latest change: body walls are 2 mm (were 3), and two feet (`foot_left`, `foot_right`, 2 x M3x10 each) replace the stand, to lower the print cost.

## Sizes
Measured: ESP32 board 51 x 26, screen board 75 x 53 (87 with pins), microphone 12 x 11.

**Everything else is a guess or a catalogue value**, including the screen window (57.6 x 43.2 lit area), screen glass and its height, amplifier board (18 x 17), ESP32 holes (23 x 48), speaker, battery holder, charger, switch and pot.

## Order
The print order was priced at 935 EGP (15 pieces) on 15 December 2026. `screen_clamp` x4, everything else once.
