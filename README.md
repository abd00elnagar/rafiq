# Rafiq

A voice assistant on an ESP32 with a mic, speaker and screen. It can run in two ways:

```
Live (English):      ESP32  <->  Gemini Live                    no PC needed
Server (ar and en):  ESP32  ->  tunnel  ->  PC bridge  ->  ESP32
```

| | Live | Server |
|---|---|---|
| Sketch | `esp32/rafiq_live` (one-file copy: `esp32/rafiq_send`) | `esp32/rafiq_voice_bridge`, `esp32/rafiq_landscape` |
| Needs | A free Gemini API key | Your PC running the bridge |
| Wait for a reply, measured on a PC | about 0.65 s | 4.4 - 5.8 s |
| Tested on the chip | Not yet | - |

## Live mode

Try it on your PC (put `GEMINI_API_KEY` in `bridge/.env`; hold Space to talk):

```powershell
.venv\Scripts\python.exe bridge\rafiq_sim.py
```

To flash it, follow the notes at the top of `esp32/rafiq_send/rafiq_send.ino`. `python esp32/rafiq_live/build.py`
compiles the sketch with tools installed in `.arduino/`. The key stays on the chip, and on the free tier Google
may use the audio to improve its products.

## Server mode: quick start (Windows)

1. Set up once:
   ```powershell
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```
2. Put your OpenRouter key in `bridge\.env` as `OPENROUTER_API_KEY=...`, and your ngrok
   `NGROK_AUTHTOKEN=...` and `NGROK_DOMAIN=...` (ngrok dashboard > Your Authtoken / Domains).
3. Start the server:
   ```powershell
   .\run.bat
   ```
   (or `make run`). It uses your fixed ngrok link, so the URL never changes, and prints the URL,
   the API key and a self-test result. `.\run.bat --cloudflare` uses a random Cloudflare link instead,
   with no account needed. See [docs/HOSTING.md](docs/HOSTING.md).
4. Flash the device: fill in the "EDIT THESE" lines of
   `esp32/rafiq_voice_bridge/rafiq_voice_bridge.ino` and upload. See [docs/HARDWARE.md](docs/HARDWARE.md).
   **Don't commit the sketch with your passwords filled in.**

## Test without the device

```powershell
.\run.bat --talk --lang en
```

Talk through your PC's mic and speaker. Enter records, Enter stops, `q` quits.

## Layout

| Path | What |
|---|---|
| `bridge/` | Server, launchers, test tools, the Live simulator |
| `esp32/` | Device sketches |
| `docs/` | Documentation |
| `3d/` | The printed TV body: scripts, STL files, pictures, hand wiring |
| `archive/` | Older bodies and boards, the dropped TV circuit board, voice experiments |
| `setup.ps1`, `run.bat`, `run_ngrok.bat`, `Makefile` | Setup and start |

## Docs

- [Server](docs/SERVER.md): how it works, settings, security
- [Hosting](docs/HOSTING.md): Cloudflare and ngrok, start and stop
- [API](docs/API.md): endpoints and test tools
- [Hardware](docs/HARDWARE.md): wiring, flashing, troubleshooting
