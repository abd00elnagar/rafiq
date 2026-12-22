"""Rafiq on your PC: behaves like esp32/rafiq_live (hold to talk, Gemini Live), with your mic and speaker.

  python bridge/rafiq_sim.py                     # window: hold SPACE or the mouse button, talk, release
  python bridge/rafiq_sim.py --file a.wav        # no window: send a recording as one button press
  (--dump replies.bin saves Google's raw messages, to test the sketch's C++ reader on them)

It sends the same messages as the sketch, but it is not the Arduino code running. Needs GEMINI_API_KEY.
"""
import argparse
import base64
import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import sounddevice as sd
from dotenv import dotenv_values
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

HERE = Path(__file__).resolve().parent
URL = ("wss://generativelanguage.googleapis.com/ws/"
       "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent")
SYSTEM = "You are Rafiq, a friendly voice assistant. Always speak English. Answer in one or two short sentences."
CHUNK = 2560                                  # 80 ms of 16 kHz 16-bit audio


class Rafiq:
    def __init__(self, key, model, speaker=None, dump=None, show=print):
        self.key, self.model, self.speaker, self.dump, self.show = key, model, speaker, dump, show
        self.ws, self.handle = None, ""

    def recv(self, timeout):
        raw = self.ws.recv(timeout=timeout, decode=False)
        if self.dump:
            self.dump.write(len(raw).to_bytes(4, "little") + raw)
        msg = json.loads(raw)
        update = msg.get("sessionResumptionUpdate", {})
        if update.get("newHandle"):
            self.handle = update["newHandle"]
        return msg

    def connect(self):
        self.close()
        self.ws = connect(URL, additional_headers={"x-goog-api-key": self.key}, max_size=None, open_timeout=15)
        self.ws.send(json.dumps({"setup": {
            "model": f"models/{self.model}",
            "generationConfig": {"responseModalities": ["AUDIO"]},
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "realtimeInputConfig": {"automaticActivityDetection": {"disabled": True}},
            "inputAudioTranscription": {}, "outputAudioTranscription": {},
            "contextWindowCompression": {"slidingWindow": {}},
            "sessionResumption": {"handle": self.handle} if self.handle else {}}}))
        if "setupComplete" not in self.recv(15):
            raise RuntimeError("Google did not accept the setup")

    def close(self):
        if self.ws:
            self.ws.close()
            self.ws = None

    def turn(self, chunks, on_state):
        """chunks: an iterator of audio that ends when the button is released."""
        if self.ws is None:
            self.connect()
        send = lambda x: self.ws.send(json.dumps({"realtimeInput": x}))
        send({"activityStart": {}})
        for c in chunks:
            send({"audio": {"data": base64.b64encode(c).decode(), "mimeType": "audio/pcm;rate=16000"}})
        send({"activityEnd": {}})
        released, wait, heard, said, size = time.perf_counter(), None, "", "", 0
        on_state("Thinking...")
        while True:
            content = self.recv(20).get("serverContent", {})
            heard += content.get("inputTranscription", {}).get("text", "")
            said += content.get("outputTranscription", {}).get("text", "")
            for part in content.get("modelTurn", {}).get("parts", []):
                data = base64.b64decode(part.get("inlineData", {}).get("data", ""))
                if not data:
                    continue
                if wait is None:
                    wait = time.perf_counter() - released
                    on_state("Speaking...")
                size += len(data)
                if self.speaker:
                    self.speaker.write(data)
            if content.get("turnComplete"):
                break
        self.show(f"  YOU (heard): {heard.strip()!r}\n  BOT: {said.strip()}\n  reply started "
                  f"{wait if wait is None else round(wait, 2)} s after you let go ({size / 48000:.1f} s of audio)")
        return size


