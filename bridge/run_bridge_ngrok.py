"""Rafiq Bridge with a FIXED public address: API + ngrok static domain + signed URL publishing.

  python run_bridge_ngrok.py        (normally started by launch_ngrok.py)

Same as run_bridge.py (it reuses its API runner and the signed ntfy publisher) but the tunnel is ngrok with
your own static domain, so the public URL never changes. Needs two values in bridge/.env:
  NGROK_AUTHTOKEN=<from the ngrok dashboard: Getting started > Your Authtoken>
  NGROK_DOMAIN=<your free static domain, e.g. something.ngrok-free.dev>
"""
import os
import subprocess
import sys
import threading
import time

import run_bridge as rb          # same folder: API runner, state, signed publisher

NG = rb.HERE / "tools" / ("ngrok.exe" if os.name == "nt" else "ngrok")
DOMAIN = (rb.cfg.get("NGROK_DOMAIN") or "").strip().replace("https://", "").strip("/")
TOKEN = (rb.cfg.get("NGROK_AUTHTOKEN") or "").strip()
if not TOKEN or not DOMAIN:
    sys.exit("Add NGROK_AUTHTOKEN and NGROK_DOMAIN to bridge/.env first.")
if not NG.exists():
    sys.exit(f"ngrok not found at {NG}. Run launch_ngrok.py once (it downloads the official binary).")


def run_tunnel():
    env = dict(os.environ, NGROK_AUTHTOKEN=TOKEN)          # token via environment: never on the command line
    p = subprocess.Popen([str(NG), "http", str(rb.PORT), f"--url=https://{DOMAIN}", "--log=stdout", "--log-format=logfmt"],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace")

    def reader():
        for line in p.stdout:
            if "started tunnel" in line or ("url=https://" + DOMAIN) in line:
                with rb.lock:
                    rb.state["host"] = DOMAIN
                print(f"\n=== PUBLIC URL: https://{DOMAIN}   (browser tester: /test) ===\n", flush=True)
            elif "lvl=eror" in line or "lvl=crit" in line or "ERR_NGROK" in line:
                print("[ngrok] " + line.strip(), flush=True)
    threading.Thread(target=reader, daemon=True).start()
    return p


def main():
    api, tun = rb.run_api(), None
    threading.Thread(target=rb.publisher, daemon=True).start()
    print("Rafiq Bridge (ngrok, fixed address) running. Ctrl+C to stop.", flush=True)
    try:
        while True:
            if api.poll() is not None:
                print("[api] stopped, restarting", flush=True)
                api = rb.run_api()
            if tun is None or tun.poll() is not None:
                if tun is not None:
                    print("[tunnel] stopped, restarting in 5 s", flush=True)
                    time.sleep(5)                         # let ngrok release the domain before reconnecting
                with rb.lock:
                    rb.state["host"] = None
                tun = run_tunnel()
            time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        rb.state["stop"] = True
        for p in (api, tun):
            if p and p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()
