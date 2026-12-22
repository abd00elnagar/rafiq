"""Talk to the Rafiq Bridge from this computer's microphone.

HOW TO USE
  1) pip install requests sounddevice numpy          (the project's .venv already has sounddevice + numpy)
  2) python mic_test.py                              # Enter = start recording, Enter again = stop. q = quit
     python mic_test.py --lang en                    # English (default is Arabic)
     python mic_test.py --seconds 4                  # record exactly 4 s instead of pressing Enter to stop
     python mic_test.py --list-devices               # see microphones, then:  --device 9
     python mic_test.py --url https://xxxx.trycloudflare.com --key YOUR_KEY
     python mic_test.py --file voice.wav             # skip the mic, send a file (handy for checking the server)

The key is read from --key, env BRIDGE_API_KEY, or bridge/.env. The URL defaults to http://127.0.0.1:8000
(or env BRIDGE_URL). You will see: how loud your mic was, what Whisper HEARD, what the bot REPLIED, and hear it.
"""
import argparse
import io
import os
import sys
import time
import wave
from pathlib import Path

import numpy as np
import requests
import sounddevice as sd

HERE = Path(__file__).resolve().parent
RATE = 16000

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load_key(cli):
    if cli:
        return cli
    if os.getenv("BRIDGE_API_KEY"):
        return os.environ["BRIDGE_API_KEY"]
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("BRIDGE_API_KEY="):
                return line.split("=", 1)[1].strip()
    sys.exit("No API key. Use --key, set BRIDGE_API_KEY, or keep bridge/.env next to this script.")


def pick_device(wanted):
    if wanted is not None:
        return wanted
    for i, d in enumerate(sd.query_devices()):          # first real microphone
        if d["max_input_channels"] > 0 and "mic" in d["name"].lower() and "mix" not in d["name"].lower():
            return i
    return sd.default.device[0] if sd.default.device[0] >= 0 else None


def record(device, seconds):
    """Returns int16 mono audio at 16 kHz."""
    info = sd.query_devices(device, "input")
    rate = RATE
    try:
        sd.check_input_settings(device=device, samplerate=RATE, channels=1)
    except Exception:
        rate = int(info["default_samplerate"])           # device refuses 16 kHz: record natively, resample below
    chunks = []
    stream = sd.InputStream(device=device, samplerate=rate, channels=1, dtype="int16",
                            callback=lambda data, f, t, s: chunks.append(data.copy()))
    with stream:
        if seconds:
            print(f"  recording {seconds} s ... speak now")
            time.sleep(seconds)
        else:
            print("  recording ... speak, then press Enter to stop")
            input()
    audio = np.concatenate(chunks)[:, 0] if chunks else np.zeros(0, dtype=np.int16)
    if rate != RATE and audio.size:
        x = np.linspace(0, 1, audio.size)
        audio = np.interp(np.linspace(0, 1, int(audio.size * RATE / rate)), x, audio).astype(np.int16)
    return audio


def to_wav(audio):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(audio.tobytes())
    return buf.getvalue()


def meter(audio):
    a = audio.astype(np.float32)
    a -= np.median(a)
    rms = float(np.sqrt((a ** 2).mean())) if a.size else 0.0
    mad = float(np.median(np.abs(a))) if a.size else 0.0
    peak = float(np.abs(a).max()) if a.size else 0.0
    bar = "#" * min(40, int(rms / 80))
    print(f"  mic level: rms={rms:.0f} peak={peak:.0f} activity={mad:.0f}  [{bar:<40}]")
    if rms < 30:
        print("  WARNING: almost silent. Wrong microphone? Try --list-devices and --device N, or check mute/permissions.")
    elif peak >= 32000:
        print("  WARNING: very loud / clipping. Move away from the mic.")
    return rms


def main():
    ap = argparse.ArgumentParser(description="Microphone test for the Rafiq Bridge")
    ap.add_argument("--url", default=os.getenv("BRIDGE_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--key")
    ap.add_argument("--lang", default="ar", choices=["ar", "en"])
    ap.add_argument("--model", default="whisper", choices=["whisper", "whisper-turbo"])
    ap.add_argument("--seconds", type=float, default=0, help="fixed recording length (0 = press Enter to stop)")
    ap.add_argument("--device", type=int, help="input device number (see --list-devices)")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--file", help="send this audio file instead of recording")
    ap.add_argument("--no-play", action="store_true", help="don't play the spoken reply")
    a = ap.parse_args()

    if a.list_devices:
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0:
                print(f"{i:3}  {d['name']}  ({d['default_samplerate']:.0f} Hz)")
        return

    base = a.url.rstrip("/")
    headers = {"X-API-Key": load_key(a.key)}
    s = requests.Session()

    h = s.get(base + "/health", headers=headers, timeout=20)
    print(f"server: HTTP {h.status_code} {h.json() if h.ok else h.text}")
    if not h.ok:
        sys.exit(1)

    device = None if a.file else pick_device(a.device)
    if not a.file:
        print(f"microphone: {sd.query_devices(device)['name'] if device is not None else 'system default'} (device {device})")

    while True:
        if a.file:
            wav = Path(a.file).read_bytes()
        else:
            if input("\nPress Enter to record (q + Enter to quit): ").strip().lower() == "q":
                break
            audio = record(device, a.seconds)
            if audio.size < RATE // 2:
                print("  too short, try again"); continue
            meter(audio)
            wav = to_wav(audio)

        t0 = time.perf_counter()
        r = s.post(base + "/transcribe", headers=headers, files={"audio": ("mic.wav", wav, "audio/wav")},
                   data={"language": a.lang, "model": a.model}, timeout=120)
        if not r.ok:
            print(f"  STT failed: HTTP {r.status_code} {r.text[:200]}")
            if a.file: break
            continue
        j = r.json()
        heard = j["text"]
        print(f"  YOU (heard): {heard!r}   [{(time.perf_counter() - t0) * 1000:.0f} ms, {j.get('engine', 'local')} STT]")
        if not heard:
            print("  nothing recognised (silence or too noisy)")
            if a.file: break
            continue

        t0 = time.perf_counter()
        r = s.post(base + "/chat", headers=headers, json={"text": heard, "lang": a.lang}, timeout=120)
        if not r.ok:
            print(f"  LLM failed: HTTP {r.status_code} {r.text[:200]}")
            if a.file: break
            continue
        reply = r.json()["text"]
        print(f"  BOT: {reply}   [{(time.perf_counter() - t0) * 1000:.0f} ms]")

        t0 = time.perf_counter()
        r = s.post(base + "/tts", headers=headers, json={"text": reply, "lang": a.lang, "format": "pcm"}, timeout=120)
        if not r.ok:
            print(f"  TTS failed: HTTP {r.status_code} {r.text[:200]}")
        else:
            pcm = np.frombuffer(r.content, dtype=np.int16)
            print(f"  TTS: {pcm.size / RATE:.1f} s of audio   [{(time.perf_counter() - t0) * 1000:.0f} ms]")
            if not a.no_play:
                sd.play(pcm, RATE); sd.wait()
        if a.file:
            break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nbye")
