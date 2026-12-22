# Server

`bridge/server.py` is a FastAPI app listening on `127.0.0.1:8000`.

## Engines

| Step | Engine | Where it runs | Fallback |
|---|---|---|---|
| Speech to text | Cloudflare `whisper-large-v3-turbo` when its two keys are set, else faster-whisper (`small`) | Online, or your PC (CUDA if present, else CPU) | local faster-whisper |
| Reply | OpenRouter, `google/gemini-3.6-flash` by default | Online | none |
| Arabic speech | NAMAA Egyptian voice (Hugging Face Space) | Online | Edge TTS |
| English speech | Piper `en_US-lessac-medium` | Your PC | Edge TTS |

NAMAA and Piper are used only when the request names no `voice`. Edge TTS is also online.
NAMAA has a daily free quota: when it runs out the server uses Edge for 30 minutes before retrying.
Repeated Arabic sentences are served from an in-memory cache.

## Privacy

Speech recognition is local unless the Cloudflare keys are set; then recordings are sent to Cloudflare. Reply text goes to OpenRouter, and speech text goes to Hugging Face or
Microsoft unless Piper handles it. Recordings are not saved unless `DEBUG_SAVE_AUDIO=1`
(then the last 5 are kept in `bridge/debug/`).

## Settings

The server reads the project `.env`, then `bridge/.env` (which wins).
All settings are listed in `bridge/.env.example`. `BRIDGE_API_KEY` (32+ characters) is required
and is generated for you on first setup.

## Security

- Listens on localhost only. The tunnel connects outward, so no port is opened on your PC or router.
- Everything except `GET /health` and the `GET /test` page needs the `X-API-Key` header.
- 5 wrong keys in 5 minutes blocks that IP for 15 minutes. 30 requests per minute per IP.
- Uploads are capped at 10 MB and 120 seconds. There is no `/docs` or `/openapi.json`.
- The LLM model is fixed on the server, and clients cannot send system prompts.
- Browsers are limited to `ALLOWED_ORIGINS`. This does not stop non-browser clients; the key does.
- Set a spend limit on your OpenRouter key.
- The ESP32 does not verify the server's TLS certificate, so someone on the same WiFi could impersonate it.
