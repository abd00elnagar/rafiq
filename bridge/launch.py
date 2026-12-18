"""ONE COMMAND to bring the whole Rafiq Bridge up (and tear it down).

    make cloudflare   (or: run.bat --cloudflare, or: python bridge/launch.py)
    The default start (make run / run.bat) is the fixed-link ngrok version, launch_ngrok.py.

What it does, in order:
  1. checks Python packages (installs missing ones) and ffmpeg
  2. creates bridge/.env on first run (random 50-letter API key + private discovery topic); never overwrites an existing key
  3. makes sure cloudflared exists (downloads the official signed binary if it is missing)
  4. stops any previous bridge/tunnel, then starts API + Cloudflare tunnel (auto-restart) + signed URL publishing for the ESP32
  5. waits for the public HTTPS URL, runs a self-test through it (health, auth, chat, tts, stt)
  6. prints the connection card (URL, key, ESP32 lines, test page) and saves it to bridge/CONNECTION.txt

Local test:       --talk [--lang en]   (this PC's mic and speaker, no public link)
Other commands:   --stop   stop everything        --status   show what is running      --no-test   skip the self-test
"""
import argparse
import io
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
import threading
import time
import urllib.request
import wave
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ENV = HERE / ".env"
CARD = HERE / "CONNECTION.txt"
PORT = 8000
CF_DIR = HERE / "tools"
CF_EXE = CF_DIR / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
CF_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/" + (
    "cloudflared-windows-amd64.exe" if os.name == "nt" else "cloudflared-linux-amd64")


def say(msg=""):
    print(msg, flush=True)


def step(n, msg):
    say(f"\n[{n}/6] {msg}")


# ---------------------------------------------------------------- helpers
def read_env(path):
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def set_env(key, value):
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    for i, line in enumerate(lines):
        if line.split("=", 1)[0].strip() == key and not line.lstrip().startswith("#"):
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")


def cfg():
    return {**read_env(ROOT / ".env"), **read_env(ENV)}


def run_quiet(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


# ---------------------------------------------------------------- 1. dependencies
def ensure_packages():
    need = {"fastapi": "fastapi", "uvicorn": "uvicorn", "multipart": "python-multipart", "dotenv": "python-dotenv",
            "httpx": "httpx", "faster_whisper": "faster-whisper", "edge_tts": "edge-tts", "numpy": "numpy",
            "requests": "requests", "sounddevice": "sounddevice", "piper": "piper-tts", "gradio_client": "gradio_client"}
    missing = []
    for mod, pkg in need.items():
        try:
            __import__(mod)
        except Exception:
            missing.append(pkg)
    if missing:
        say(f"  installing: {', '.join(missing)} (first run only, can take a few minutes)")
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", *missing])
        if r.returncode:
            sys.exit("  [!] pip install failed. Run it by hand: pip install -r bridge/requirements.txt")
    say("  python packages: OK")


def ensure_ffmpeg():
    if shutil.which("ffmpeg"):
        say("  ffmpeg: OK")
        return
    # winget installs it outside PATH of already-open shells: look there
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    for exe in base.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe") if base.exists() else []:
        os.environ["PATH"] = str(exe.parent) + os.pathsep + os.environ["PATH"]
        say(f"  ffmpeg: OK ({exe.parent})")
        return
    sys.exit("  [!] ffmpeg not found. Install it once:  winget install Gyan.FFmpeg   (then run again)")


# ---------------------------------------------------------------- 2. .env
def ensure_env():
    if not ENV.exists():
        example = HERE / ".env.example"
        ENV.write_text(example.read_text(encoding="utf-8") if example.exists() else "", encoding="utf-8")
        say("  created bridge/.env")
    c = read_env(ENV)
    if len(c.get("BRIDGE_API_KEY", "")) < 32 or c.get("BRIDGE_API_KEY", "").startswith("change"):
        set_env("BRIDGE_API_KEY", "".join(secrets.choice(string.ascii_letters) for _ in range(50)))
        say("  generated a new 50-letter API key")
    if not c.get("DISCOVERY_TOPIC") or "change-me" in c.get("DISCOVERY_TOPIC", ""):
        set_env("DISCOVERY_TOPIC", "rafiq-" + secrets.token_hex(12))
        say("  generated a private discovery topic")
    c = cfg()
    if not c.get("OPENROUTER_API_KEY"):
        say("  [!] OPENROUTER_API_KEY not found (project .env or bridge/.env): /chat will fail until you add it")
    say("  .env: OK")


# ---------------------------------------------------------------- 3. cloudflared
def ensure_cloudflared():
    if CF_EXE.exists():
        say("  cloudflared: OK")
        return
    if shutil.which("cloudflared"):
        say("  cloudflared: OK (from PATH)")
        return
    say("  downloading cloudflared from the official Cloudflare release ...")
    CF_DIR.mkdir(exist_ok=True)
    tmp = CF_EXE.with_suffix(".part")
    urllib.request.urlretrieve(CF_URL, tmp)
    tmp.replace(CF_EXE)
    if os.name != "nt":
        CF_EXE.chmod(0o755)
    say("  cloudflared: downloaded")


# ---------------------------------------------------------------- 4. start / stop
def stop_all(quiet=False):
    """Stop the API on port 8000, either supervisor, and the Cloudflare or ngrok tunnel that points at it."""
    killed = 0
    if os.name == "nt":
        ps = (
            "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and ( "            "$_.CommandLine -match 'run_bridge(_ngrok)?\\.py' -or $_.CommandLine -match 'uvicorn server:app' -or "
            "($_.Name -eq 'cloudflared.exe' -and $_.CommandLine -match 'localhost:8000') -or "
            "($_.Name -eq 'ngrok.exe' -and $_.CommandLine -match ' http 8000 ') ) } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force; $_.ProcessId }")
        r = run_quiet(["powershell", "-NoProfile", "-Command", ps])
        killed = len([x for x in r.stdout.split() if x.isdigit()])
    else:
        for pat in (r"run_bridge(_ngrok)?\.py", "uvicorn server:app", "cloudflared tunnel.*localhost:8000", "ngrok http 8000"):
            killed += run_quiet(["pkill", "-f", pat]).returncode == 0
    if not quiet:
        say(f"  stopped {killed} process(es)" if killed else "  nothing was running")
    time.sleep(1.5)


def api_up():
    try:
        import httpx
        return httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=3).status_code == 200
    except Exception:
        return False


