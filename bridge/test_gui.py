"""Simple GUI to test the Rafiq Bridge: speech-to-text (mic or file) and text-to-speech.

Run:  python test_gui.py        (needs: pip install requests sounddevice numpy ; tkinter ships with Python)
  - Fill the server URL and key (they are prefilled from bridge/.env when available).
  - "Find server" asks the private ntfy topic for the current tunnel address (needs DISCOVERY_TOPIC in .env).
  - STT: press "Record", speak, press "Stop"  (or "Open audio file...").  The recognised text appears below.
  - TTS: type text, press "Speak".  It plays through your speakers.
  - "Full test" does mic -> text -> LLM reply -> speech in one go.
"""
import hashlib
import hmac
import io
import os
import sys
import threading
import time
import tkinter as tk
import wave
from pathlib import Path
from tkinter import filedialog, ttk

import numpy as np
import requests

try:
    import sounddevice as sd
except Exception:           # GUI still works for files; mic/playback disabled
    sd = None

HERE = Path(__file__).resolve().parent
RATE = 16000


def read_env():
    out = {}
    for f in (HERE.parent / ".env", HERE / ".env"):
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip()
    return out


# ---------------- backend (no GUI code, easy to reuse) ----------------
class Client:
    def __init__(self, url, key):
        self.base, self.h = url.rstrip("/"), {"X-API-Key": key}

    def health(self):
        return requests.get(self.base + "/health", headers=self.h, timeout=20)

    def stt(self, wav_bytes, lang, model="whisper", name="a.wav"):
        t = time.perf_counter()
        r = requests.post(self.base + "/transcribe", headers=self.h, files={"audio": (name, wav_bytes)},
                          data={"language": lang, "model": model}, timeout=120)
        return r, (time.perf_counter() - t) * 1000

    def chat(self, text, lang):
        t = time.perf_counter()
        r = requests.post(self.base + "/chat", headers=self.h, json={"text": text, "lang": lang}, timeout=120)
        return r, (time.perf_counter() - t) * 1000

    def tts(self, text, lang):
        t = time.perf_counter()
        r = requests.post(self.base + "/tts", headers=self.h, json={"text": text, "lang": lang, "format": "pcm"}, timeout=120)
        return r, (time.perf_counter() - t) * 1000


def discover(topic, key):
    """Newest hostname published (HMAC-signed with the API key) on the ntfy topic, or None."""
    r = requests.get(f"https://ntfy.sh/{topic}/raw?poll=1&since=1h", timeout=15)
    found = None
    for line in r.text.splitlines():
        parts = line.strip().split(" ")
        if len(parts) == 3 and parts[0] == "rafiq1":
            sig = hmac.new(key.encode(), f"rafiq1 {parts[1]}".encode(), hashlib.sha256).hexdigest()
            if hmac.compare_digest(sig, parts[2].lower()):
                found = parts[1]
    return found


def to_wav(audio):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(audio.tobytes())
    return buf.getvalue()


def pick_mic():
    if sd is None:
        return None
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and "mic" in d["name"].lower() and "mix" not in d["name"].lower():
            return i
    return sd.default.device[0] if sd.default.device[0] >= 0 else None


