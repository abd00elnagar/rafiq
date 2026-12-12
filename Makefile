# Control the Rafiq Bridge (server + HTTPS tunnel).
#   make setup    one-time install (Windows)
#   make run      start with a Cloudflare link, run the self-test, print the connection card
#   make ngrok    same, with your fixed ngrok link
#   make test     start without the self-test
#   make talk     test with this PC's mic and speaker (make talk LANG=en for English)
#   make stop     stop the server and any tunnel
#   make status   is it running? show the last connection card
PY := $(firstword $(wildcard .venv/Scripts/python.exe) $(wildcard .venv/bin/python) python)

TALK_LANG := $(if $(filter en,$(LANG)),en,ar)

.PHONY: setup run ngrok test talk stop status
setup:
	powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1

run:
	$(PY) bridge/launch.py

ngrok:
	$(PY) bridge/launch_ngrok.py

test:
	$(PY) bridge/launch.py --no-test

talk:
	$(PY) bridge/launch.py --talk --lang $(TALK_LANG)

stop:
	$(PY) bridge/launch.py --stop

status:
	$(PY) bridge/launch.py --status
