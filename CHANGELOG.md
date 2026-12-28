# Changelog

Änderungen am Repository `mqtt-adapter-by-sepp`. Details zur App selbst (wird in Home Assistant angezeigt): [zendure_grid_bridge/CHANGELOG.md](zendure_grid_bridge/CHANGELOG.md).

## 0.6.2 – 2026-12-28 – Diagnose MQTT-Start

### Geändert
- Log zeigt bei „MQTT-Dienst nicht verfügbar; neuer Versuch in 30 Sekunden“ zusätzlich den Grund. Anlass: 0.6.1 kam in HA nicht über diese Meldung hinaus, die Ursache war im Log nicht erkennbar.

## 0.6.1 – 2026-12-28 – Standby-Korrektur

### Behoben
- **Standby / „Manuelles Laden beenden“ wurde abgelehnt (HTTP 422).** Der Controller der Shelly-Zendure-Suite sendet dafür `inputLimit=0`, `outputLimit=0` mit `smartMode: 1`. In 0.6.0 lehnte `translator.py` diese Kombination ab, der Hyper behielt den letzten Lade- bzw. Entladebefehl. Seit 0.6.1 wird ein vollständiger 0-W-Befehl mit `smartMode` 0, 1 oder ohne `smartMode` in die bestehende Hyper-Aus-Codierung übersetzt (`deviceAutomation`, `autoModelProgram=0`, `autoModel=0`, Lade-/Entladeleistung 0).

### Unverändert
- Alle anderen Übersetzungs- und Schreibschutzregeln (u. a. `smartMode=0` bei Leistung ≠ 0, ungültige `smartMode`-Werte, unvollständige Requests → weiterhin 422).
- `acMode` in Reports bleibt der originale MQTT-Wert.

### Tests
- 4 neue Regressionstests (30 gesamt): Standby nach Laden/Entladen, HTTP→MQTT Ende-zu-Ende, alle gültigen `smartMode`/`acMode`-Varianten, unveränderte Validierung. UI-DOM-Checks OK.
- Weiterhin nur Offline-Prüfung; reales Verhalten am Hyper (Leistung fällt auf 0 W) noch zu bestätigen.

### Dokumentation
- Version 0.6.1 in App, UI, README, DOCS/INSTALLATION.
- Inbetriebnahme: Übergang auf 0 W nach Laden und Entladen am realen Speicher prüfen.
- Diagnose: Herkunft von `acMode` (`properties/report` bzw. `properties/read/reply`) beschrieben.
- Root-README: Hinweis „Bekannt: smartMode 1 bei 0 W“ durch „Behoben in 0.6.1“ ersetzt.

## 0.6.0 – 2026-12-28 – Erstveröffentlichung

- GRID-Entwicklungszweig von Sepps Zendure MQTT Bridge 0.5.10 als Home-Assistant-App-Repository veröffentlicht.
- Separate App-ID `zendure_grid_bridge`, Ports 8091/8791, Repository-Installation, Lizenzübersicht.
