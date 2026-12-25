# Mediaserver Integration

MediaServer 0.4.9 auf CT108, Port 8090, host-controlled. PartyQueue nutzt /api/queue, /api/queue/order, /api/play, /api/skip, /api/status, /api/flush und Cookie-Endpunkte. HLS /live.m3u8.

### 5.0.0-dev.3 / 0.4.9

Der Monitor legt bei höchstens 10 Sekunden Restlaufzeit einen `READY_FULL`-Folgetitel
über `POST /api/next/commit` fest. Spätere Votes und Sortierungen gelten erst
für weitere Titel. Host-Skip und Party-Flush verwerfen die Festlegung.
Ohne geeigneten Folgetitel bleibt die bisherige Wiedergabesteuerung aktiv.
