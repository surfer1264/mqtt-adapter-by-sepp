# Zendure GRID MQTT Bridge 0.6.17

Eigenständige HAOS-App von Sepp (Sepp2812) für lokal über Mosquitto verbundene Hyper 2000 und Zendure GRID. Reine MQTT/HTTP-Protokollübersetzung ohne eigene Leistungsregelung. Standardport 8091, Ingress 8791.

## Installation in Home Assistant

Einstellungen → Apps → App-Store → ⋮ → **Repositories** → `https://github.com/surfer1264/mqtt-adapter-by-sepp` hinzufügen, dann **Zendure GRID MQTT Bridge** installieren. Home Assistant baut die App beim Installieren bzw. Update lokal aus `zendure_grid_bridge/Dockerfile`. Einrichtung und sichere Umstellung: [INSTALLATION.md](INSTALLATION.md). Änderungen: [CHANGELOG.md](CHANGELOG.md).

## 0.6.17 – Ausschließlich Anzeigetexte

- „Eigene Sperre freigeben“ heißt „Cloud-MQTT freigeben“; die Aktion entfernt weiterhin ausschließlich die eigene Cloud-MQTT-Sperre der Bridge.
- Übersicht: „getAll / 60 s“ auch bei aktiver Bedarfsabfrage. Automatische zusätzliche Abfragen und deren Diagnose bleiben unverändert.
- Abgesehen von der Versionsnummer keine Änderungen am Python-Code oder an Konfiguration, Steuerung, Schutzmechanismen, HTTP-/MQTT-Vertrag und Bedienlogik. Sicherheitsversion 6 unverändert.
- Grundlage: 0.6.16 aus dem Entwicklerpaket. Keine Shelly-Skripte oder persönlichen Einstellungen enthalten.

## 0.6.16 – Standby-Gerätequittung von realem Stillstand trennen

- Grundlage: zeitgleicher Controller- und MQTT-Mitschnitt vom 01.01.2027. 165 HTTP-Schreibanforderungen, 22 HTTP-504 (21 Standby, 1 Laden), darunter 17 positiv quittierte Aus-Befehle mit noch ausstehender Zustandsmeldung. 46 übersprungene 4,5-s-Takte; 44 von 45 vollständigen Zyklen mit drei erfolgreichen Schreibbefehlen hatten einen übersprungenen Takt.
- Eng begrenzte frühere HTTP-Antwort nur für einen einstufigen Automatik-Aus-Befehl aus bestätigtem Modell 8 mit nachgewiesenen Null-Limits, vollständiger Schreibtopic-Beobachtung, MQTT-PUBACK und passender positiver Gerätequittung: HTTP 200, `status: device_confirmed`, `applied: null`, `standbyPending: true`. Kein behaupteter Stillstand. Wiederholte explizite 0-W-Anforderung kann innerhalb von 10 s dieselbe Quittung erhalten, ohne erneut zu schreiben.
- Wirkliche Standby-Bestätigung weiterhin ausschließlich mit frischen MQTT-Werten für autoModel, beide Limits und beide Leistungswerte. Nach akzeptierter Quittung passive Bestätigung im laufenden Auftrag auch ohne weiteren POST. Keine automatische Nachsendung, keine synthetische Telemetrie, keine Hintergrund-Fortsetzung von Steuerbefehlen. Vor-Nullsetzung, Cleanup, fehlende/negative/uneindeutige Quittungen, abgelaufene oder widersprüchliche Belege bleiben streng. Nach 120 s ohne Bestätigung Fehler; neue autorisierte Sollwerte/Freigabeänderungen/Fremdbefehle beenden den alten Auftrag wie bisher.
- Neue Diagnosezähler für HTTP-Quittierung mit offenem Stillstand und nachträglich real bestätigtem Stillstand; Option `standby_ack_enabled` standardmäßig aktiv (false stellt alte strenge HTTP-Antwort wieder her). Sicherheitsversion 6: Schreibfreigabe nach Aktualisierung ausdrücklich einmal neu setzen.
- Kein Eingriff in Jörgs Controller, Shelly-Konfiguration, Taktrate, Regler, Cloud-/FRITZ!Box-/Manager-Funktionen, MQTT-Übersetzung, Abfragetakt oder Messwertcache. `properties/energy` bleibt rein passiv (auch im zweiten aktiven Mitschnitt 0 Meldungen).
- Offline geprüft, nicht auf echter Hardware. Eine geringere Zahl von Standby-504 ist möglich, aber nicht bewiesen; die 4,5-s-Taktüberschreitungen bei drei regulären Ladebefehlen werden dadurch nicht direkt behoben.

