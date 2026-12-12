# Hosting

The server runs on your PC. A tunnel gives it a public HTTPS address.

| | Cloudflare (default) | ngrok |
|---|---|---|
| Start | `.\run.bat` or `make run` | `.\run_ngrok.bat` or `make ngrok` |
| Address | New on every start | Your fixed domain |
| Account | Not needed | Needed: set `NGROK_AUTHTOKEN` and `NGROK_DOMAIN` in `bridge/.env` |

The tunnel program is downloaded to `bridge/tools/` on first start.

| Command | Effect |
|---|---|
| `.\run.bat --stop` or `make stop` | Stop the server and either tunnel |
| `.\run.bat --status` or `make status` | Is it running, and the last connection card |
| `make test` | Start without the self-test |
| `.\run.bat --talk` or `make talk` | Test with this PC's mic and speaker, no public link (`--lang en` or `LANG=en` for English) |
| `Ctrl+C` | Stop from the window that runs it |

The connection card is saved to `bridge/CONNECTION.txt`. It contains the API key.

## How the ESP32 finds the server

The launcher publishes the current host name, signed with your API key, to a private
[ntfy.sh](https://ntfy.sh) topic (`DISCOVERY_TOPIC`). The device accepts only correctly signed messages,
so a new tunnel address needs no re-flash. Only the host name and signature are published.
