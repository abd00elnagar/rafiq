"""ONE COMMAND, FIXED LINK version of launch.py:   python bridge/launch_ngrok.py   (or make run, or double-click run.bat; the default start)

Identical to launch.py, but the public address is your ngrok static domain, so it never changes.
One-time setup in bridge/.env:   NGROK_AUTHTOKEN=...   and   NGROK_DOMAIN=your-name.ngrok-free.dev

    --stop     stop everything started by this launcher
    --status   show what is running and the last connection card
    --no-test  skip the self-test
"""
import argparse
import os
import re
import subprocess
import sys
import threading
import urllib.request
import zipfile
from pathlib import Path

import launch as L          # reuses the checks, self-test and connection card of launch.py

HERE = L.HERE
NG_EXE = L.CF_DIR / ("ngrok.exe" if os.name == "nt" else "ngrok")
NG_URL = "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-windows-amd64.zip"


def ensure_ngrok():
    if NG_EXE.exists():
        L.say("  ngrok: OK")
        return
    if os.name != "nt":
        sys.exit(f"  [!] put the ngrok binary at {NG_EXE} (https://ngrok.com/download)")
    L.say("  downloading ngrok from the official ngrok release ...")
    L.CF_DIR.mkdir(exist_ok=True)
    tmp = L.CF_DIR / "ngrok.zip"
    urllib.request.urlretrieve(NG_URL, tmp)
    with zipfile.ZipFile(tmp) as z:
        z.extract("ngrok.exe", L.CF_DIR)
    tmp.unlink()
    L.say("  ngrok: downloaded")


def check_cfg():
    c = L.cfg()
    if not c.get("NGROK_AUTHTOKEN") or not c.get("NGROK_DOMAIN"):
        sys.exit("  [!] add NGROK_AUTHTOKEN and NGROK_DOMAIN to bridge/.env (ngrok dashboard > Your Authtoken / Domains)")
    L.say(f"  ngrok domain: {c['NGROK_DOMAIN']}")


def main():
    ap = argparse.ArgumentParser(description="Start the Rafiq Bridge with a fixed ngrok address")
    ap.add_argument("--stop", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--no-test", action="store_true")
    a = ap.parse_args()
    if a.stop:
        L.say("Stopping the Rafiq Bridge ...")
        L.stop_all()
        return 0
    if a.status:
        return L.status()

    L.say("=== Rafiq Bridge launcher (fixed ngrok link) ===")
    L.step(1, "Checking dependencies")
    L.ensure_packages(); L.ensure_ffmpeg()
    L.step(2, "Checking configuration (.env)")
    L.ensure_env(); check_cfg()
    L.step(3, "Checking the tunnel program")
    ensure_ngrok()
    L.step(4, "Stopping any previous instance, starting the server + ngrok tunnel")
    L.stop_all(quiet=True)
    if L.CARD.exists():
        L.CARD.unlink()
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen([sys.executable, str(HERE / "run_bridge_ngrok.py")], cwd=HERE, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    state = {"host": None}
    c = L.cfg()
    key, topic = c["BRIDGE_API_KEY"], c.get("DISCOVERY_TOPIC", "")

    def finish(host):
        L.step(5, "Waiting for the public URL and running the self-test")
        results = [] if a.no_test else L.self_test(f"https://{host}", key)
        text = L.card(host, key, topic, results)
        L.CARD.write_text(text, encoding="utf-8")
        L.step(6, "Done")
        L.say(text)

    try:
        for line in proc.stdout:
            line = line.rstrip()
            m = re.search(r"PUBLIC URL: https://([A-Za-z0-9.-]+)", line)
            if m:
                if state["host"] != m.group(1):
                    state["host"] = m.group(1)
                    threading.Thread(target=finish, args=(m.group(1),), daemon=True).start()
                continue
            if "GET /health" in line or not line:
                continue
            L.say("  | " + line)
    except KeyboardInterrupt:
        pass
    finally:
        L.say("\nShutting down ...")
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except Exception:
                proc.kill()
        L.stop_all(quiet=True)
        L.say("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
