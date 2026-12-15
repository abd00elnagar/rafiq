# Rafiq TV circuit board and wiring

KiCad 10 project `rafiq_tv`. It is the battery board with one thing added: the **VOL** plug for the volume pot (GPIO34).
KiCad's checks on 2026-12-14: 0 electrical rule errors, 0 board rule errors, 0 unconnected, board matches the schematic.
It has not been made or tested as a real board yet.

| File | What |
|---|---|
| `rafiq_tv.kicad_*` | the project: schematic and board (50 x 58 mm, 2 layers, four M2 holes) |
| `rafiq_tv_board.png`, `.pdf`, `rafiq_tv_schematic.pdf` | pictures |
| `wiring.png` | what plugs into what |
| `rafiq_tv_gerber.zip` | factory files to upload when ordering: 2 layers, 1.6 mm |

**Before ordering:** measure your ESP32, from the middle of the pin nearest its USB-C port to the front of the port.
The TV needs 10.4 mm (see `../../../3d/README.md`). If yours differs, the two ESP32 sockets move by the difference.

![Wiring](wiring.png)

## On the board

Plug the ESP32 into its two sockets (USB-C toward the "USB v" mark) and the MAX98357A amplifier into AMP, speaker terminal toward "SPK SIDE >".
**The amplifier goes in upside down, chip side facing the board,** because its pins point up from the chip side. Its VIN pin goes to the hole marked VIN.
Screw the speaker wires in first: the screws are out of reach once it is plugged in. Do not use an amplifier whose pins point down, it would get 5 V on the wrong pin.
No capacitor on this board: the 470 uF capacitor was removed, to match the breadboard circuit.

## Cables

| Board plug | Goes to | Wires | Cable |
|---|---|---|---|
| SCREEN (socket) | screen | 14, same order, 1 = VCC; pin 14 stays empty | male to female |
| MIC | INMP441 | 6: 3V3, GND, SD, WS, SCK, L/R, matched by name | female to female |
| VOL | volume pot | 3: G left pin, 34 middle, 3V right (pins down, seen from the knob side) | female at the board, soldered at the pot |
| SW | toggle switch | 2: one to the middle pin, one to both end pins of the same row | female at the board, soldered at the switch |
| PWR | charger's 5 V output | 2: + and -, do not swap | female at the board, soldered at the charger |
| amp screw terminal | speaker | 2 | the speaker's own wires |

The 18650 holder's two wires go to the charger's B+ and B- pads.

Use 20 cm wires. The back cover slides out like a drawer with the board on it, and short wires would stop it.
Pass the speaker wires through the hole in the speaker box and seal it with hot glue.

## Order of wiring

1. With no battery in: screen, mic, switch, pot, speaker.
2. Solder the holder and the 5 V output to the charger. Check with a meter that the output is 5 V and which side is +, then connect PWR.
3. Switch on, check, then slide the back in.

**Keep the switch off while a cable is in the ESP32's own USB port,** so the charger and your computer do not feed each other.
Charge through the lower port.

## Not done yet

The sketch still uses a fixed volume, so the knob turns but changes nothing until the code reads GPIO34.

## Status

The PCB came out too expensive, so the TV is now wired by hand instead: see `../../../3d/WIRING.md`. This board is kept only as a fallback. The 3D model no longer has the seats for it.