def window(bot):
    import tkinter as tk
    root = tk.Tk()
    root.title("Rafiq simulator")
    root.resizable(False, False)
    cv = tk.Canvas(root, width=640, height=480, bg="black", highlightthickness=0)
    cv.pack()
    state = {"name": "Connecting...", "held": False, "releasing": None}
    audio, jobs = queue.Queue(), queue.Queue()

    def set_state(name):
        state["name"] = name

    def draw():
        cv.delete("all")
        name = state["name"]
        color = {"Listening...": "#00ff00", "Thinking...": "#ffff00"}.get(name, "#00dfff")
        if name.startswith("Error"):
            color = "#ff0000"
        high = {"Listening...": 148, "Thinking...": 84}.get(name, 124)
        for x in (216, 424):
            cv.create_rectangle(x - 46, 124 - high // 2, x + 46, 124 + high // 2, fill=color, outline="")
        if name == "Speaking...":
            open_ = 20 + int(time.time() * 9) % 3 * 16
            cv.create_oval(256, 300 - open_, 384, 300 + open_, fill=color, outline="")
        else:
            cv.create_arc(248, 228, 392, 328, start=200, extent=140, style="arc", outline=color, width=14)
        cv.create_text(320, 440, text=name, fill=color, font=("Segoe UI", 22))
        root.after(60, draw)

    def press(_=None):
        if state["releasing"]:                  # Windows key repeat sends release+press while held
            root.after_cancel(state["releasing"])
            state["releasing"] = None
        if not state["held"] and state["name"] == "Hold to talk":
            while not audio.empty():
                audio.get()
            state["held"] = True
            set_state("Listening...")
            jobs.put("turn")

    def really_release():
        state["held"], state["releasing"] = False, None

    def release(_=None):
        state["releasing"] = root.after(60, really_release)

    def speech():
        while state["held"] or not audio.empty():
            try:
                yield audio.get(timeout=0.1)
            except queue.Empty:
                pass

    def worker():
        with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=CHUNK // 2,
                               callback=lambda d, *_: state["held"] and audio.put(bytes(d))):
            while True:
                try:
                    if bot.ws is None:          # reconnect while idle, so the next press has no wait
                        bot.connect()
                        set_state("Listening..." if state["held"] else "Hold to talk")
                    try:
                        jobs.get(timeout=0.1)
                    except queue.Empty:
                        try:
                            if bot.recv(0).get("goAway") is not None:
                                bot.close()
                        except TimeoutError:
                            pass
                        continue
                    if not bot.turn(speech(), set_state):
                        print("  no reply")
                    set_state("Hold to talk")
                except ConnectionClosed:
                    bot.ws = None
                except Exception as e:
                    print(f"  failed: {type(e).__name__}: {str(e)[:300]}")
                    set_state("Error, retrying")
                    bot.ws = None
                    time.sleep(3)

    for event, fn in (("<KeyPress-space>", press), ("<KeyRelease-space>", release)):
        root.bind(event, fn)
    cv.bind("<ButtonPress-1>", press)
    cv.bind("<ButtonRelease-1>", release)
    threading.Thread(target=worker, daemon=True).start()
    draw()
    root.mainloop()


def main():
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description="Rafiq simulator (Gemini Live)")
    ap.add_argument("--file")
    ap.add_argument("--dump")
    ap.add_argument("--no-play", action="store_true")
    a = ap.parse_args()
    cfg = {**dotenv_values(HERE.parent / ".env"), **dotenv_values(HERE / ".env")}
    if not cfg.get("GEMINI_API_KEY"):
        sys.exit("Add GEMINI_API_KEY to bridge/.env first.")
    speaker = None
    if not a.no_play:
        speaker = sd.RawOutputStream(samplerate=24000, channels=1, dtype="int16")
        speaker.start()
    dump = open(a.dump, "wb") if a.dump else None
    bot = Rafiq(cfg["GEMINI_API_KEY"], cfg.get("GEMINI_LIVE_MODEL") or "gemini-4-live", speaker, dump)
    try:
        if a.file:
            raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", a.file, "-ar", "16000", "-ac",
                                  "1", "-f", "s16le", "pipe:1"], capture_output=True, check=True).stdout

            def held():
                for i in range(0, len(raw), CHUNK):
                    yield raw[i:i + CHUNK]
                    time.sleep(0.08)

            bot.turn(held(), lambda s: None)
        else:
            window(bot)
    finally:
        bot.close()
        if dump:
            dump.close()


if __name__ == "__main__":
    main()