def status():
    c = cfg()
    say(f"local API  : {'RUNNING' if api_up() else 'not running'}  (http://127.0.0.1:{PORT})")
    if CARD.exists():
        say("last card :")
        say(CARD.read_text(encoding="utf-8"))
    else:
        say("no connection card yet: run  make run")
    return 0 if api_up() else 1


# ---------------------------------------------------------------- 5. self-test
def self_test(base, key):
    import httpx
    import numpy as np
    H = {"X-API-Key": key}
    res = []

    def check(name, ok, info=""):
        res.append((name, ok, info))
        say(f"  [{'PASS' if ok else 'FAIL'}] {name} {info}")
        return ok

    # a fresh quick tunnel needs a little time before its DNS name resolves
    ok = False
    for _ in range(45):
        try:
            ok = httpx.get(base + "/health", timeout=8).status_code == 200
            if ok:
                break
        except Exception:
            pass
        time.sleep(2)
    if not check("public /health (tunnel reachable)", ok):
        return res
    r = httpx.post(base + "/chat", json={"text": "hi"}, timeout=20)
    check("auth: request without key is rejected", r.status_code == 401, f"(HTTP {r.status_code})")
    try:
        t = time.time()
        r = httpx.post(base + "/chat", headers=H, json={"text": "Say hello in three words.", "lang": "en"}, timeout=90)
        check("POST /chat (LLM)", r.status_code == 200 and bool(r.json().get("text")), f"({time.time() - t:.1f}s) {r.json().get('text', r.text)[:60]!r}")
        t = time.time()
        r = httpx.post(base + "/tts", headers=H, json={"text": "hello there", "lang": "en", "format": "pcm"}, timeout=90)
        pcm = np.frombuffer(r.content, dtype=np.int16) if r.status_code == 200 else np.zeros(0, np.int16)
        check("POST /tts (speech)", pcm.size > 8000, f"({time.time() - t:.1f}s, {pcm.size / 16000:.1f}s of audio)")
        if pcm.size:
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm.tobytes())
            t = time.time()
            r = httpx.post(base + "/transcribe", headers=H, files={"audio": ("t.wav", buf.getvalue())},
                           data={"language": "en", "model": "whisper"}, timeout=120)
            txt = r.json().get("text", "") if r.status_code == 200 else r.text[:80]
            check("POST /transcribe (STT)", "hello" in txt.lower(), f"({time.time() - t:.1f}s) heard {txt!r}")
    except Exception as e:
        check("API calls", False, str(e)[:100])
    return res


