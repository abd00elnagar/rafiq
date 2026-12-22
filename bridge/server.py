"""Rafiq Bridge: local STT + LLM + TTS server meant to sit behind a Cloudflare Tunnel.

Endpoints (everything except the bare /health needs the X-API-Key header):
  GET  /health      {"status":"ok"} publicly; full details (models, GPU) with a valid key
  POST /transcribe  multipart: audio=<file>, model=whisper|whisper-turbo, language=ar|en|auto
  POST /chat        json: {"messages":[...]} or {"text": "...", "lang": "ar"}  -> OpenRouter
  POST /tts         json: {"text": "...", "lang": "ar", "voice": "optional"}  -> audio/mpeg

Run (from bridge/):  python -m uvicorn server:app --host 127.0.0.1 --port 8000

Security model: the server only listens on 127.0.0.1 (never on the LAN/Internet); Cloudflare Tunnel
dials OUT, so no inbound port is opened on this PC. Auth, size limits and rate limits are enforced in a
middleware BEFORE any request body is read.
"""
import asyncio
import base64
import hashlib
import hmac
import io
import logging
import os
import shutil
import subprocess
import time
import wave
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")          # project .env (OPENROUTER_API_KEY lives here already)
load_dotenv(HERE / ".env", override=True)  # bridge/.env wins

log = logging.getLogger("bridge")

