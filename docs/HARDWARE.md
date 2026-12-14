# Rafiq hardware

Main sketch: `esp32/rafiq_voice_bridge/rafiq_voice_bridge.ino`

This page is the breadboard setup. For the finished TV body, with its circuit board, see [PCB/README.md](../PCB/README.md).

## Parts

| Part | Model |
|---|---|
| Board | ESP32 Dev Module (2.4 GHz WiFi) |
| Microphone | INMP441 (check against your module) |
| Amplifier + speaker | MAX98357A (check against your module) |
| Screen + touch | 240x320 ILI9341 + XPT2046 (check against your module) |
| Button | The on-board BOOT button |

## Microphone (INMP441)

Pins match the sketch. It enables the ESP32's pull-down on GPIO 14, so an unconnected SD line reads 0.

| Mic pin | ESP32 pin |
|---|---|
| VDD | 3V3 (not 5V) |
| GND | GND |
| SCK | GPIO 32 |
| WS | GPIO 33 |
| SD | GPIO 14 |
| L/R | GND |

## Amplifier (MAX98357A)

Pins match the sketch.

| Amp pin | ESP32 pin |
|---|---|
| VIN | 5V (VIN) |
| GND | GND |
| BCLK | GPIO 26 |
| LRC | GPIO 25 |
| DIN | GPIO 27 |
| GAIN | not connected |
| SD | not connected. If there is no sound at all, connect it to 3V3 |
| + / - | the two speaker wires (neither goes to GND) |

## Button

BOOT, GPIO 0. No wiring needed.

## Screen and touch

> **Not confirmed.** These pins are set in the TFT_eSPI library's `User_Setup.h`, not in the sketch,
> and that file is not in this repo. The layout below is a suggestion for wiring from scratch.
> If your screen already works, keep your wiring and record it here.

| Screen pin | ESP32 pin | `User_Setup.h` |
|---|---|---|
| VCC, LED | 3V3 | |
| GND | GND | |
| SDI (MOSI), T_DIN | GPIO 23 | `#define TFT_MOSI 23` |
| SDO (MISO), T_DO | GPIO 19 | `#define TFT_MISO 19` |
| SCK, T_CLK | GPIO 18 | `#define TFT_SCLK 18` |
| CS | GPIO 15 | `#define TFT_CS 15` |
| DC (RS) | GPIO 2 | `#define TFT_DC 2` |
| RESET | GPIO 4 | `#define TFT_RST 4` |
| T_CS | GPIO 21 | `#define TOUCH_CS 21` |

`User_Setup.h` also needs:

```cpp
#define ILI9341_DRIVER
#define LOAD_FONT4                  // the status text under the face uses font 4
#define SPI_FREQUENCY       40000000
#define SPI_TOUCH_FREQUENCY  2500000
```

Usual location: `Documents\Arduino\libraries\TFT_eSPI\User_Setup.h`

GPIO 2 and GPIO 15 are boot strapping pins. If uploading fails with the screen connected,
disconnect DC (GPIO 2) and try again.

## Software needed to flash

Fill in the "EDIT THESE" lines at the top of the sketch: WiFi, `BRIDGE_KEY` and `DISCOVERY_TOPIC`
(both from `bridge/.env`), and the server address. Do not commit them.

- Arduino board package: esp32 2.0.17
- Libraries: TFT_eSPI, ArduinoJson 7
- Serial Monitor: 115200 baud, "Newline"

## Testing the hardware

Open the Serial Monitor at 115200 with "Newline", then:

1. At power-on you should hear a beep. That checks the amplifier and speaker.
2. The screen then shows "TALK NOW...". Talk or clap while it scans the microphone.
3. Type `beep` to replay the tone, `mic` to scan the microphone again, `wifi` for signal strength,
   `host` for the server address, or any sentence to skip speech-to-text.

## Troubleshooting

| Problem | Check |
|---|---|
| No sound | Amp VIN on 5V, then amp SD to 3V3 |
| "Mic silent" | VDD on 3V3, GND, L/R fixed on GND or 3V3, SD wire on GPIO 14, solder joints |
| Cannot connect to the server | Type `wifi` (weaker than -80 dBm is a problem) and check the bridge is running |
| Listens by itself, or touch does nothing | Touch wiring and `TOUCH_CS`. Use the BOOT button meanwhile |
