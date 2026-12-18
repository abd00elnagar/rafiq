# Hosting

The server runs on your PC. A tunnel gives it a public HTTPS address.

| | ngrok (default) | Cloudflare |
|---|---|---|
| Start | `.\run.bat` or `make run` | `.\run.bat --cloudflare` or `make cloudflare` |
| Address | Your fixed domain | New on every start |
| Account | Needed: set `NGROK_AUTHTOKEN` and `NGROK_DOMAIN` in `bridge/.env` | Not needed |

The tunnel program is downloaded to `bridge/tools/` on first start. Windows Defender may flag `ngrok.exe` as
potentially unwanted software and delete it: allow it in Windows Security > Protection history, then start again.

| Command | Effect |
|---|---|
| `.\run.bat --stop` or `make stop` | Stop the server and either tunnel |
| `.\run.bat --status` or `make status` | Is it running, and the last connection card |
| `.\run.bat --no-test` or `make test` | Start (ngrok) without the self-test |
| `.\run.bat --talk` or `make talk` | Test with this PC's mic and speaker, no public link (`--lang en` or `LANG=en` for English) |
| `Ctrl+C` | Stop from the window that runs it |

The connection card is saved to `bridge/CONNECTION.txt`. It contains the API key.

## How the ESP32 finds the server

The launcher publishes the current host name, signed with your API key, to a private
[ntfy.sh](https://ntfy.sh) topic (`DISCOVERY_TOPIC`). The device accepts only correctly signed messages,
so a new tunnel address needs no re-flash. Only the host name and signature are published.