## 0.6.15 – Passive Leistungsquellen-Diagnose (historisch)

- Beobachtet `properties/energy` bei manuell laufendem MQTT-Mitschnitt zusätzlich zu den bisherigen Reports. Die neuen Felder werden ausschließlich für die Diagnose aufgezeichnet: keine Übernahme in den Gerätecache, keine Aktualisierung der Verfügbarkeit, keine Verwendung zur Leistungsübersetzung oder Standby-Bestätigung.
- Zählt empfangene Meldungen, bekannte numerische Felder, regelmäßige Leistungsreports und getAll-Antworten getrennt. Export mit anonymisierten Geräten, Feldintervallen und dem zum Empfangszeitpunkt vorhandenen normalen Leistungswert samt Alter. Optionale Abonnements: Ablehnung beeinflusst die bisherige Befehls-/Reportfreigabe nicht.
- Unveränderte Steuerungslogik, 60-s-getAll, optionale Bedarfsabfrage, Zeitlimits, HTTP-Verhalten und Standby-Schutz aus 0.6.14. Keine automatische Schreibwiederholung. Sicherheitsversion 5 unverändert.
- Nur Offline-Prüfung; unbekannt, ob diese Hyper das Zusatz-Topic überhaupt liefern oder ob die Werte aktuelle Leistung darstellen. Keine automatische Übernahme nach dem Test.

Dieses Entwicklerpaket enthält die vollständige HAOS-App, automatisierte Tests, Entwicklungsdokumentation und anonymisierte Hardware-Testzusammenfassung. Keine Controller-/Dashboard-Skripte, privaten Konfigurationen oder Rohprotokolle. Nur den App-Ordner `zendure_grid_bridge` nach HAOS kopieren. Einstieg: [START_HIER.md](START_HIER.md), [ENTWICKLER.md](ENTWICKLER.md), [PRAXISTEST_0.6.16.md](PRAXISTEST_0.6.16.md).

## Neu in 0.6.14 – Bedarfsabhängige Report-Auffrischung

- Ergänzende, streng begrenzte getAll-Leseabfragen bei aktiver Steuerung und offenem Standby; basiert auf den Mitschnitten 31.12.2026.
- Bestätigungsabfrage nach Geräte-ACK statt davor. Unveränderte strenge reale Standby-Bestätigung; kein autonomes Schreiben.
- Diagnose der neuen Leseabfragen, Klartext für nicht unterstütztes gridOffMode. Sicherheitsversion 5: nach Update einmal neu freigeben. Option `adaptive_refresh_enabled` kann deaktiviert werden.
- Details und Grenzen in [TECHNIK_0.6.14.md](TECHNIK_0.6.14.md). Kein Nachweis einer verbesserten realen Regelung, bis ein kontrollierter Hardwarevergleich vorliegt.

## Neu in 0.6.13 – Diagnose ohne Regeländerung

- HTTP-Reportabfragen während des manuellen Mitschnitts mit Serverzeit, Lock-Wartezeit, tatsächlichen ausgelieferten Messwerten, MQTT-Empfangsalter und anonymisierten Client-Alias erfassen.
- Anzeige von Anzahl, Fehlern, mittlerer und längster Serverzeit, ältestem Leistungswert; detaillierte Einzelereignisse im JSON.
- Keine zusätzliche Abfrage am Hyper, keine Protokolländerung und keine Lockerung der Standby-Bestätigung gegenüber 0.6.12. Kein eigener Regler. Siehe [TECHNIK_0.6.13.md](TECHNIK_0.6.13.md).

## Neu in 0.6.12

- Beschleunigte Standby-Vorprüfung bei bestätigten, aktuellen Null-Limits in einer durchgehenden gleichgerichteten Automatik-Regelphase.
- Strenge Prüfung bei unklaren, nichtnull oder veralteten Limits sowie nach Richtungs-, Modus-, Verbindungs- oder Freigabewechsel; physische 0-W-Bestätigung bleibt unverändert.
- Neue Sicherheitsversion der Schreibfreigabe: nach Update einmal ausdrücklich neu freigeben. Hardwaretest erforderlich.

