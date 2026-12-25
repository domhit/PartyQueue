# PartyQueue 5.0.0-dev.7

Standalone-Musikvideo-Jukebox mit FastAPI, SQLite und PartyQueue MediaServer 0.4.9.

## Betrieb

Eigener Portainer-Stack, eigener Datenordner und eigener Web-Port 8788. `ADMIN_PASSWORD` setzen, YouTube-API-Schlüssel konfigurieren. `docker compose up -d --build`. Host: `/host`, Gäste: `/`. Im Host MediaServer-URL und Token konfigurieren.

**Nie zwei PartyQueue-Instanzen gleichzeitig denselben MediaServer steuern lassen.** Keine gemeinsame SQLite-Datenbank verwenden. Bestehenden Stack als Fallback behalten, aber während der Tests die MediaServer-Steuerung dort deaktivieren.

## Funktionsumfang

Partys, Playlists, YouTube-Suche, Wünsche, Voting, Prioritäten, Skip, automatischer Titelwechsel, Historie, Exporte, Banner und Cookie-Verwaltung. MediaServer übernimmt Download, SponsorBlock, Encoding, HLS und Cache. Der virtuelle Abspieler heißt `pqms`.

## Entwicklung

`base` bleibt unverändert; Entwicklung auf `develop`; `main` erst nach Hardwarefreigabe. Tests: `python -m compileall -q app`, `node --check app/static/host.js`, `node --check app/static/guest.js`, `pytest -q`.

**Status:** Entwicklungsstand, nicht hardwaregetestet.


### Theme visuals
Visual in this file was generated with Microsoft Copilot. The three theme backgrounds are original AI-generated assets in `app/static/theme-assets/`.
