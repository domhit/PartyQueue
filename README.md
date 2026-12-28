# PartyQueue 5.1.1-dev.3

**Standalone-Musikvideo-Jukebox** für Partys mit gemeinsamem HLS-Stream, Musikwünschen, Voting, Hype und fünf zentral verwalteten Designs. PartyQueue benötigt **kein SmartTube**. Das Wiedergabe-Backend ist der separat betriebene **PartyQueue MediaServer 0.4.9**.

## Architektur

- **PartyQueue:** FastAPI, SQLite, WebSocket; Partys, Playlists, Grundplaylist, Wünsche, Votes, Hypes, Skip, Archiv, Exporte und Designverwaltung.
- **MediaServer 0.4.9:** YouTube-Aufbereitung, SponsorBlock, Encoding/VAAPI (sofern unterstützt), HLS und Cache. PartyQueue autorisiert den nächsten vorbereiteten Titel bis zu zehn Sekunden vor Titelende.
- **Player:** VLC oder Browser öffnen den MediaServer-Stream `/live.m3u8`. Player steuern die Queue nicht.

## Installation mit Docker Compose

1. Repository herunterladen. `.env.example` als `.env` kopieren und mindestens `ADMIN_PASSWORD` sowie `YOUTUBE_API_KEY` setzen. **Nie** das Standardpasswort `change-me` verwenden.
2. Im Projektverzeichnis `docker compose up -d --build` ausführen. Der Compose-Port ist standardmäßig **8788** (`8788:8000`).
3. Host unter `http://SERVER:8788/host`, Gäste unter `http://SERVER:8788/` öffnen.
4. Unter **Host → Einstellungen → MediaServer (HLS)** die MediaServer-URL (`http://HOST:8090`) und den API-Schlüssel hinterlegen.
5. Grundplaylist anlegen, Party starten und `/live.m3u8` am MediaServer mit dem gewünschten Client öffnen.

Für ein veröffentlichtes GHCR-Image siehe `docker-compose.ghcr.yml` und [GHCR-Anleitung](docs/ghcr.md). Das Verzeichnis `./data` muss persistent unter `/app/data` eingebunden sein. **Nie zwei PartyQueue-Instanzen gleichzeitig denselben MediaServer steuern lassen.**

## Bedienung

- **Host:** Party starten, beenden oder klonen; Grundplaylist verwalten; Queue priorisieren, sortieren oder Titel überspringen; Suchkontingent und MediaServer-Status kontrollieren; Archiv und Recap exportieren.
- **Gäste:** Namen eingeben, YouTube-Titel suchen oder Link einfügen, Wunsch abgeben, voten und den aktuellen Titel hypen.
- **Automatische Wiedergabe:** PartyQueue berücksichtigt nur vorbereitete Titel und kann einen nicht vorbereiteten Wunsch zunächst zurückstellen. Eine verbindliche nächste Auswahl wird vor Titelende an den MediaServer übergeben. Der Server streamt, PartyQueue bleibt für die Queue zuständig.

## Designs

**Host → Designs** legt das Design zentral für alle Gäste fest. Es gibt **Classic, Wasteland Terminal, Inferno, Neon Grid und Neon Coast**. Gäste haben keine eigene Skin-Auswahl.

Pro Design verfügbar:

- Eigenes Hintergrundbild (PNG/JPEG/WebP, maximal **4 MiB**).
- Getrennte **Display-** und **UI-Schriftarten** (WOFF2/TTF/OTF, jeweils maximal **4 MiB**), mit unabhängig schaltbarer Umlaut-Umschreibung (`ä → ae`, `ö → oe`, `ü → ue`, `ß → ss`). Die Umschreibung betrifft nur die Anzeige.
- Acht Icon-Slots (Logo, Suche-Button, Wünsche-Bereich, Vote, Hype sowie die Bereichsüberschriften Teilnehmen, Läuft gerade und Song suchen), PNG/WebP, jeweils maximal **1 MiB**. Bereichsicons werden größer als Buttonicons angezeigt; ohne Upload bleiben die bisherigen Überschriftensymbole erhalten.
- Individuelle Einstellungen für Scanlines, CRT-Rahmen und Intensität.

Designressourcen werden ausschließlich unter `DATA_DIR/themes/` im privaten persistenten Volume gespeichert, **nicht im Git-Repository**. Die Ressourcen werden den Gästen der Instanz angezeigt; lade daher nur Inhalte hoch, für die du entsprechende Nutzungsrechte hast. Keine fremden Fonts, Spielgrafiken oder Logos sind im Release enthalten. Die Titelanzeige entfernt typische Zusätze wie `(Official Video)` und `[HD Upgrade]`, ohne die Originaltitel in SQLite zu ändern.

## Betrieb, Sicherheit und Backup

- `ADMIN_PASSWORD`, YouTube-API-Schlüssel und MediaServer-Token schützen; `.env` niemals committen.
- MediaServer-Port **8090** nur im vertrauenswürdigen Netz verfügbar machen.
- Vor Updates das persistente `./data` einschließlich SQLite-Datenbank und privater Designressourcen sichern.
- Health: `/api/health`; Playback-Diagnose: **Host → Debug**; MediaServer-Status: **Host → MediaServer**.
- Ein bestehender PartyQueue-Container darf während eines GitHub-Releases weiterlaufen. Deployment und Veröffentlichung sind getrennte Schritte.

## Entwicklung und Release

`base` bleibt die unveränderte Ausgangsbasis, `develop` dient der Entwicklung, `main` enthält freigegebene Releases. GitHub Actions führt Syntax-, Regressionstests und Docker-Build aus. Lokal:

```sh
python -m compileall -q app
pytest -q
node --check app/static/host.js
node --check app/static/guest.js
node --check app/static/themes.js
node --check app/static/theme-admin.js
node --check app/static/title-display.js
```

Details: [Architektur](docs/architecture.md), [Konfiguration](docs/configuration.md), [MediaServer](docs/mediaserver-integration.md), [Troubleshooting](docs/troubleshooting.md), [Changelog](CHANGELOG.md).