def card(host, key, topic, results):
    base = f"https://{host}"
    tests = "\n".join(f"  [{'PASS' if ok else 'FAIL'}] {n} {i}" for n, ok, i in results) if results else "  (self-test skipped)"
    return f"""
=====================================================================
  RAFIQ BRIDGE IS LIVE
=====================================================================
  Public URL   : {base}
  API key      : {key}
  Browser test : {base}/test        (type the key in the page)
  Local URL    : http://127.0.0.1:{PORT}
  Discovery    : ntfy.sh/{topic}   (ESP32 finds the URL by itself)

  Self-test:
{tests}

  ESP32 (rafiq_voice_bridge.ino) - only needed if the URL never worked before; it auto-discovers afterwards:
    #define BRIDGE_KEY        "{key}"
    #define DISCOVERY_TOPIC   "{topic}"
    #define BRIDGE_HOST_DEFAULT "{host}"

  Python GUI tester (any computer):
    set BRIDGE_URL={base}   then   python bridge/test_gui.py

  curl:
    curl -H "X-API-Key: {key}" {base}/health

  Stop everything: Ctrl+C here, or  make stop
=====================================================================
"""


# ---------------------------------------------------------------- local talk mode
def talk(lang):
    """Test with this PC's microphone and speaker: local server only, no tunnel, nothing published."""
    say("=== Rafiq talk mode (this PC only, no public link) ===")
    ensure_packages(); ensure_ffmpeg(); ensure_env()
    server = None
    if api_up():
        say("  using the server that is already running")
    else:
        say("  starting the local server (loading the speech model) ...")
        log = HERE / "run_bridge.log"
        with open(log, "w", encoding="utf-8") as out:
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", str(PORT)],
                cwd=HERE, env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"),
                stdout=out, stderr=subprocess.STDOUT)
    try:
        if server:
            end = time.time() + 600          # the first run downloads the speech model
            while not api_up():
                if server.poll() is not None or time.time() > end:
                    say(f"  [!] the server did not start. See {log}")
                    return 1
                time.sleep(1)
            say(f"  server ready (its messages go to {log})")
        return subprocess.run([sys.executable, str(HERE / "mic_test.py"), "--lang", lang,
                               "--url", f"http://127.0.0.1:{PORT}"]).returncode
    except KeyboardInterrupt:
        return 0
    finally:
        if server and server.poll() is None:
            server.terminate()
            say("Local server stopped.")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Start the whole Rafiq Bridge with one command")
    ap.add_argument("--stop", action="store_true", help="stop the API, the tunnel and the supervisor")
    ap.add_argument("--status", action="store_true", help="show whether it is running and the last connection card")
    ap.add_argument("--no-test", action="store_true", help="skip the self-test")
    ap.add_argument("--talk", action="store_true", help="test with this PC's mic and speaker (no public link)")
    ap.add_argument("--lang", default="ar", choices=["ar", "en"], help="language for --talk")
    a = ap.parse_args()
    if a.talk:
        return talk(a.lang)
    if a.stop:
        say("Stopping the Rafiq Bridge ...")
        stop_all()
        return 0
    if a.status:
        return status()

    say("=== Rafiq Bridge launcher ===")
    step(1, "Checking dependencies")
    ensure_packages(); ensure_ffmpeg()
    step(2, "Checking configuration (.env)")
    ensure_env()
    step(3, "Checking the tunnel program")
    ensure_cloudflared()
    step(4, "Stopping any previous instance, starting the server + tunnel")
    stop_all(quiet=True)
    if CARD.exists():
        CARD.unlink()
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen([sys.executable, str(HERE / "run_bridge.py")], cwd=HERE, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    state = {"host": None}
    c = cfg()
    key, topic = c["BRIDGE_API_KEY"], c.get("DISCOVERY_TOPIC", "")

    def finish(host):
        step(5, "Waiting for the public URL and running the self-test")
        results = [] if a.no_test else self_test(f"https://{host}", key)
        text = card(host, key, topic, results)
        CARD.write_text(text, encoding="utf-8")
        step(6, "Done")
        say(text)

    try:
        for line in proc.stdout:
            line = line.rstrip()
            m = re.search(r"https://([a-z0-9-]+\.trycloudflare\.com)", line)
            if m and "PUBLIC URL" in line:
                if state["host"] != m.group(1):
                    state["host"] = m.group(1)
                    threading.Thread(target=finish, args=(m.group(1),), daemon=True).start()
                continue
            if "GET /health" in line or not line:
                continue
            say("  | " + line)
    except KeyboardInterrupt:
        pass
    finally:
        say("\nShutting down ...")
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except Exception:
                proc.kill()
        stop_all(quiet=True)
        say("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
