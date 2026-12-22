# API

Send `X-API-Key: <BRIDGE_API_KEY>` on every request. POSTs must send `Content-Length`.

| Endpoint | Body | Reply |
|---|---|---|
| `GET /health` | none | `{"status":"ok"}`; with a key also models, device and LLM |
| `GET /test` | none | Browser test page (the key is typed into the page) |
| `POST /transcribe` | multipart: `audio` (wav, webm, ogg, mp3, m4a), `model` = `whisper` or `whisper-turbo`, `language` = `ar`, `en`, `auto` | `{"model","text","language","engine","audio_seconds","latency_ms"}` (`engine`: `cloudflare` or `local`) |
| `POST /chat` | JSON: `{"text":"...","lang":"ar"}` or `{"messages":[...],"lang":"en"}` (max 30, `user` and `assistant` only) | `{"model","text","latency_ms"}` |
| `POST /tts` | JSON: `{"text":"...","lang":"ar","voice":null,"format":"mp3"}` (up to 1500 characters) | audio |

`/tts` formats: `mp3`, or `pcm` (raw signed 16-bit mono 16000 Hz, for I2S). Response headers:
`X-Sample-Rate`, `X-Latency-Ms`, `X-TTS-Provider` (`namaa`, `namaa-cache`, `piper`, `edge`).

`voice` (optional, forces Edge TTS): `ar-EG-ShakirNeural`, `ar-EG-SalmaNeural`, `ar-SA-HamedNeural`,
`en-US-GuyNeural`, `en-US-JennyNeural`, `en-US-ChristopherNeural`.

Errors: `400` bad input, `401` wrong key, `405` wrong method, `411` no Content-Length, `413` too large,
`422` invalid fields, `429` rate limit or block, `502` upstream failure, `503` not configured.

## Talk mode (PC mic and speaker)

`.\run.bat --talk` (Arabic) or `.\run.bat --talk --lang en` starts the server on this PC only, with no public
link, and opens the mic test: Enter records, Enter stops, `q` quits. The server stops when you quit.

## Test tools (run with `.venv\Scripts\python.exe`)

| Tool | Use |
|---|---|
| `bridge/test_requests.py all --audio my.wav` | Health, auth, chat, speech and transcription (give it a recording) |
| `bridge/mic_test.py` | Talk to the server with your PC microphone |
| `bridge/test_gui.py` | Window with record and speak buttons |
| `bridge/client_example.js` | Helper for a web frontend |
