# Voice experiments

Kept for the report's speed comparison. The current design is `esp32/rafiq_live` (see the main README).

| Script | What it measured | Text ready or reply started after you stop |
|---|---|---|
| `stream_test.py` | Cloudflare Flux streaming speech-to-text, then the PC bridge | text in 0.4 - 0.9 s |
| `live_test.py` | Gemini Live, the server detecting when you stop | reply in 1.1 - 2.6 s |

Measured on a PC with a few turns each. They need the matching keys in `bridge/.env`.
