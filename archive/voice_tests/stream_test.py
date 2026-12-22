"""Streaming speech-to-text test: your PC mic stands in for the ESP32.

  python archive/voice_tests/stream_test.py                  # Enter, then speak; it notices by itself when you stop
  python archive/voice_tests/stream_test.py --file a.wav     # feed a recording at real speed instead of the mic

Audio goes to Cloudflare's Deepgram Flux while you are still talking (English). The reply then comes from the
normal bridge (/chat and /tts), started here if it is not already running. Needs CLOUDFLARE_ACCOUNT_ID and
CLOUDFLARE_API_TOKEN in bridge/.env. Flux costs 700 neurons per audio minute (about 14 free minutes a day),
so audio is only streamed during a turn.
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import requests
import sounddevice as sd
import websockets
from dotenv import dotenv_values

import launch
import mic_test

HERE = Path(__file__).resolve().parents[2] / "bridge"      # keys and helpers live there
sys.path.insert(0, str(HERE))
RATE = 16000
CHUNK = RATE * 80 // 1000          # samples in 80 ms
MAX_TURN_S = 20                    # never stream longer than this, even if no end of speech is detected
BRIDGE = "http://127.0.0.1:8000"


async def mic_chunks():
    """80 ms blocks from the default microphone."""
    loop, q = asyncio.get_running_loop(), asyncio.Queue()
    with sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK,
                           callback=lambda data, *_: loop.call_soon_threadsafe(q.put_nowait, bytes(data))):
        while True:
            yield await q.get()


async def file_chunks(path):
    """The same blocks from a file, at real speed, followed by silence like an open microphone."""
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-ar", str(RATE), "-ac", "1",
                          "-f", "s16le", "pipe:1"], capture_output=True, check=True).stdout
    step, start, i = CHUNK * 2, time.perf_counter(), 0
    while True:
        chunk = raw[i * step:(i + 1) * step]
        yield chunk.ljust(step, b"\0")
        i += 1
        await asyncio.sleep(max(0, start + i * 0.08 - time.perf_counter()))


async def stream_turn(url, headers, chunks):
    """Send audio while it is being recorded. Returns (text, seconds from last speech to final text)."""
    speech = {"last": None, "floor": None}
    async with websockets.connect(url, additional_headers=headers, open_timeout=10) as ws:

        async def send():
            async for chunk in chunks:
                rms = float(np.sqrt(np.mean(np.square(np.frombuffer(chunk, np.int16).astype(np.float32)))))
                speech["floor"] = rms if speech["floor"] is None else min(speech["floor"], max(rms, 1.0))
                if rms > max(60.0, speech["floor"] * 4):          # rough "you are still talking" marker
                    speech["last"] = time.perf_counter()
                await ws.send(chunk)

        sender = asyncio.create_task(send())
        text = ""
        try:
            async with asyncio.timeout(MAX_TURN_S):
                async for msg in ws:
                    m = json.loads(msg)
                    if m.get("type") == "Error" or m.get("errors"):
                        raise RuntimeError(msg[:300])
                    if m.get("transcript"):
                        text = m["transcript"]
                        print(f"\r  hearing: {text[-90:]:<90}", end="", flush=True)
                    if m.get("event") == "EndOfTurn" and text:
                        break
        except TimeoutError:
            print("\n  (no end of speech detected, stopping)")
        finally:
            sender.cancel()
    wait = time.perf_counter() - speech["last"] if speech["last"] else None
    print()
    return text, wait


def reply(text, key, play):
    s, h = requests.Session(), {"X-API-Key": key}
    t = time.perf_counter()
    r = s.post(BRIDGE + "/chat", headers=h, json={"text": text, "lang": "en"}, timeout=120)
    if not r.ok:
        return print(f"  LLM failed: HTTP {r.status_code} {r.text[:200]}")
    answer = r.json()["text"]
    print(f"  BOT: {answer}   [{(time.perf_counter() - t) * 1000:.0f} ms]")
    t = time.perf_counter()
    r = s.post(BRIDGE + "/tts", headers=h, json={"text": answer, "lang": "en", "format": "pcm"}, timeout=120)
    if not r.ok:
        return print(f"  TTS failed: HTTP {r.status_code} {r.text[:200]}")
    print(f"  TTS   [{(time.perf_counter() - t) * 1000:.0f} ms]")
    if play:
        sd.play(np.frombuffer(r.content, dtype=np.int16), RATE)
        sd.wait()


def start_bridge():
    if launch.api_up():
        return None
    print("starting the local server ...")
    with open(HERE / "run_bridge.log", "w", encoding="utf-8") as out:
        p = subprocess.Popen([sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "8000"],
                             cwd=HERE, env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"),
                             stdout=out, stderr=subprocess.STDOUT)
    end = time.time() + 180
    while not launch.api_up():
        if p.poll() is not None or time.time() > end:
            p.terminate()
            sys.exit(f"the server did not start, see {HERE / 'run_bridge.log'}")
        time.sleep(1)
    return p


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Streaming speech-to-text test")
    ap.add_argument("--file", help="stream this recording instead of the microphone")
    ap.add_argument("--no-play", action="store_true")
    a = ap.parse_args()

    cfg = {**dotenv_values(HERE.parent / ".env"), **dotenv_values(HERE / ".env")}
    account, token = cfg.get("CLOUDFLARE_ACCOUNT_ID"), cfg.get("CLOUDFLARE_API_TOKEN")
    if not account or not token:
        sys.exit("Add CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN to bridge/.env first.")
    url = (f"wss://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/deepgram/flux"
           f"?encoding=linear16&sample_rate={RATE}&eot_threshold=0.5&eot_timeout_ms=2000")
    headers = {"Authorization": f"Bearer {token}"}
    key = mic_test.load_key(None)

    server = start_bridge()
    try:
        while True:
            if not a.file and input("\nPress Enter and speak (q + Enter to quit): ").strip().lower() == "q":
                break
            source = file_chunks(a.file) if a.file else mic_chunks()
            try:
                text, wait = asyncio.run(stream_turn(url, headers, source))
            except Exception as e:
                print(f"  streaming failed: {type(e).__name__}: {str(e)[:300]}")
                if a.file:
                    break
                continue
            took = f"{wait:.2f} s after you stopped" if wait is not None else "time unknown"
            print(f"  YOU (heard): {text!r}   [{took}]")
            if text:
                reply(text, key, not a.no_play)
            if a.file:
                break
    finally:
        if server:
            server.terminate()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nbye")