API_KEY = os.getenv("BRIDGE_API_KEY", "").strip()
ALLOWED_ORIGINS = [o.strip() for o in os.getenv(
    "ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o.strip()]
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small").strip()
# fewer threads than cores: other programs on this PC then slow transcription down much less
WHISPER_THREADS = int(os.getenv("WHISPER_THREADS", "4"))
PRELOAD = [m.strip() for m in os.getenv("PRELOAD_MODELS", "whisper").split(",") if m.strip()]
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
BRIDGE_LLM_MODEL = os.getenv("BRIDGE_LLM_MODEL", "google/gemini-3.6-flash").strip()
# Optional online speech recognition (Cloudflare Workers AI free daily allowance). Both set = used for "whisper".
CF_ACCOUNT = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CF_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
CF_STT_MODEL = "@cf/openai/whisper-large-v3-turbo"
CF_TIMEOUT_S = float(os.getenv("CF_TIMEOUT_S", "8"))     # slower than this -> local Whisper

# ---- limits ----
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
MAX_AUDIO_SECONDS = int(os.getenv("MAX_AUDIO_SECONDS", "120"))
MAX_TTS_CHARS = 1500
MAX_CHAT_CHARS = 8000
RATE_PER_MIN = int(os.getenv("RATE_PER_MIN", "30"))          # authenticated requests / IP / minute
FAIL_LIMIT = int(os.getenv("FAIL_LIMIT", "5"))               # bad keys allowed ...
FAIL_WINDOW_S = 300                                          # ... per 5 minutes, then
BLOCK_S = 900                                                # ... blocked for 15 minutes

PROTECTED = {"/transcribe", "/chat", "/tts"}

# name exposed to the frontend -> faster-whisper model size
WHISPER_VARIANTS = {"whisper": WHISPER_MODEL, "whisper-turbo": "large-v3-turbo"}

EG_PROMPT = ("محادثة بالعامية المصرية: السلام عليكم، إزاي حضرتك، عامل إيه، تمام، ماشي، "
             "دلوقتي، عايز، رفيق، علشان، كويس، شكراً، مع السلامة.")
EN_PROMPT = "Conversational voice assistant dialogue: Rafiq, hello, how are you, thank you, goodbye."

TTS_VOICES = {"ar": "ar-EG-ShakirNeural", "en": "en-US-GuyNeural"}
# Arabic voice engine: "namaa" = NAMAA Egyptian voice (much nicer, 5-15 s per reply) with automatic Edge fallback;
# "edge" = Microsoft Edge voices only (fast, but Microsoft sometimes returns no audio). Set BRIDGE_TTS in bridge/.env.
TTS_PROVIDER = os.getenv("BRIDGE_TTS", "namaa").lower().strip()
# English voice: Piper runs fully on this PC (no internet, no quota); falls back to Edge if the voice file is missing.
PIPER_VOICE = HERE / "voices" / (os.getenv("PIPER_VOICE", "en_US-lessac-medium") + ".onnx")
NAMAA_SPACE = "omarelshehy/NAMAA-Egyptian-Voice"
NAMAA_TIMEOUT_S = int(os.getenv("NAMAA_TIMEOUT_S", "45"))      # slower than this -> use Edge for that reply
HF_TOKEN = os.getenv("HF_TOKEN", "").strip() or None
ALLOWED_VOICES = {"ar-EG-ShakirNeural", "ar-EG-SalmaNeural", "ar-SA-HamedNeural",
                  "en-US-GuyNeural", "en-US-JennyNeural", "en-US-ChristopherNeural"}

SYSTEM_PROMPTS = {
    "ar": ("أنت رفيق، مساعد صوتي ودود بتتكلم بالعامية المصرية. ردودك هتتقرا بصوت عالي، "
           "فخليها جملة أو اتنين قصار، من غير markdown أو إيموجي أو رموز، واكتب الأرقام حروف."),
    "en": ("You are Rafiq, a friendly voice assistant. Your replies are read aloud, so answer in "
           "one or two short sentences with no markdown, emojis or symbols, and spell out numbers."),
}

state = {"models": {}, "device": "cpu", "compute": "int8", "errors": {}}
_infer_lock = asyncio.Lock()          # one transcription at a time; CPU inference is already multi-threaded
_net_sem = asyncio.Semaphore(4)       # cap concurrent LLM/TTS calls

# ---- abuse tracking (in-memory) ----
_fails: dict[str, deque] = defaultdict(deque)
_blocked_until: dict[str, float] = {}
_hits: dict[str, deque] = defaultdict(deque)


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "?"
    # Only trust Cloudflare's header when the TCP peer is the local cloudflared process.
    if peer in ("127.0.0.1", "::1"):
        return request.headers.get("cf-connecting-ip", peer)
    return peer


def key_ok(provided: str) -> bool:
    # hash both sides so length differences don't leak and comparison is constant-time
    a = hashlib.sha256(provided.encode()).digest()
    b = hashlib.sha256(API_KEY.encode()).digest()
    return hmac.compare_digest(a, b)


def detect_device() -> tuple[str, str]:
    """CUDA only if CTranslate2 really sees an NVIDIA GPU, otherwise CPU/int8."""
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"


def load_whisper(name: str):
    from faster_whisper import WhisperModel
    size = WHISPER_VARIANTS[name]
    print(f"[bridge] loading {name} ({size}) on {state['device']}/{state['compute']} ...")
    t = time.time()
    m = WhisperModel(size, device=state["device"], compute_type=state["compute"],
                     cpu_threads=WHISPER_THREADS)
    print(f"[bridge] {name} ready in {time.time() - t:.1f}s")
    return m


@asynccontextmanager
async def lifespan(app: FastAPI):
    if len(API_KEY) < 32 or API_KEY.lower().startswith("change-me"):
        raise RuntimeError("BRIDGE_API_KEY must be a random string of 32+ chars. Put it in bridge/.env.")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found on PATH. Install it (see README).")
    if "*" in ALLOWED_ORIGINS:
        print("[bridge] WARNING: ALLOWED_ORIGINS contains '*'. Set it to your frontend URL(s).")
    state["device"], state["compute"] = detect_device()
    for name in PRELOAD:
        if name not in WHISPER_VARIANTS:
            state["errors"][name] = "unknown model name"
            continue
        try:
            state["models"][name] = await asyncio.to_thread(load_whisper, name)
        except Exception as e:  # keep serving even if one model fails (e.g. low RAM)
            state["errors"][name] = str(e)
            print(f"[bridge] FAILED to load {name}: {e}")
    if TTS_PROVIDER == "namaa":   # load the Egyptian voice in the background so the first reply isn't slow
        state["warmup"] = asyncio.create_task(_namaa_warmup())
    if PIPER_VOICE.exists():      # load the English voice once, in the background
        state["piper_warmup"] = asyncio.create_task(_piper_warmup())
    print(f"[bridge] speech recognition: {'Cloudflare ' + CF_STT_MODEL + ' (local fallback)' if CF_ACCOUNT and CF_TOKEN else 'local Whisper'}")
    yield
    state["models"].clear()
    if _cf["client"] is not None:
        await _cf["client"].aclose()
        _cf["client"] = None


# No /docs, /redoc or /openapi.json: don't hand scanners a map of the API.
app = FastAPI(title="Rafiq Bridge", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Auth + abuse limits for protected routes, before any body is read."""
    path = request.url.path
    ip = client_ip(request)
    now = time.time()
    if _blocked_until.get(ip, 0) > now:
        return JSONResponse({"detail": "too many failed attempts, try later"}, status_code=429)

    provided = request.headers.get("x-api-key", "")
    authed = bool(provided) and key_ok(provided)

    if path in PROTECTED:
        if request.method != "POST":
            return JSONResponse({"detail": "method not allowed"}, status_code=405)
        if not authed:
            q = _fails[ip]
            q.append(now)
            while q and q[0] < now - FAIL_WINDOW_S:
                q.popleft()
            if len(q) >= FAIL_LIMIT:
                _blocked_until[ip] = now + BLOCK_S
                log.warning("blocking %s after %d bad keys", ip, len(q))
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        h = _hits[ip]
        while h and h[0] < now - 60:
            h.popleft()
        if len(h) >= RATE_PER_MIN:
            return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
        h.append(now)
        cl = request.headers.get("content-length")
        if cl is None or not cl.isdigit():
            return JSONResponse({"detail": "content-length required"}, status_code=411)
        if int(cl) > MAX_UPLOAD_MB * 1024 * 1024:
            return JSONResponse({"detail": f"body larger than {MAX_UPLOAD_MB} MB"}, status_code=413)
    request.state.authed = authed

    try:
        resp = await call_next(request)
    except Exception:
        log.exception("unhandled error on %s", path)
        resp = JSONResponse({"detail": "internal error"}, status_code=500)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


# Added last = outermost: handles CORS preflight (no key needed) and decorates error responses too.
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["X-API-Key", "Content-Type"], allow_credentials=False, max_age=600)


def decode_to_pcm16k(data: bytes) -> np.ndarray:
    """Decode any container (webm/ogg/mp3/wav/m4a) to 16 kHz mono float32 via ffmpeg (no temp files)."""
    r = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-t", str(MAX_AUDIO_SECONDS), "-i", "pipe:0",
         "-vn", "-ar", "16000", "-ac", "1", "-f", "s16le", "pipe:1"],
        input=data, capture_output=True, timeout=60)
    if r.returncode != 0 or not r.stdout:
        raise HTTPException(400, "could not decode audio")
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def clean_audio(audio: np.ndarray) -> np.ndarray:
    audio = audio - float(np.median(audio))               # remove DC offset (cheap mics)
    ref = float(np.percentile(np.abs(audio), 99.5)) if audio.size else 0.0   # robust "peak": ignores single pops
    if ref > 0.003:                                       # boost quiet recordings, never amplify pure silence
        audio = np.clip(audio * (0.6 / ref), -1.0, 1.0)
    return audio


_cf = {"client": None}              # kept open so each request skips the TLS setup


async def cloudflare_stt(audio: np.ndarray, language: str) -> tuple[str, str]:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((clean_audio(audio) * 32767).astype(np.int16).tobytes())
    body = {"audio": base64.b64encode(buf.getvalue()).decode(), "vad_filter": True,
            "condition_on_previous_text": False}
    if language != "auto":
        body["language"] = language
        body["initial_prompt"] = EG_PROMPT if language == "ar" else EN_PROMPT
    if _cf["client"] is None:
        _cf["client"] = httpx.AsyncClient(timeout=CF_TIMEOUT_S)
    r = await _cf["client"].post(
        f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}/ai/run/{CF_STT_MODEL}",
        json=body, headers={"Authorization": f"Bearer {CF_TOKEN}"})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    res = r.json()["result"]
    lang = (res.get("transcription_info") or {}).get("language") or language
    return res["text"].strip(), lang


def run_whisper(model, audio: np.ndarray, language: str) -> tuple[str, str]:
    audio = clean_audio(audio)
    lang = None if language == "auto" else language
    prompt = EG_PROMPT if lang == "ar" else EN_PROMPT if lang == "en" else None
    segments, info = model.transcribe(
        audio, language=lang, beam_size=1, temperature=(0.0, 0.2),
        vad_filter=True, vad_parameters=dict(min_silence_duration_ms=400, speech_pad_ms=250),
        initial_prompt=prompt, condition_on_previous_text=False,
        no_speech_threshold=0.6, compression_ratio_threshold=2.4)
    return " ".join(s.text.strip() for s in segments).strip(), info.language


@app.get("/test", include_in_schema=False)
def test_page():
    """Browser tester served by the bridge itself (same origin, so no CORS). Contains no secrets: the key is typed in."""
    return HTMLResponse((HERE / "test_page.html").read_text(encoding="utf-8"))


@app.get("/health")
def health(request: Request):
    if not request.state.authed:
        return {"status": "ok"}
    return {
        "status": "ok",
        "loaded_models": sorted(state["models"]),
        "available_models": sorted(WHISPER_VARIANTS),
        "load_errors": state["errors"],
        "device": state["device"],
        "compute_type": state["compute"],
        "gpu_active": state["device"] == "cuda",
        "llm_model": BRIDGE_LLM_MODEL,
        "stt_engine": "cloudflare" if CF_ACCOUNT and CF_TOKEN else "local",
        "llm_configured": bool(OPENROUTER_API_KEY),
    }


@app.post("/transcribe")
async def transcribe(audio: UploadFile = File(...), model: str = Form("whisper"),
                     language: str = Form("ar")):
    if model not in WHISPER_VARIANTS:
        raise HTTPException(400, f"model must be one of {sorted(WHISPER_VARIANTS)}")
    language = language.lower().strip()
    if language not in ("ar", "en", "auto"):
        raise HTTPException(400, "language must be ar, en or auto")
    data = await audio.read()
    if not data:
        raise HTTPException(400, "empty audio upload")

    t0 = time.perf_counter()
    pcm = await asyncio.to_thread(decode_to_pcm16k, data)
    if pcm.size:
        a = np.abs(pcm - np.median(pcm))
        print(f"[bridge] audio {len(pcm)/16000:.2f}s median={np.median(pcm):+.4f} rms={np.sqrt((pcm**2).mean()):.4f} "
              f"max={a.max():.4f} p99.5={np.percentile(a, 99.5):.4f}")
        if os.getenv("DEBUG_SAVE_AUDIO", "0") == "1":
            d = HERE / "debug"; d.mkdir(exist_ok=True)
            (d / f"last_{int(time.time())}.pcm").write_bytes((pcm * 32768).astype(np.int16).tobytes())
            for old_f in sorted(d.glob("last_*.pcm"))[:-5]:
                old_f.unlink(missing_ok=True)
    if model == "whisper" and CF_ACCOUNT and CF_TOKEN and pcm.size:
        try:
            text, lang = await cloudflare_stt(pcm, language)
            ms = round((time.perf_counter() - t0) * 1000)
            print(f"[bridge] STT Cloudflare ok in {ms} ms")
            return {"model": model, "text": text, "language": lang, "engine": "cloudflare",
                    "audio_seconds": round(len(pcm) / 16000, 2), "latency_ms": ms}
        except Exception as e:
            print(f"[bridge] STT Cloudflare failed ({type(e).__name__}: {str(e)[:200]}), using local Whisper")
    async with _infer_lock:
        if model not in state["models"]:  # lazy-load on first use (memory-safe toggle)
            try:
                state["models"][model] = await asyncio.to_thread(load_whisper, model)
            except Exception as e:
                log.error("model %s failed to load: %s", model, e)
                raise HTTPException(503, f"model '{model}' failed to load")
        text, lang = await asyncio.to_thread(run_whisper, state["models"][model], pcm, language)
    return {"model": model, "text": text, "language": lang, "engine": "local",
            "audio_seconds": round(len(pcm) / 16000, 2),
            "latency_ms": round((time.perf_counter() - t0) * 1000)}


class Msg(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")   # clients can't inject system prompts
    content: str = Field(max_length=MAX_CHAT_CHARS)


class ChatIn(BaseModel):
    text: str | None = Field(default=None, max_length=MAX_CHAT_CHARS)
    messages: list[Msg] | None = Field(default=None, max_length=30)
    lang: str = "ar"


@app.post("/chat")
async def chat(body: ChatIn):
    if not OPENROUTER_API_KEY:
        raise HTTPException(503, "LLM is not configured on the server")
    lang = body.lang if body.lang in SYSTEM_PROMPTS else "ar"
    msgs = [m.model_dump() for m in body.messages] if body.messages else (
        [{"role": "user", "content": body.text}] if body.text else None)
    if not msgs:
        raise HTTPException(400, "send either 'text' or 'messages'")
    payload = {
        "model": BRIDGE_LLM_MODEL,          # fixed server-side: a leaked key can't pick pricey models
        "max_tokens": 300,
        "messages": [{"role": "system", "content": SYSTEM_PROMPTS[lang]}] + msgs,
        "reasoning": {"effort": "low"},     # keep voice replies fast
    }
    t0 = time.perf_counter()
    async with _net_sem, httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{OPENROUTER_BASE_URL}/chat/completions", json=payload,
                         headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}",
                                  "X-Title": "Rafiq Bridge"})
    if r.status_code != 200:
        log.error("OpenRouter %s: %s", r.status_code, r.text[:300])
        raise HTTPException(502, f"LLM upstream error {r.status_code}")
    j = r.json()
    return {"model": j.get("model", payload["model"]),
            "text": (j["choices"][0]["message"].get("content") or "").strip(),
            "latency_ms": round((time.perf_counter() - t0) * 1000)}


class TTSIn(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TTS_CHARS)
    lang: str = "ar"
    voice: str | None = None
    format: str = Field(default="mp3", pattern="^(mp3|pcm)$")   # pcm = raw s16le mono 16 kHz (for ESP32/I2S)


_namaa = {"client": None, "blocked_until": 0.0}
_namaa_lock = asyncio.Lock()          # the Hugging Face Space handles one request at a time
_tts_cache: dict = {}                 # (text, format) -> audio bytes: a repeated sentence costs no Hugging Face quota
NAMAA_COOLDOWN_S = int(os.getenv("NAMAA_COOLDOWN_S", "1800"))   # after a quota error, skip NAMAA for this long


def _namaa_get_client():
    if _namaa["client"] is None:
        from gradio_client import Client
        try:
            _namaa["client"] = Client(NAMAA_SPACE, token=HF_TOKEN)
        except TypeError:
            _namaa["client"] = Client(NAMAA_SPACE, hf_token=HF_TOKEN)
    return _namaa["client"]


def _namaa_generate(text: str) -> str:
    """Blocking: ask the NAMAA Egyptian voice (Hugging Face Space) for speech; returns the wav file path."""
    res = _namaa_get_client().predict(
        text_input=text, audio_prompt_path_input=None, exaggeration_input=0.5,
        temperature_input=0.8, seed_num_input=0, cfgw_input=0.5, api_name="/generate_tts_audio")
    return res[0] if isinstance(res, (list, tuple)) else res


async def _namaa_warmup():
    t = time.time()
    try:   # only connects to the Space: it does NOT generate speech, so it uses no GPU quota
        await asyncio.wait_for(asyncio.to_thread(_namaa_get_client), 120)
        print(f"[bridge] NAMAA connected in {time.time() - t:.1f}s (no quota used)")
    except Exception as e:
        print(f"[bridge] NAMAA warm-up failed ({type(e).__name__}: {str(e)[:100]}); Edge fallback stays available")


_piper = {"voice": None}
_piper_lock = asyncio.Lock()          # one load / synthesis at a time


def _piper_load():
    """Blocking. Loading takes seconds (much more on a busy PC), so the voice is kept in memory."""
    if _piper["voice"] is None:
        from piper import PiperVoice
        _piper["voice"] = PiperVoice.load(str(PIPER_VOICE))
    return _piper["voice"]


def _piper_wav(text: str) -> bytes:
    """Blocking: speak text with the local Piper voice and return a wav file."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        _piper_load().synthesize_wav(text, w)
    return buf.getvalue()


async def _piper_warmup():
    try:
        async with _piper_lock:
            await asyncio.to_thread(_piper_load)
        print("[bridge] Piper voice ready")
    except Exception as e:
        print(f"[bridge] Piper warm-up failed ({type(e).__name__}: {str(e)[:100]}); Edge fallback stays available")


@app.post("/tts")
async def tts(body: TTSIn):
    import edge_tts
    if body.voice and body.voice not in ALLOWED_VOICES:
        raise HTTPException(400, f"voice must be one of {sorted(ALLOWED_VOICES)}")
    voice = body.voice or TTS_VOICES.get(body.lang, TTS_VOICES["ar"])
    t0 = time.perf_counter()

    # English: local Piper voice (offline). Any problem falls through to Edge below.
    if body.lang == "en" and not body.voice and PIPER_VOICE.exists():
        try:
            if body.format == "pcm":
                fargs, fmime, frate = ["-ar", "16000", "-ac", "1", "-f", "s16le"], "application/octet-stream", "16000"
            else:
                fargs, fmime, frate = ["-ar", "24000", "-ac", "1", "-f", "mp3"], "audio/mpeg", "24000"
            async with _piper_lock:
                wav = await asyncio.to_thread(_piper_wav, body.text)
            r = await asyncio.to_thread(
                subprocess.run, ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", "pipe:0", *fargs, "pipe:1"],
                input=wav, capture_output=True, timeout=60)
            if r.returncode == 0 and r.stdout:
                ms = round((time.perf_counter() - t0) * 1000)
                print(f"[bridge] TTS Piper (local) ok in {ms} ms ({len(r.stdout)} bytes)")
                return Response(r.stdout, media_type=fmime,
                                headers={"X-Latency-Ms": str(ms), "X-Sample-Rate": frate, "X-TTS-Provider": "piper"})
            print("[bridge] TTS Piper: audio conversion failed, using Edge")
        except Exception as e:
            print(f"[bridge] TTS Piper failed ({type(e).__name__}: {str(e)[:120]}), using Edge")

    # Preferred for Arabic: the NAMAA Egyptian voice. Any failure or slowness falls through to Edge below.
    if TTS_PROVIDER == "namaa" and body.lang == "ar" and not body.voice:
        if body.format == "pcm":
            args, mime, rate = ["-ar", "16000", "-ac", "1", "-f", "s16le"], "application/octet-stream", "16000"
        else:
            args, mime, rate = ["-ar", "24000", "-ac", "1", "-f", "mp3"], "audio/mpeg", "24000"
        ckey = (body.text, body.format)
        if ckey in _tts_cache:
            print("[bridge] TTS NAMAA from cache (no quota used)")
            return Response(_tts_cache[ckey], media_type=mime,
                            headers={"X-Latency-Ms": "0", "X-Sample-Rate": rate, "X-TTS-Provider": "namaa-cache"})
        wait_left = _namaa["blocked_until"] - time.time()
        if wait_left > 0:
            print(f"[bridge] TTS NAMAA paused (quota used up), Edge for the next {wait_left / 60:.0f} min")
        else:
            try:
                async with _namaa_lock:
                    wav_path = await asyncio.wait_for(asyncio.to_thread(_namaa_generate, body.text), NAMAA_TIMEOUT_S)
                r = await asyncio.to_thread(
                    subprocess.run, ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(wav_path), *args, "pipe:1"],
                    capture_output=True, timeout=60)
                if r.returncode == 0 and r.stdout:
                    ms = round((time.perf_counter() - t0) * 1000)
                    print(f"[bridge] TTS NAMAA ok in {ms} ms ({len(r.stdout)} bytes)")
                    if len(_tts_cache) >= 200:
                        _tts_cache.pop(next(iter(_tts_cache)))
                    _tts_cache[ckey] = r.stdout
                    return Response(r.stdout, media_type=mime,
                                    headers={"X-Latency-Ms": str(ms), "X-Sample-Rate": rate, "X-TTS-Provider": "namaa"})
                print("[bridge] TTS NAMAA: audio conversion failed, using Edge")
            except Exception as e:
                msg = str(e)
                if "ZeroGPU" in msg or "quota" in msg.lower():
                    _namaa["blocked_until"] = time.time() + NAMAA_COOLDOWN_S
                    print("[bridge] TTS NAMAA: Hugging Face ZeroGPU quota is used up. Using Edge for "
                          f"{NAMAA_COOLDOWN_S // 60} min (quota resets daily; a different HF_TOKEN gives a fresh one)")
                else:
                    print(f"[bridge] TTS NAMAA failed ({type(e).__name__}: {msg[:120]}), using Edge")

    buf = bytearray()
    last_err = None
    for attempt in range(3):               # edge-tts occasionally returns "No audio was received": retry
        buf.clear()
        try:
            async with _net_sem:
                async for chunk in edge_tts.Communicate(body.text, voice).stream():
                    if chunk["type"] == "audio":
                        buf += chunk["data"]
            if buf:
                break
        except Exception as e:
            last_err = e
        log.warning("TTS attempt %d failed: %s", attempt + 1, last_err)
        await asyncio.sleep(0.4 * (attempt + 1))
    if not buf:
        log.error("TTS failed after retries: %s", last_err)
        raise HTTPException(502, "TTS upstream failed")
    if not buf:
        raise HTTPException(502, "TTS returned no audio")
    out, mime = bytes(buf), "audio/mpeg"
    if body.format == "pcm":
        r = await asyncio.to_thread(
            subprocess.run,
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", "pipe:0", "-ar", "16000", "-ac", "1",
             "-f", "s16le", "pipe:1"], input=out, capture_output=True, timeout=60)
        if r.returncode != 0 or not r.stdout:
            raise HTTPException(502, "audio conversion failed")
        out, mime = r.stdout, "application/octet-stream"
    return Response(out, media_type=mime,
                    headers={"X-Latency-Ms": str(round((time.perf_counter() - t0) * 1000)),
                             "X-Sample-Rate": "16000" if body.format == "pcm" else "24000",
                             "X-TTS-Provider": "edge"})
