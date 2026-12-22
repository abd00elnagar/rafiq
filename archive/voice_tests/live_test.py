"""Gemini Live test: talk to the model directly, voice in and voice out. No local server, no Whisper, no Piper.

  python archive/voice_tests/live_test.py                  # Enter, then speak; the reply starts by itself
  python archive/voice_tests/live_test.py --file a.wav     # send a recording at real speed instead of the mic

This is what the ESP32 would do over one WebSocket. Needs GEMINI_API_KEY in bridge/.env (free key from
https://aistudio.google.com/apikey). On the free tier Google may use the audio to improve its products.
"""
import argparse
import asyncio
import base64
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

HERE = Path(__file__).resolve().parents[2] / "bridge"      # keys and helpers live there
sys.path.insert(0, str(HERE))
IN_RATE, OUT_RATE = 16000, 24000          # fixed by the Live API: 16 kHz up, 24 kHz down
CHUNK = IN_RATE * 80 // 1000              # samples in 80 ms
API = "https://generativelanguage.googleapis.com/v1beta/models"
URL = ("wss://generativelanguage.googleapis.com/ws/"
       "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent")
# first one your key can use; GEMINI_LIVE_MODEL in bridge/.env overrides
PREFERRED = ["gemini-live-1", "gemini-4-live", "gemini-3.8-live", "gemini-3.1-flash-live-preview",
             "gemini-2.5-flash-native-audio-preview-12-2025"]
SYSTEM = ("You are Rafiq, a friendly voice assistant. Always speak English. "
          "Answer in one or two short sentences.")


def pick_model(key):
    r = requests.get(API, params={"pageSize": 1000}, headers={"x-goog-api-key": key}, timeout=20)
    if not r.ok:
        sys.exit(f"Google rejected the key: HTTP {r.status_code} {r.json().get('error', {}).get('message', '')[:200]}")
    live = [m["name"].removeprefix("models/") for m in r.json().get("models", [])
            if "bidiGenerateContent" in m.get("supportedGenerationMethods", [])]
    for name in PREFERRED:
        if name in live:
            return name
    sys.exit(f"None of the expected Live models is available. Set GEMINI_LIVE_MODEL to one of: {live}")


async def mic_chunks():
    loop, q = asyncio.get_running_loop(), asyncio.Queue()
    with sd.RawInputStream(samplerate=IN_RATE, channels=1, dtype="int16", blocksize=CHUNK,
                           callback=lambda data, *_: loop.call_soon_threadsafe(q.put_nowait, bytes(data))):
        while True:
            yield await q.get()


async def file_chunks(path):
    """A recording at real speed, followed by silence like an open microphone."""
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-ar", str(IN_RATE), "-ac", "1",
                          "-f", "s16le", "pipe:1"], capture_output=True, check=True).stdout
    step, start, i = CHUNK * 2, time.perf_counter(), 0
    while True:
        yield raw[i * step:(i + 1) * step].ljust(step, b"\0")
        i += 1
        await asyncio.sleep(max(0, start + i * 0.08 - time.perf_counter()))


async def connect(url, key, model):
    ws = await websockets.connect(url, additional_headers={"x-goog-api-key": key}, open_timeout=15,
                                  max_size=None)
    await ws.send(json.dumps({"setup": {
        "model": f"models/{model}",
        "generationConfig": {"responseModalities": ["AUDIO"]},
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "inputAudioTranscription": {},
        "outputAudioTranscription": {}}}))
    first = json.loads(await asyncio.wait_for(ws.recv(), 15))
    if "setupComplete" not in first:
        raise RuntimeError(f"setup refused: {json.dumps(first)[:300]}")
    return ws


async def turn(ws, chunks, speaker):
    """One exchange. The mic is closed as soon as the reply starts, so the model never hears itself."""
    last_speech, floor = None, None

    async def send():
        nonlocal last_speech, floor
        async for chunk in chunks:
            rms = float(np.sqrt(np.mean(np.square(np.frombuffer(chunk, np.int16).astype(np.float32)))))
            floor = rms if floor is None else min(floor, max(rms, 1.0))
            if rms > max(60.0, floor * 4):                      # rough "you are still talking" marker
                last_speech = time.perf_counter()
            await ws.send(json.dumps({"realtimeInput": {"audio": {
                "data": base64.b64encode(chunk).decode(), "mimeType": f"audio/pcm;rate={IN_RATE}"}}}))

    sender = asyncio.create_task(send())
    heard, said, wait, audio_bytes = "", "", None, 0
    try:
        async with asyncio.timeout(40):
            while True:
                content = json.loads(await ws.recv()).get("serverContent", {})
                heard += content.get("inputTranscription", {}).get("text", "")
                said += content.get("outputTranscription", {}).get("text", "")
                for part in content.get("modelTurn", {}).get("parts", []):
                    data = base64.b64decode(part.get("inlineData", {}).get("data", ""))
                    if not data:
                        continue
                    if not sender.done():                       # first piece of the reply
                        wait = time.perf_counter() - last_speech if last_speech else None
                        sender.cancel()
                        await asyncio.gather(sender, return_exceptions=True)
                        await ws.send(json.dumps({"realtimeInput": {"audioStreamEnd": True}}))
                    audio_bytes += len(data)
                    if speaker:                                 # play while the rest is still arriving
                        await asyncio.to_thread(speaker.write, data)
                if content.get("turnComplete") and audio_bytes:
                    break
    finally:
        sender.cancel()
    return heard.strip(), said.strip(), wait, audio_bytes / 2 / OUT_RATE


async def run(a, key, model, url):
    speaker = None
    if not a.no_play:
        speaker = sd.RawOutputStream(samplerate=OUT_RATE, channels=1, dtype="int16")
        speaker.start()
    ws = None
    try:
        while True:
            if not a.file and (await asyncio.to_thread(input, "\nPress Enter and speak (q + Enter to quit): ")
                               ).strip().lower() == "q":
                break
            try:
                if ws is None or ws.state.name != "OPEN":       # idle sessions are closed after about 2 minutes
                    ws = await connect(url, key, model)
                heard, said, wait, secs = await turn(ws, file_chunks(a.file) if a.file else mic_chunks(), speaker)
                took = f"{wait:.2f} s" if wait is not None else "unknown"
                print(f"  YOU (heard): {heard!r}\n  BOT: {said}\n  reply started {took} after you stopped "
                      f"({secs:.1f} s of audio)")
            except TimeoutError:
                print("  no reply within 40 s (did the mic hear you?)")
                ws = None
            except Exception as e:
                print(f"  failed: {type(e).__name__}: {str(e)[:300]}")
                ws = None
            if a.file:
                break
    finally:
        if ws is not None:
            await ws.close()
        if speaker:
            speaker.stop()
            speaker.close()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Gemini Live voice test")
    ap.add_argument("--file", help="send this recording instead of using the microphone")
    ap.add_argument("--no-play", action="store_true")
    a = ap.parse_args()

    cfg = {**dotenv_values(HERE.parent / ".env"), **dotenv_values(HERE / ".env"), **os.environ}
    key = (cfg.get("GEMINI_API_KEY") or "").strip()
    if not key:
        sys.exit("Add GEMINI_API_KEY to bridge/.env first (free key: https://aistudio.google.com/apikey).")
    url = cfg.get("GEMINI_LIVE_URL") or URL                     # override is for offline checks
    model = cfg.get("GEMINI_LIVE_MODEL") or pick_model(key)
    print(f"model: {model}")
    asyncio.run(run(a, key, model, url))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nbye")
