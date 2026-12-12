"""One-command launcher for the Rafiq Bridge: API + Cloudflare Tunnel + automatic URL publishing.

  python run_bridge.py

What it does
  1. starts the API on 127.0.0.1:8000 (restarts it if it dies)
  2. starts a Cloudflare quick tunnel (restarts it if it dies; the https URL changes each time)
  3. publishes the current tunnel host, SIGNED with HMAC-SHA256 using BRIDGE_API_KEY, to your private ntfy.sh topic
     (DISCOVERY_TOPIC in bridge/.env) every 5 minutes and whenever it changes, so the ESP32 finds the new URL
     by itself. Only the hostname + signature are published, never the key. An empty DISCOVERY_TOPIC disables this.
"""
import hashlib
import hmac
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
cfg = {**dotenv_values(HERE.parent / ".env"), **dotenv_values(HERE / ".env")}
KEY = (cfg.get("BRIDGE_API_KEY") or "").strip()
TOPIC = (cfg.get("DISCOVERY_TOPIC") or "").strip()
PORT = 8000
REPUBLISH_S = 300
if len(KEY) < 32:
    sys.exit("BRIDGE_API_KEY missing or too short in bridge/.env")

CF = HERE / "tools" / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
CF_CMD = str(CF) if CF.exists() else "cloudflared"

state = {"host": None, "stop": False}
lock = threading.Lock()


def sign(host: str) -> str:
    return hmac.new(KEY.encode(), f"rafiq1 {host}".encode(), hashlib.sha256).hexdigest()


def api_ok() -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=3).status_code == 200
    except Exception:
        return False


def publish(host: str) -> bool:
    if not TOPIC:
        return False
    try:
        r = httpx.post(f"https://ntfy.sh/{TOPIC}", content=f"rafiq1 {host} {sign(host)}".encode(), timeout=15)
        return r.status_code == 200
    except Exception as e:
        print(f"[publish] failed: {e}")
        return False


def publisher():
    last_host, last_t = None, 0.0
    while not state["stop"]:
        with lock:
            host = state["host"]
        if host and api_ok() and (host != last_host or time.time() - last_t > REPUBLISH_S):
            ok = publish(host)
            print(f"[publish] {host} -> {'ok' if ok else 'FAILED'}" if TOPIC else f"[publish] disabled (no DISCOVERY_TOPIC)")
            if ok or not TOPIC:
                last_host, last_t = host, time.time()
        time.sleep(3)


def run_api():
    return subprocess.Popen([sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1",
                             "--port", str(PORT), "--no-server-header"], cwd=HERE)


def run_tunnel():
    p = subprocess.Popen([CF_CMD, "tunnel", "--no-autoupdate", "--url", f"http://localhost:{PORT}"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")

    def reader():
        for line in p.stdout:
            m = re.search(r"https://([a-z0-9-]+\.trycloudflare\.com)", line)
            if m and "api.trycloudflare" not in m.group(1):
                with lock:
                    state["host"] = m.group(1)
                print(f"\n=== PUBLIC URL: https://{m.group(1)}   (browser tester: /test) ===\n")
    threading.Thread(target=reader, daemon=True).start()
    return p


def main():
    api, tun = run_api(), None
    threading.Thread(target=publisher, daemon=True).start()
    print("Rafiq Bridge running. Ctrl+C to stop.")
    try:
        while True:
            if api.poll() is not None:
                print("[api] stopped, restarting"); api = run_api()
            if tun is None or tun.poll() is not None:
                if tun is not None:
                    print("[tunnel] stopped, restarting (the URL will change; the ESP32 picks it up automatically)")
                with lock:
                    state["host"] = None
                tun = run_tunnel()
            time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        state["stop"] = True
        for p in (api, tun):
            if p and p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()
