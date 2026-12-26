# Konfiguration

- Docker Compose: `docker compose up -d --build`, Web-Port `8788`, persistentes Volume `./data:/app/data`.
- `.env`: `ADMIN_PASSWORD` und `YOUTUBE_API_KEY` konfigurieren; weitere Parameter siehe `app/config.py`.
- Host: `/host` öffnen, anmelden, MediaServer-URL und API-Token unter **Einstellungen** speichern.
- Pro MediaServer nur **eine aktive steuernde PartyQueue-Instanz** verwenden.
- Designs zentral im Host verwalten; Uploads bleiben in `DATA_DIR/themes/`.
- Vor Updates SQLite-Datenbank und private Uploads sichern.