## Neu in 0.6.11

- MQTT-Testmitschnitt standardmäßig AUS, manuell starten, stoppen, speichern.
- Beendete Aufzeichnung bleibt im RAM bis zum bestätigten neuen Mitschnitt oder Neustart.
- Alle übrigen Funktionen der 0.6.10 bleiben erhalten.

## Neu in 0.6.10

- Übersicht mit Cloud-MQTT-Sperre, FRITZ!Box-Status und Zendure-Manager.
- Automatische, ausschließlich lesende Statusabfragen der aktivierten Optionen; aktuelle Daten und Zeitstempel im Wartungsbereich.
- Detaillierte Cloud-Diagnose und aufklappbare Einzel-IP-Verwaltung wie in der internen Bridge.
- Leistungsregelung, MQTT-Übersetzung und Sicherheitsprüfungen unverändert.

## Neu in 0.6.9

Der Reiter **Cloud-Wartung** übernimmt drei unabhängig aktivierbare Funktionen:

- **Zendure-Cloud-MQTT-Sperre am HA-Host:** Cloud-Endpunkt aus der lokal gespeicherten Zendure-HA-Konfiguration (nur lesend), DNS-Ermittlung, gezielte Sperre des bestätigten öffentlichen MQTT-Ziels und Ports, IP-Liste mit manuellen Ergänzungen und Ausnahmen. Eigene nftables-Tabelle, zeitlich begrenzte automatische Erneuerung. Keine Cloud-Anmeldung.
- **FRITZ!Box-Internetsperre:** über die vorhandene HA-Integration FRITZ!Box Tools, eindeutige Zuordnung realer Hyper per Hardware-MAC, manuelles Sperren/Freigeben einzelner oder aller ausgewählten Hyper, Rückleseprüfung der Schalter.
- **Zendure Manager:** tatsächlichen Betriebsmodus abfragen und ausdrücklich auf OFF stellen. Nur bei gesperrtem GRID-Schreibweg; kein wiederholter OFF-Befehl wenn bereits OFF, kein automatisches SMART, keine Hintergrundregelung oder automatische Verriegelung mit Node-RED.

Alle drei Optionen sind standardmäßig AUS. Die Steuerungsübersetzung, getAll-Abfragen, Schreibfreigaben, Meldungen, Standby-Bestätigung und bisherigen HTTP-Adressen aus 0.6.8 bleiben unverändert. Separate interne Zendure HA MQTT Bridge bleibt unverändert und soll für diesen Betrieb nicht parallel laufen. Offizielle Zendure-HA-Integration 1.4.6 darf mit Manager OFF zur Weiterführung der Entitäten/Statistik aktiv bleiben.

## Installation und Grenzen

[INSTALLATION.md](INSTALLATION.md) erklärt Update, sichere Umstellung und die drei neuen Optionen. [TECHNIK_0.6.9.md](TECHNIK_0.6.9.md) erklärt Sicherheitsgrenzen. Die bisherige 0.6.8 ist weiterhin in [TECHNIK_0.6.8.md](TECHNIK_0.6.8.md) beschrieben.

Software-Teststand: MQTT-Regelübersetzung und neue Funktionen offline geprüft. HAOS-Build, echte nftables-Sperre, FRITZ!Box und Hardware-Antworten nicht verifiziert. Nicht als nachgewiesen zuverlässige Produktivversion einsetzen. Keine Änderungen an realen Geräten vorgenommen.

## Lizenzen

Sepp (GitHub: Sepp2812) hat am 01.01.2027 ausdrücklich bestätigt, dass seine eigenen Beiträge zur Zendure GRID MQTT Bridge unter der MIT-Lizenz zur Verfügung stehen. Maßgeblich ist der vollständige Lizenztext in `LICENSE` (zusätzlich als `zendure_grid_bridge/LICENSE_SEPP` für die separate Weitergabe der HAOS-App).

Die bestehenden MIT-Lizenz- und Urheberhinweise von 3IUN (© 2026) und PalmManiac / Battery SmartFlow AI (© 2025) im App-Ordner bleiben unverändert erhalten. Bei Weitergabe alle zutreffenden Lizenztexte und Urheberhinweise beibehalten.
