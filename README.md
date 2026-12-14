# Rafiq

A voice assistant for Arabic (Egyptian) and English. An ESP32 device with a mic, speaker and screen
talks to a server on your PC, which does speech-to-text, the LLM reply and text-to-speech.

```
ESP32  ->  HTTPS tunnel  ->  PC bridge: /transcribe -> /chat -> /tts  ->  ESP32 speaker
```

## Quick start (Windows)

1. Set up once:
   ```powershell
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```
2. Put your OpenRouter key in `bridge\.env` as `OPENROUTER_API_KEY=...`.
3. Start the server:
   ```powershell
   .\run.bat
   ```
   It prints the public URL, the API key and a self-test result.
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
| `bridge/` | Server, launchers, test tools |
| `esp32/` | Device sketch |
| `docs/` | Documentation |
| `3d/` | The printed TV body: scripts, STL files, pictures |
| `PCB/` | Circuit board (KiCad) and wiring for the TV body |
| `archive/` | Older bodies and boards, one model and one picture each |
| `setup.ps1`, `run.bat`, `run_ngrok.bat`, `Makefile` | Setup and start |

## Docs

- [Server](docs/SERVER.md): how it works, settings, security
- [Hosting](docs/HOSTING.md): Cloudflare and ngrok, start and stop
- [API](docs/API.md): endpoints and test tools
- [Hardware](docs/HARDWARE.md): wiring, flashing, troubleshooting
