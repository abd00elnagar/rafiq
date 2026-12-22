# Changelog

## 2.0.0 - 2026-12-22

### Added
- Live mode: the ESP32 talks to Gemini Live directly, push-to-talk, without the PC (`esp32/rafiq_live`,
  single-file copy in `esp32/rafiq_send`). Compiles for ESP32 2.0.17; not yet run on a chip.
- PC simulator for Live mode (`bridge/rafiq_sim.py`) and a PC test of the sketch's reply reader.
- Optional Cloudflare `whisper-large-v3-turbo` speech recognition in the server, with local Whisper as fallback.

### Changed
- Server is faster: Whisper uses 4 threads and `beam_size=1`; the Piper voice is loaded once.
- `/transcribe` replies include `engine` (`cloudflare` or `local`).

## 1.0.0

The PC bridge version: Whisper, an OpenRouter model and local or online text-to-speech.
