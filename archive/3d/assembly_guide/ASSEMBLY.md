# How to put Rafiq together

Every part has its own place and is held by screws. There is no circuit board: the wires go from part to part ([WIRING.md](WIRING.md)).

**Before you print the big parts:** some sizes are still estimates (see the last section). Print `stl/port_test.stl` first and try your ESP32, amplifier and a USB cable in it.

![The whole TV pulled apart](renders/exploded.png)

![The electronics pulled off the chassis](assembly/00_electronics.png)

## Where each part lives

| Part | Its place | Held by |
|---|---|---|
| Microphone | round pocket in the screen frame, above the screen | mic clip, 2 x M2x6 |
| Screen | 4 bosses behind the screen frame, plug pins on the left seen from the front | 2 x M3x6 + 2 x M2.5x6 with washers |
| Speaker | against the grille in the left wall, inside its sealed box | 4 x M3x10 |
| Toggle switch | upper round seat, right wall | its own nut, over `switch_disc` |
| Volume pot | lower seat, right wall | its own nut, then `volume_knob` |
| ESP32 | 4 posts on top of the chassis, USB-C in the upper back hole | 4 x M2x6 |
| Amplifier | 2 posts on top of the chassis, next to the ESP32 | 2 x M2x6 |
| Charger module | two rails under the chassis, USB-C in the lower back hole | 1 x M2x25 across the rails |
| 18650 holder | under the chassis | 1 x M3x6 countersunk |

![The chassis from above](assembly/09_where_top.png)

## What you need

**Printed (10 files in `stl/`, `port_test` is only the trial piece):** cabinet, rear_housing, chassis, screen_frame, mic_clip, speaker_box, stand, switch_disc, volume_knob.

**Screws** (they cut their own thread in the plastic; do not use longer ones):

| Screw | How many | Used for |
|---|---|---|
| M2x6 | 8 | mic clip 2, ESP32 4, amplifier 2 |
| M2x25 | 1 | charger stop |
| M2.5x6 + washer | 2 | screen, plug side |
| M3x6 | 2 | screen, other side |
| M3x6 + washer | 4 | frame into cabinet |
| M3x6 countersunk | 1 | battery holder |
| M3x8 countersunk | 4 | back cover |
| M3x10 | 8 | speaker 4, stand 4 |
| M3x10 countersunk | 4 | rear housing |

Also: 4 rubber feet (10 mm), thin foam tape, hot glue, jumper wires (20 cm), heat-shrink or lever connectors, soldering iron, small screwdrivers, a small L-shaped hex key, a multimeter.

## Step 1. Microphone into the frame

![Step 1](assembly/01_mic.png)

1. Turn the screen frame face down.
2. Drop the microphone into the round pocket, sound hole facing the front (into the frame). Solder or plug its 6 wires first.
3. Lay the clip over it and fasten with 2 x M2x6. Snug, not tight.

## Step 2. Screen onto the frame

![Step 2](assembly/02_screen.png)

1. Lay the screen on the 4 bosses, glass toward the frame, pin strip on the side shown.
2. Plug side: 2 x M2.5x6 with washers. Other side: 2 x M3x6.
3. Turn the screws until they stop, no further. Too tight bends or cracks the screen.

## Step 3. Frame into the cabinet

![Step 3](assembly/03_frame.png)

Put the frame into the cabinet **from behind** and fasten with 4 x M3x6 and washers.

## Step 4. Speaker and its box

![Step 4](assembly/04_speaker.png)

1. Stick foam tape around the edge of the speaker box.
2. Solder two long wires to the speaker. Pass them through the small hole in the box and seal it with hot glue.
3. Speaker against the grille, box over it, 4 x M3x10 through the box and the speaker into the wall. Use the L-shaped key: there is little room.

## Step 5. Volume pot and switch

![Step 5](assembly/05_switch_pot.png)

1. Solder the wires to both parts before fitting them.
2. Pot from the inside, pins down, its small tab in the small hole. Nut outside, then press the knob on.
3. Switch from the inside. Put `switch_disc` in the round seat outside, then the switch's nut on top.

## Step 6. ESP32 onto the chassis

![Step 6](assembly/06_esp32.png)

1. Push the wire plugs onto the ESP32 pins **first** (table in [WIRING.md](WIRING.md)). Test the wiring on the table if you can.
2. Lay the board on the 4 posts, USB-C toward the back cover, port in the upper hole. Bend the wires out to the side under the board.
3. 4 x M2x6.

## Step 7. Amplifier

![Step 7](assembly/07_amp.png)

1. Screw the two speaker wires into the green terminal **first**. You can do this with the chassis lying next to the cabinet.
2. Plug its 5 wires (VIN, GND, DIN, BCLK, LRC).
3. Lay it on its 2 posts, chip side up, terminal toward the speaker. 2 x M2x6.

## Step 8. Battery holder and charger

![Step 8](assembly/08_battery_charger.png)

1. Turn the chassis over. Hold the empty battery holder in place and put 1 x M3x6 countersunk through its floor into the chassis.
2. Slide the charger into the rails, USB-C first, until the port fills the lower back hole.
3. Push 1 x M2x25 through the right rail into the left one. It stops the charger from sliding out when you pull the cable.
4. Solder: holder red to B+, black to B-. Charger 5 V output to the switch and GND (see WIRING.md). **No cell in the holder while soldering.**

## Step 9. Rear housing and stand

![Step 9](assembly/10_housing_stand.png)

1. Rear housing onto the cabinet: 2 x M3x10 countersunk on top, 2 underneath.
2. Stand from below: 4 x M3x10. It covers the two lower screws.
3. Stick the 4 rubber feet on.

## Step 10. Join, test, close

![Step 10](assembly/11_close.png)

1. Finish the wires between the chassis and the front through the back opening.
2. Put the cell in, the right way round. Switch on. Check that the screen lights, the mic hears and the speaker plays.
3. Slide the chassis in without pinching wires. 4 x M3x8 countersunk.

To change the battery: 4 back screws, pull the chassis out, the cell is underneath.

## Still estimates: measure before the final print

The pictures show the design, not your exact parts.

| What | Model uses | Source |
|---|---|---|
| ESP32 mounting holes | 23 across x 48 along, 2.4 wide | photo |
| Amplifier holes | 11.2 apart, 1.8 from the terminal edge, 2.2 wide | photo |
| Screen | 3.2 in board (89 x 55); yours looks like 2.8 in (53 x 75) | not measured |
| Microphone | 14 wide | not measured (you gave 11 x 12) |
| Charger module | 18.6 x 23.6 | not measured |
| 18650 holder | 78.5 x 22.3 x 21.5 | not measured |
| USB-C port depth on the ESP32 | about 10.4 | photo suggests 11 to 12 |

The screen and microphone places (steps 1 to 3) will change once they are measured. Send the numbers and the model gets rebuilt.
