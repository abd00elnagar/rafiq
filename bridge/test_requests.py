"""Test client for the Rafiq Bridge. Prints every input and output with timings.

Examples (run from the bridge/ folder, using the project venv or any Python with httpx):
  python test_requests.py all                                   # health, chat, tts, transcribe (uses a sample wav)
  python test_requests.py --url https://xxxx.trycloudflare.com all
  python test_requests.py stt --audio my_voice.wav --lang ar    # speech -> text for your own file (wav/mp3/webm/...)
  python test_requests.py chat --text "ازيك" --lang ar
  python test_requests.py tts --text "Hello there" --lang en    # saves tts_out.wav (pcm) or tts_out.mp3
  python test_requests.py voice --audio my_voice.wav --lang en  # whole pipeline: stt -> chat -> tts
  python test_requests.py auth                                  # confirms a request without a key is refused (401)

Key: --key, or env BRIDGE_API_KEY, or bridge/.env.  URL: --url, or env BRIDGE_URL, or http://127.0.0.1:8000
"""
import argparse
import os
import sys
import time
import wave
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "samples"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")   # Arabic output on Windows consoles


def load_key(cli_key):
    if cli_key:
        return cli_key
    if os.getenv("BRIDGE_API_KEY"):
        return os.environ["BRIDGE_API_KEY"]
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("BRIDGE_API_KEY="):
                return line.split("=", 1)[1].strip()
    sys.exit("No API key: use --key, set BRIDGE_API_KEY, or put it in bridge/.env")


class Bridge:
    def __init__(self, url, key):
        self.c = httpx.Client(base_url=url.rstrip("/"), timeout=120)
        self.h = {"X-API-Key": key}

    def _show(self, title, r, t0, body=None):
        ms = (time.perf_counter() - t0) * 1000
        flag = "OK " if r.status_code == 200 else "ERR"
        print(f"[{flag}] {title}  HTTP {r.status_code}  {ms:.0f} ms")
        if body is not None:
            print(body)
        elif r.headers.get("content-type", "").startswith("application/json"):
            print(r.json())
        else:
            print(r.text[:300])
        return r.status_code == 200

    def health(self):
        t = time.perf_counter()
        r = self.c.get("/health", headers=self.h)
        return self._show("GET /health", r, t)

    def auth(self):
        t = time.perf_counter()
        r = self.c.post("/chat", json={"text": "hi"})          # deliberately no key: expect 401
        ok = r.status_code == 401
        print(f"[{'OK ' if ok else 'ERR'}] POST /chat without key -> HTTP {r.status_code} (expected 401)")
        return ok

    def chat(self, text, lang):
        print(f"INPUT : {text}")
        t = time.perf_counter()
        r = self.c.post("/chat", headers=self.h, json={"text": text, "lang": lang})
        ok = self._show("POST /chat", r, t, body=None)
        if ok:
            print(f"OUTPUT: {r.json()['text']}")
            return r.json()["text"]
        return None

    def stt(self, audio_path, lang, model):
        p = Path(audio_path)
        print(f"INPUT : audio file {p.name} ({p.stat().st_size / 1024:.0f} KB), language={lang}, model={model}")
        t = time.perf_counter()
        with p.open("rb") as f:
            r = self.c.post("/transcribe", headers=self.h, files={"audio": (p.name, f)},
                            data={"language": lang, "model": model})
        ok = self._show("POST /transcribe", r, t)
        if ok:
            print(f"OUTPUT: {r.json()['text']!r}")
            return r.json()["text"]
        return None

    def tts(self, text, lang, fmt, out=None):
        print(f"INPUT : {text}")
        t = time.perf_counter()
        r = self.c.post("/tts", headers=self.h, json={"text": text, "lang": lang, "format": fmt})
        ok = self._show("POST /tts", r, t, body=f"OUTPUT: {len(r.content)} bytes of {fmt}" if r.status_code == 200 else None)
        if not ok:
            return False
        if fmt == "pcm":
            out = Path(out or "tts_out.wav")
            with wave.open(str(out), "wb") as w:                  # wrap the raw 16 kHz mono s16le in a WAV so you can play it
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(r.content)
            print(f"        {len(r.content) / 32000:.1f} s of audio saved to {out}")
        else:
            out = Path(out or "tts_out.mp3")
            out.write_bytes(r.content)
            print(f"        saved to {out}")
        return True


def main():
    ap = argparse.ArgumentParser(description="Rafiq Bridge test client", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    ap.add_argument("cmd", choices=["all", "health", "chat", "stt", "tts", "voice", "auth"])
    ap.add_argument("--url", default=os.getenv("BRIDGE_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--key")
    ap.add_argument("--lang", default="en", choices=["ar", "en", "auto"])
    ap.add_argument("--text", default=None)
    ap.add_argument("--audio", default=None, help="audio file for stt/voice")
    ap.add_argument("--model", default="whisper", choices=["whisper", "whisper-turbo"])
    ap.add_argument("--format", default="mp3", choices=["mp3", "pcm"], help="tts output format")
    ap.add_argument("--out", default=None, help="tts output file")
    a = ap.parse_args()

    b = Bridge(a.url, load_key(a.key))
    chat_lang = a.lang if a.lang in ("ar", "en") else "en"
    default_text = "ازيك عامل ايه النهاردة؟" if chat_lang == "ar" else "Hello, how are you today?"
    sample = SAMPLES / ("ar_01_colloquial_salma.wav" if a.lang == "ar" else "en_01_conversational.wav")
    audio = a.audio or str(sample)
    results = {}

    if a.cmd in ("all", "health"):
        results["health"] = b.health()
    if a.cmd in ("all", "auth"):
        results["auth"] = b.auth()
    if a.cmd in ("all", "chat"):
        results["chat"] = b.chat(a.text or default_text, chat_lang) is not None
    if a.cmd in ("all", "tts"):
        results["tts"] = b.tts(a.text or default_text, chat_lang, a.format, a.out)
    if a.cmd in ("all", "stt"):
        results["stt"] = b.stt(audio, a.lang, a.model) is not None
    if a.cmd == "voice":
        heard = b.stt(audio, a.lang, a.model)
        reply = b.chat(heard, chat_lang) if heard else None
        results["voice"] = bool(reply) and b.tts(reply, chat_lang, a.format, a.out)

    if len(results) > 1:
        print("\nSummary: " + ", ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in results.items()))
    sys.exit(0 if all(results.values()) else 1)


if __name__ == "__main__":
    main()
