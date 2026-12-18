# Control the Rafiq Bridge (server + HTTPS tunnel).
#   make setup    one-time install (Windows)
#   make run      start with your fixed ngrok link, run the self-test, print the connection card
#   make ngrok    same as make run
#   make cloudflare  same, with a random Cloudflare link (changes every start)
#   make test     start with ngrok, without the self-test
#   make talk     test with this PC's mic and speaker (make talk LANG=en for English)
#   make stop     stop the server and any tunnel
#   make status   is it running? show the last connection card
PY := $(firstword $(wildcard .venv/Scripts/python.exe) $(wildcard .venv/bin/python) python)

TALK_LANG := $(if $(filter en,$(LANG)),en,ar)

.PHONY: setup run ngrok cloudflare test talk stop status
setup:
	powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1

run: ngrok

ngrok:
	$(PY) bridge/launch_ngrok.py

cloudflare:
	$(PY) bridge/launch.py

test:
	$(PY) bridge/launch_ngrok.py --no-test

talk:
	$(PY) bridge/launch.py --talk --lang $(TALK_LANG)

stop:
	$(PY) bridge/launch.py --stop

status:
	$(PY) bridge/launch.py --status
