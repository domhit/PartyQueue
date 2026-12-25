# PartyQueue 5.0.0-dev.9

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

### Zentrale Designs (5.0.0-dev.9)
Im Host unter **Designs** den Skin wählen und speichern. Alle Gäste erhalten das Design über den bestehenden WebSocket-Status; keine lokale Gästeauswahl. Standard: Pip-Boy. Pro Skin können PNG/JPEG/WebP-Hintergründe und WOFF2/TTF/OTF-Fonts (je maximal 4 MiB) hochgeladen werden. Die Dateien werden ausschließlich in `DATA_DIR/themes/` abgelegt und nicht im Repository gespeichert. Ein eingebundenes persistentes Docker-Volume für `DATA_DIR` ist erforderlich. Der Upload ist admin-authentifiziert; die verwendeten Ressourcen sind für Gäste der Instanz abrufbar. Das Repository enthält keine Bild- oder Schriftdateien mit Drittanbieter-Lizenzen. Bei Pip-Boy sind Scanlines und CRT-Rahmen einstellbar.

### Private Design-Icons (dev.9)
Host → Designs: je Skin fünf Slots für Logo, Suche, Wünsche, Vote und Hype. PNG oder WebP bis 1 MiB. Dateien liegen unter `DATA_DIR/themes/<skin>/icons/` und werden nicht nach Git übernommen. Neon Coast ist ein eigenständiges, GTA-VI-inspiriertes Farbkonzept ohne Rockstar-Grafiken.
