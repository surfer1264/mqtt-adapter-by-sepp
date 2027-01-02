# Anonymisierte Praxistests – 0.6.16
Testdatum: 01.01.2027; drei ältere Hyper 2000, lokales MQTT, externer GRID-Controller (5.4.2). Die Zendure-HA-Integration blieb für bestehende Entitäten aktiv, Manager OFF. Keine privaten Rohprotokolle im Paket.

## Messwerte

| Kennzahl | 0.6.15 / 4.500 ms | 0.6.16 / 4.500 ms | 0.6.16 / 6.000 ms |
|---|---:|---:|---:|
| MQTT-Mitschnittdauer | 8:28 | 4:50 | 7:52 |
| Vollständig erfasste HTTP-Schreibanforderungen | 165 | 95 | 154 |
| HTTP 200 | 143 | 89 | 154 |
| HTTP 504 | 22 | 6 | 0 |
| HTTP 504 Standby | 21 | 6 | 0 |
| HTTP 504 Nichtnull-Leistung | 1 | 0 | 0 |
| Standby-Anforderungen gesamt | 21 | 19 | 6 |
| MQTT-Schreibtelegramme | 161 | 89 | 154 |
| Zugeordnete positive Gerätequittungen | 160 | 89 | 154 |
| Broker-PUBACKs | 161 | 89 | 154 |
| HTTP-Leseabfragen | 222 | 157 | 219 |
| HTTP-Lesefehler | 0 | 0 | 0 |
| HTTP-Lesezeit, Server-Mittelwert | 2,329 ms | 2,067 ms | 1,907 ms |
| Geräte-ACK, Median | 872 ms | 861 ms | 636 ms |
| Erste passende Leistungsmeldung, Median | 8,081 s | 9,816 s | 5,492 s |
| Anzahl erster passender Leistungsmeldungen | 32 | 12 | 42 |
| Fremde beobachtete Steuerbefehle | 0 | 0 | 0 |
| Empfangenes `properties/energy` | 0 | 0 | 0 |
| Übersprungene Controller-Takte (überlappender Log-Zeitraum) | 46 | 20 | 0 |

## Interpretation

- **0.6.15:** 17 positive Aus-Befehl-Gerätequittungen trafen vor der abgeschlossenen realen Standby-Bestätigung ein, dennoch HTTP 504. Dies war der Ausgangspunkt für die neue Antwortsemantik.
- **0.6.16, 4.500 ms:** 13 früh quittierte Standby-Anforderungen, davon drei später passiv real bestätigt und zehn vor Abschluss durch neue Sollwerte abgelöst. Die sechs verbleibenden HTTP 504 betrafen die Vorprüfung der Limits, nicht das Warten auf reale Stillstandsbestätigung nach dem Aus-Befehl.
- **0.6.16, 6.000 ms:** Alle sechs Standby-Anforderungen früh positiv quittiert, drei nachträglich real bestätigt, drei vor Abschluss abgelöst. Alle 148 Entladeanforderungen HTTP 200. Ein weiterer positiver ACK im Export stammt aus einer vor Beginn gestarteten Transaktion und wird nicht in die 154 vollständig erfassten Befehle eingerechnet.
- Controller-Log bestätigt nach Neustart Intervall 6.000 ms, über den anschließenden Log-Abschnitt 95 Netzsaldo-Einträge ohne Schreibfehler oder Taktüberspringen. Im überlappenden Fenster 50 vollständig gruppierte Zyklen mit drei erfolgreichen Befehlen und keinem übersprungenen Takt.
- Zum Ende des 6-s-Mitschnitts lagen 14 aufeinanderfolgende Netzsaldo-Messwerte zwischen -14 W und +80 W (Vorzeichen: Einspeisung negativ, Bezug positiv), im Mittel +31,3 W. Über den gesamten Abschnitt traten größere Schwankungen auf.

## Grenzen

Unterschiedliche Dauer, Last und Betriebsart: frühere Fenster überwiegend Laden, 6-s-Fenster Entladen. Der Vergleich beweist weder einen allgemeinen Geschwindigkeitsvorteil der Bridge noch eine verbesserte gesamte Netzregelgenauigkeit. Das erfolgreiche 6-s-Zeitverhalten ist ein konkreter Feldtest mit drei Geräten, kein Langzeitnachweis. Die erste passende Leistungsmeldung ist nur für beobachtete Treffer berechnet; MQTT-Empfangszeit ist kein exakter physikalischer Messzeitpunkt. Ein bestätigter Gerätebefehl allein bedeutet nicht, dass die Sollleistung bereits tatsächlich erreicht ist.

Die Bridge selbst verändert den Controller-Regeltakt nicht. Das Entwicklerpaket enthält den identischen 0.6.16-Laufzeitcode; die 6.000 ms werden am externen Controller eingestellt.
