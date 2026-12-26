# MediaServer-Integration (PartyQueue 5.1.0 / MediaServer 0.4.9)

MediaServer wird separat betrieben (standardmäßig Port 8090). PartyQueue nutzt `/api/queue`, `/api/queue/order`, `/api/play`, `/api/skip`, `/api/status`, `/api/flush`, `/api/next/commit` und die Cookie-Endpunkte. Der gemeinsame HLS-Stream liegt unter `/live.m3u8`.

Bis zu zehn Sekunden vor Titelende legt PartyQueue einen vollständig vorbereiteten (`READY_FULL`) Nachfolger über `POST /api/next/commit` fest. Spätere Votes und Sortierungen wirken auf nachfolgende Titel. Skip und Party-Flush verwerfen die Festlegung. Ohne vorbereiteten Nachfolger greift die bestehende Wartelogik. PartyQueue gleicht automatische Übergänge mit dem tatsächlichen MediaServer-Status ab, ohne doppelte Play-Aufträge auszulösen.
