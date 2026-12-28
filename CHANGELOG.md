### 5.1.1-dev.3 (2026-12-28)
- Next shuffle cycle prefetch before last track finishes.
- Cross-cycle repeat protection with least-recent fallback for short playlists.
- Request archive: persistent handled markers, clear view without deleting recaps, server-side pagination (50/page).

### 5.1.1-dev.2 (2026-12-27)
- Persistenter Shuffle-Bag: erst erfolgreiche Wiedergabe zählt, auch Gastwünsche aus der Grundplaylist.
- Gäste-Wünsche vor vorbereiteten Grundplaylist-Fallbacks schützen und Auswahl protokollieren.
- Vorbereitete Grundplaylist-Einträge in Gastwünsche umwandeln.
- Wunschhistorie nach Party filtern und gesammelt in Playlists übernehmen.

## 5.1.1-dev.1 (2026-12-26)

- Private Icon-Slots für Teilnehmen, Läuft gerade und Song suchen ergänzt.
- Wünsche-Icon ersetzt die Clipboard-Darstellung statt zusätzlich zum Skin-Dekor zu erscheinen.
- Bereichsüberschriften verwenden größere Icons; bestehende Button-Icons bleiben unverändert.
- MediaServer und Playback-Logik unverändert.

# Changelog

## 5.1.0 (2026-12-26)

- Erstes offizielles Stable-Release der eigenständigen PartyQueue mit fünf zentral gesteuerten Designs.
- Private Hintergründe, Display-/UI-Fonts, Icons, getrennte Umlaut-Umschreibung und CRT-Effekte.
- Host-autorisierte automatische MediaServer-Titelwechsel, Queue-Abgleich, Wünsche, Votes, Hypes und Partyarchiv.
- Release-Versionsangaben und Dokumentation vereinheitlicht; Regressionstests ohne historische Versionssuffixe konsolidiert.
- Kompatibel mit PartyQueue MediaServer 0.4.9; Wiedergabelogik unverändert.

### 5.0.0-dev.13 (2026-12-26)
- Independent per-theme Display/UI umlaut transliteration, persisted in SQLite.
- Display-only heading conversion updates on theme changes without altering stored text.
- Playback and MediaServer unchanged.

### 5.0.0-dev.12 (2026-12-26)
- Persist umlaut setting per theme and preserve per-theme CRT/scanlines/opacity.
- Restrict asset editor to active theme to prevent wrong-theme uploads.
- Restore/reset operations use the selected active theme.

### 5.0.0-dev.11 (2026-12-26)
- Responsive separate background, Display/UI font and five icon upload rows.
- Per-theme optional umlaut transliteration and display-only title suffix cleanup.
- Theme-specific hero frames and correct UI font for song titles and artists.
- Removed completed legacy theme migration; playback untouched.

## 5.0.0-dev.10 (2026-12-26)

- Neutral internal theme IDs and one-time SQLite/private-asset migration.
- Separate Display/UI font uploads for every theme, with legacy font copies.
- CSS-only cover frame, Inferno dot grid and vignette, Neon Grid red scanline menus.
- Per-theme CRT and scanline effects without changes to playback.

## 5.0.0-dev.10 (2026-12-26)

- Private per-skin logo/search/wishes/vote/hype icon uploads (PNG/WebP).
- Unified custom font on inputs/buttons/text for Wasteland, Inferno and Neon Grid.
- Squared Wasteland Terminal buttons and cover frames; angular Neon Grid inputs and status.
- Original Neon Coast-inspired Neon Coast theme without licensed game imagery or logos.
- Playback and MediaServer unchanged.

## 5.0.0-dev.8 (2026-12-25)

- Central host-controlled designs for all guests, synchronized through WebSocket state.
- Authenticated private per-theme background and font uploads in persistent data/themes.
- Wasteland Terminal CRT and scanline controls, Neon Grid yellow/cyan palette.
- No bundled visual assets or third-party fonts; MediaServer unchanged.

## 5.0.0-dev.7 (2026-12-25)

- Rich illustrated Wasteland Terminal, Inferno and Neon Grid hero treatments and decorative panels.
- Default theme now Wasteland Terminal on new browsers; Classic remains available.
- Party hat removed from guest branding. Browser-local theme selection retained.
- Theme artwork generated with Microsoft Copilot.

## 5.0.0-dev.6 (2026-12-25)

- Optional Wasteland/Wasteland Terminal and Inferno/Inferno inspired skins for guest and host pages.
- Browser-local theme selection; Classic default, no backend or HLS changes.

## 5.0.0-dev.5 (2026-12-25)

- Reconcile precommitted next title against MediaServer current, atomically advancing PartyQueue queue state.
- Avoid a duplicate play request while the server completes an authorized transition.
- Use actual prepared MediaServer duration for progress UI and recover its current queued title during transition.
- MediaServer 0.4.9 unchanged.

## 5.0.0-dev.4 (2026-12-25)

- Fix: call the existing next-track commit helper from the active MediaServer monitor branch.
- One-time diagnostics for 10-second window and missing READY_FULL candidates.
- Keep MediaServer 0.4.9 and HLS pipeline unchanged.

# Changelog

## 5.0.0-dev.3 (development)

- Ten-second host-selected next-track commit for READY_FULL successors.
- Late votes and reordering affect later tracks; fallback unchanged.

## 5.0.0-dev.2 (2026-12-24)
- Gästeoberfläche: entfernte Geräteauswahl aus JavaScript entfernt; WebSocket-Initialisierung wieder erreichbar.
- Debug: Dropdown und doppelte Abspieleranzeige entfernt.
- Einstellungen: nur Standalone-relevante Felder.
- Favicon ergänzt. MediaServer-Pipeline unverändert.

## 5.0.0-dev.1 (2026-12-24)
- SmartTube-REST, Events, ADB und TV-Verwaltung entfernt.
- Standalone-MediaServer-Betrieb, eigener Docker-Port 8788.
