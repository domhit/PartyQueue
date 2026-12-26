# Fehlerdiagnose

1. `http://SERVER:8788/api/health` aufrufen: `version` sollte `5.1.0` melden.
2. Unter **Host → Debug** Playback-Ereignisse prüfen, insbesondere `PQMS_NEXT_COMMITTED` und `PQMS_NEXT_ACTIVATED`.
3. Docker-Logs von PartyQueue und Status des MediaServers kontrollieren. Bei systemd-Betrieb beispielsweise `journalctl -u partyqueue-media -n 100 --no-pager` auf dem MediaServer-Host.
4. Bei Wiedergabeproblemen `/api/status` am MediaServer und HLS-Client (VLC/Browser) getrennt untersuchen. Nicht vorschnell die funktionierende VAAPI-/HLS-Pipeline ändern.
5. Vor dem Teilen von Logs Passwörter, Tokens, API-Schlüssel und private Adressen entfernen.
