# Wiring by hand (no circuit board)

Every part sits in its own seat in the chassis. The parts are joined with jumper wires, female plugs on the ESP32, amplifier and screen pins.
The connections are the ones from the PCB design in `../PCB/` (checked there by KiCad), so the sketch does not change.

## ESP32 pins

| ESP32 pin | Goes to |
|---|---|
| GPIO 25 | amplifier LRC |
| GPIO 26 | amplifier BCLK |
| GPIO 27 | amplifier DIN |
| GPIO 14 | microphone SD |
| GPIO 33 | microphone WS |
| GPIO 32 | microphone SCK |
| GPIO 34 | volume pot, middle pin |
| GPIO 15 | screen CS |
| GPIO 4 | screen RESET |
| GPIO 2 | screen DC |
| GPIO 23 | screen SDI (MOSI) and T_DIN |
| GPIO 18 | screen SCK and T_CLK |
| GPIO 19 | screen SDO (MISO) and T_DO |
| GPIO 21 | screen T_CS (touch) |
| 5V (VIN) | amplifier VIN, and the **switch** output |
| 3V3 | screen VCC and LED, microphone VDD, pot right pin |
| GND (either of the two) | amplifier GND, screen GND, microphone GND and L/R, pot left pin, charger output - |

Screen pin 14 (T_IRQ) stays empty. Amplifier GAIN and SD stay empty (if there is no sound at all, join SD to 3V3).

Some ESP32 pins must feed more than one place. **Make six small joints** (solder the wires together and cover with heat-shrink, or use a Wago lever connector): 3V3, GND, 5V, GPIO 23 (screen SDI and T_DIN), GPIO 18 (screen SCK and T_CLK) and GPIO 19 (screen SDO and T_DO). Each joint has one wire to the ESP32 pin and the rest to the parts.
The 5V joint goes to the switch output, not straight to the charger, so the switch really turns everything off.

## Parts

| Part | Wires | Where |
|---|---|---|
| Screen, 14 pins | 13 (see above) | female plugs onto the screen's pin strip (the screen board is 87 mm with its pins) |
| Microphone INMP441, 6 pins | VDD to 3V3, GND to GND, L/R to GND, SD, WS, SCK as above | female plugs |
| Amplifier, 7 pins | VIN, GND, DIN, BCLK, LRC | female plugs onto its pins, the chip side faces up |
| Speaker | two wires to the amplifier's screw terminal. Neither goes to GND | screw terminal, do this **before** the amplifier is screwed down |
| Volume pot | left GND, middle GPIO 34, right 3V3 | pins down, seen from the knob side. Solder the wires |
| Toggle switch | the charger's 5V output + to the middle pin, the 5V joint to one end pin of the same row | solder. The switch cuts the 5V |
| Charger | its output + goes to the switch, output - to the GND joint | solder |
| 18650 holder | red to the charger's B+, black to B- | solder |

Use 20 cm wires. The chassis slides out of the back like a drawer, and short wires would stop it.
Leave the speaker and switch wires a little longer: they run through the back opening.

## Order

1. With no battery in: speaker wires onto the amplifier, then the amplifier and ESP32 are screwed down (they are in the 3D README, step 6). Plug the wires on the ESP32 **before** you screw it down, and route them under the board. There are 22 mm under it for the plugs.
2. Screen, microphone, switch and pot go to the joints.
3. Join the holder and the 5V output to the charger. Check with a meter that the output is 5 V and which side is +.
4. Switch on and check, then slide the back in.

**Keep the switch off while a cable is in the ESP32's own USB port,** so the charger and your computer do not feed each other. Charge through the lower port.

The sketch still uses a fixed volume, so the knob turns but changes nothing until the code reads GPIO 34.
