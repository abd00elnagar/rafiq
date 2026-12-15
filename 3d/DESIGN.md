# Rafiq retro TV body: design notes

Approved by the user. Of three layouts (portable, cube, console) the cube was chosen on 2026-12-13. The others are in `../archive/`.

## Goal

A vintage 1980s/90s CRT television look for the Rafiq voice assistant, buildable on a 3D printer.

## Rules

- **Hold the screen to talk.** Touch stays free, so no lens or sheet covers it. The CRT look comes from a recessed screen in a deep curved frame.
- The speaker has its own sealed box, away from the microphone.
- Battery powered with a charger and an on/off toggle switch (6 pins, 3 positions). No new push buttons.
- A volume knob next to the switch: 5K pot, printed push-on knob, engraved dots from small to big.
- Closed body: no vents or tool holes. Only the USB-C ports, the speaker grille and the microphone hole are open.
- USB-C openings are the size of the ports themselves, so the ports sit flush in a thinned back wall.
- No added LEDs. The glowing face is the only light.
- Every part fits a 180 x 180 mm printer bed.

## Design calls

- Lean: 15 degrees, on two wedge feet screwed under the body (`LEAN`).
- Colours: cream body, charcoal frame, back cover and feet, cyan face.
- The chassis is one piece with the back cover. Four screws, and the ESP32, amplifier, battery and charger slide out like a drawer.

## Checks

- No part touches another by accident (computed in `build.py` from stand-ins for the real components).
- Each printed part is one solid piece and fits the bed. The body does not tip when the screen is pressed.
- Not possible on the computer: real fit. That needs the printed parts.