# ---------------- GUI ----------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Rafiq Bridge tester")
        self.geometry("760x640")
        env = read_env()
        self.url = tk.StringVar(value=os.getenv("BRIDGE_URL", "http://127.0.0.1:8000"))
        self.key = tk.StringVar(value=env.get("BRIDGE_API_KEY", ""))
        self.topic = env.get("DISCOVERY_TOPIC", "")
        self.lang = tk.StringVar(value="ar")
        self.model = tk.StringVar(value="whisper")
        self.recording = False
        self.chunks, self.stream, self.rec_rate = [], None, RATE
        self.full_mode = False
        self._build()
        self.log("Ready. Check the server first (Health), then Record or Speak.")

    def _build(self):
        pad = {"padx": 6, "pady": 3}
        top = ttk.LabelFrame(self, text="Server"); top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="URL").grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(top, textvariable=self.url, width=62).grid(row=0, column=1, columnspan=3, sticky="we", **pad)
        ttk.Label(top, text="API key").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(top, textvariable=self.key, show="*", width=62).grid(row=1, column=1, columnspan=3, sticky="we", **pad)
        ttk.Button(top, text="Health", command=lambda: self.run(self.do_health)).grid(row=2, column=1, sticky="w", **pad)
        ttk.Button(top, text="Find server", command=lambda: self.run(self.do_find)).grid(row=2, column=2, sticky="w", **pad)
        opt = ttk.Frame(top); opt.grid(row=2, column=3, sticky="e", **pad)
        ttk.Combobox(opt, textvariable=self.lang, values=["ar", "en"], width=4, state="readonly").pack(side="left", padx=3)
        ttk.Combobox(opt, textvariable=self.model, values=["whisper", "whisper-turbo"], width=14, state="readonly").pack(side="left")

        stt = ttk.LabelFrame(self, text="Speech to text"); stt.pack(fill="x", padx=8, pady=4)
        self.rec_btn = ttk.Button(stt, text="● Record", command=self.toggle_record)
        self.rec_btn.pack(side="left", **pad)
        ttk.Button(stt, text="Open audio file...", command=self.open_file).pack(side="left", **pad)
        ttk.Button(stt, text="Full test (mic → text → reply → speech)", command=self.full_test).pack(side="left", **pad)
        self.meter = ttk.Progressbar(stt, length=150, maximum=100); self.meter.pack(side="right", **pad)
        ttk.Label(stt, text="mic level").pack(side="right")
        self.heard = tk.Text(self, height=3, font=("Segoe UI", 12)); self.heard.pack(fill="x", padx=8)

        tts = ttk.LabelFrame(self, text="Text to speech"); tts.pack(fill="x", padx=8, pady=6)
        self.text = tk.Text(tts, height=3, font=("Segoe UI", 12)); self.text.pack(fill="x", padx=6, pady=4)
        self.text.insert("1.0", "أهلا بيك، دا اختبار للصوت")
        ttk.Button(tts, text="Speak", command=lambda: self.run(self.do_tts, self.text.get("1.0", "end").strip())).pack(anchor="w", **pad)

        lf = ttk.LabelFrame(self, text="Log"); lf.pack(fill="both", expand=True, padx=8, pady=6)
        self.out = tk.Text(lf, state="disabled", font=("Consolas", 10), wrap="word")
        self.out.pack(fill="both", expand=True, padx=4, pady=4)

    # ----- helpers -----
    def log(self, msg):
        def w():
            self.out.configure(state="normal"); self.out.insert("end", msg + "\n")
            self.out.see("end"); self.out.configure(state="disabled")
        self.after(0, w)

    def set_heard(self, text):
        def w():
            self.heard.delete("1.0", "end"); self.heard.insert("1.0", text)
        self.after(0, w)

    def run(self, fn, *a):
        threading.Thread(target=self._guard, args=(fn, *a), daemon=True).start()

    def _guard(self, fn, *a):
        try:
            fn(*a)
        except Exception as e:
            self.log(f"ERROR: {e}")

    def client(self):
        return Client(self.url.get(), self.key.get().strip())

    # ----- actions -----
    def do_health(self):
        r = self.client().health()
        self.log(f"HEALTH HTTP {r.status_code}: {r.text[:300]}")

    def do_find(self):
        if not self.topic:
            return self.log("No DISCOVERY_TOPIC in bridge/.env, cannot auto-find. Paste the URL by hand.")
        host = discover(self.topic, self.key.get().strip())
        if not host:
            return self.log("No signed address found (is run_bridge.py running?).")
        self.after(0, lambda: self.url.set("https://" + host))
        self.log(f"Found server: https://{host}")

    def do_stt(self, wav, name="a.wav", then_chat=False):
        c = self.client(); lang = self.lang.get()
        r, ms = c.stt(wav, lang, self.model.get(), name)
        if not r.ok:
            return self.log(f"STT failed: HTTP {r.status_code} {r.text[:200]}")
        j = r.json(); text = j["text"]
        self.set_heard(text)
        self.log(f"STT {ms:.0f} ms ({j.get('audio_seconds')} s audio): {text!r}" + ("" if text else "   <- nothing recognised"))
        if then_chat and text:
            r, ms = c.chat(text, lang)
            if not r.ok:
                return self.log(f"Chat failed: HTTP {r.status_code} {r.text[:200]}")
            reply = r.json()["text"]
            self.log(f"LLM {ms:.0f} ms: {reply}")
            self.do_tts(reply)

    def do_tts(self, text):
        if not text:
            return
        r, ms = self.client().tts(text, self.lang.get())
        if not r.ok:
            return self.log(f"TTS failed: HTTP {r.status_code} {r.text[:200]}")
        pcm = np.frombuffer(r.content, dtype=np.int16)
        self.log(f"TTS {ms:.0f} ms, {pcm.size / RATE:.1f} s of audio")
        if sd is None:
            return self.log("sounddevice not installed: cannot play (pip install sounddevice)")
        sd.play(pcm, RATE); sd.wait()

    def open_file(self):
        p = filedialog.askopenfilename(title="Audio file", filetypes=[("Audio", "*.wav *.mp3 *.ogg *.webm *.m4a *.flac"), ("All", "*.*")])
        if p:
            self.log(f"Sending {Path(p).name} ...")
            self.run(lambda: self.do_stt(Path(p).read_bytes(), Path(p).name))

    def full_test(self):
        self.full_mode = True
        self.toggle_record()

    def toggle_record(self):
        if sd is None:
            return self.log("sounddevice not installed: use 'Open audio file' or pip install sounddevice")
        if not self.recording:
            dev = pick_mic()
            try:
                info = sd.query_devices(dev, "input")
                try:
                    sd.check_input_settings(device=dev, samplerate=RATE, channels=1); self.rec_rate = RATE
                except Exception:
                    self.rec_rate = int(info["default_samplerate"])
                self.chunks = []
                self.stream = sd.InputStream(device=dev, samplerate=self.rec_rate, channels=1, dtype="int16", callback=self._on_audio)
                self.stream.start()
            except Exception as e:
                return self.log(f"Cannot open microphone: {e}")
            self.recording = True
            self.rec_btn.configure(text="■ Stop")
            self.log(f"Recording from: {info['name']} ... speak, then press Stop")
        else:
            self.recording = False
            self.stream.stop(); self.stream.close()
            self.rec_btn.configure(text="● Record")
            audio = np.concatenate(self.chunks)[:, 0] if self.chunks else np.zeros(0, dtype=np.int16)
            if self.rec_rate != RATE and audio.size:
                audio = np.interp(np.linspace(0, 1, int(audio.size * RATE / self.rec_rate)), np.linspace(0, 1, audio.size), audio).astype(np.int16)
            self.meter["value"] = 0
            if audio.size < RATE // 2:
                self.full_mode = False
                return self.log("Too short, try again.")
            a = audio.astype(np.float32); a -= np.median(a)
            rms = float(np.sqrt((a ** 2).mean()))
            self.log(f"Recorded {audio.size / RATE:.1f} s, level rms={rms:.0f}" + ("   <- almost silent: wrong mic or muted?" if rms < 30 else ""))
            full, self.full_mode = self.full_mode, False
            self.run(lambda: self.do_stt(to_wav(audio), "mic.wav", then_chat=full))

    def _on_audio(self, data, frames, t, status):
        self.chunks.append(data.copy())
        level = min(100, float(np.abs(data).mean()) / 40)
        self.after(0, lambda: self.meter.configure(value=level))


if __name__ == "__main__":
    app = App()
    if "--smoke" in sys.argv:           # build the window and close it (used for testing)
        app.after(800, app.destroy)
    app.mainloop()
