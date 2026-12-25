## 5.0.0-dev.9 (2026-12-26)

- Private per-skin logo/search/wishes/vote/hype icon uploads (PNG/WebP).
- Unified custom font on inputs/buttons/text for Fallout, DOOM and Cyberpunk.
- Squared Pip-Boy buttons and cover frames; angular Cyberpunk inputs and status.
- Original GTA VI-inspired Neon Coast theme without licensed game imagery or logos.
- Playback and MediaServer unchanged.

## 5.0.0-dev.8 (2026-12-25)

- Central host-controlled designs for all guests, synchronized through WebSocket state.
- Authenticated private per-theme background and font uploads in persistent data/themes.
- Pip-Boy CRT and scanline controls, Cyberpunk yellow/cyan palette.
- No bundled visual assets or third-party fonts; MediaServer unchanged.

## 5.0.0-dev.7 (2026-12-25)

- Rich illustrated Pip-Boy, Inferno and Cyberpunk hero treatments and decorative panels.
- Default theme now Pip-Boy on new browsers; Classic remains available.
- Party hat removed from guest branding. Browser-local theme selection retained.
- Theme artwork generated with Microsoft Copilot.

## 5.0.0-dev.6 (2026-12-25)

- Optional Wasteland/Pip-Boy and Inferno/DOOM inspired skins for guest and host pages.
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
