# Technische Notiz – 0.6.8

## Datenbasis 0.6.7, 29.12.2026

5-minütiger realer Mitschnitt: 52 autorisierte HTTP-Schreibanfragen, 33 MQTT-Schreibbefehle, alle 33 positiv quittiert. 28 aktive Leistungsbefehle ohne zusätzliche getAll-Abfrage. 19 HTTP 504 ausschließlich wegen laufender Standby-Aufträge: 10 in der Phase prepare_limits, 9 in await_mode. 5 abgeschlossene Standby-Aufträge. Keine 502/422 im Mitschnitt; keine unbekannten MQTT-Befehle.

Beispiel: 13:24:08 erster kleinerer Sollwert, 13:24:13 gemeldete Gesamtleistung 164 W. 13:24:17 erster Nullwert für Hyper01, 13:24:20 Hyper02, 13:24:23 Hyper03. Erst um 13:24:30–37 Aus-Befehle an MQTT, 13:24:49 gemeldete Gesamtleistung 0 W, 13:24:53 letzter HTTP-Standby-Erfolg. Die sequentiellen 3,2-s-HTTP-Wartefenster blockieren den Controller über mehrere Speicher. In diesem Mitschnitt blieben beide gespeicherten Limits aller drei Hyper durchgehend 0 W; der Vor-Nullsetzungs-Schreibvorgang unter autoModel=8 wurde nicht getestet.

## Änderung

- Bei fehlenden frischen Modell-/Limit-Reports in prepare_limits wird weiterhin einmal getAll gesendet. Sofort nach Abfrage erneut prüfen, bei fehlenden Werten schnell HTTP 504 ausgeben. Kein Ausschalten der Automatik ohne bestätigte frische Null-Limits.
- Nach einer neuen MQTT-Standby-Schreibphase (Vor-Nullsetzung, Aus oder bedingte Nachkorrektur) eine sofortige getAll-Abfrage bei noch fehlender Zustandsbestätigung. Liegt diese nicht vor, warten nur bis zu 1,1 s ab Publish bzw. bis positiver MQTT-Gerätequittung (je nachdem, was früher eintritt). Positive Quittung allein liefert weiterhin HTTP 504, kein 200. Eine rechtzeitig vollständige Zustandstelemetrie kann unmittelbar Erfolg liefern.
- Ohne neue Schreibphase bleibt wie bisher die schnelle Prüfung auf vorhandene aktuelle Zustandswerte ohne erneutes Publish. Die geparkte Transaktion kann nur der nächste explizite autorisierte 0-W-POST derselben Quell-IP fortsetzen. Negative Geräteantworten bleiben echte Fehler; bei späterer Antwort wird diese wie bisher der geparkten passenden Phase zugeordnet. Neue Sollwerte haben Vorrang. Freigabe-/Netz-/Gerätewechsel, unbekannte beobachtete MQTT-Schreibbefehle und die 120-s-Auftragsgrenze bleiben unverändert.
- MQTT-PUBACK bleibt Pflicht; allgemeines HTTP-Budget (3,2 s), Toleranz (10 W), Frischegrenze (30 s) und das 18-s-Fenster für aktive Leistungsbestätigungen bleiben unverändert. Kein Eingriff in die 0.6.7-getAll-Optimierung für aktive Befehle; normale Einstellungen und periodische Abfragen sind ebenfalls unverändert.
- Trace event standby_quick_pending (Phase, Grund, Request-ID) und Zähler standbyQuickPending kennzeichnen die schnellen 504. In Verbindung mit http_request und http_result lässt sich die tatsächliche HTTP-Dauer messen. Keine autonome Fortsetzung oder Leistungskalkulation.

## Grenzen

Schneller HTTP 504 kann mehr Wiederholanfragen und damit mehr 504-Zählungen auslösen. Er beschleunigt nicht automatisch die Antwort der Hyper-Firmware. Er soll die serielle Reihenfolge des Shelly-Controllers entlasten. Ob der Controller bei höherer Anzahl offener Anfragen weiterhin zuverlässig den aktuellen Sollwert wiederholt, muss im Praxistest bestätigt werden. Die Vor-Nullsetzung bei autoModel=8 ist ebenfalls noch nicht auf Hardware bestätigt. Kein Fallback auf Aus mit unbestätigten Limits. Ein alter Sollwert kann bei fehlender Rückmeldung fortwirken. Bei unerwarteter Leistung auf die sichere bekannte Regelung zurückkehren.

App-Slug, Standardport 8091, Ingress 8791, Gerätezuordnung und confirmationVersion 3 bleiben unverändert. 0.5.11 und GRID-Skripte unverändert. 0.6.8 nur in Software geprüft, keine garantierte Geschwindigkeitssteigerung.
