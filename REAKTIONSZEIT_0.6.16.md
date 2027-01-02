# Reaktionszeit – Hyper 2000, GRID MQTT Bridge 0.6.16

Zusammenfassung des Feldtests vom 01.01.2027, als Entwicklungsreferenz für die funktionsgleiche 0.6.17.

## Aufbau und Methode

Ein Hyper 2000 mit zwei AB2000, unabhängige AC-Leistungsmessung direkt am Geräteanschluss mit Shelly 1PM Gen4. Portierte Messmethodik nach surfer1264, Reaktionszeit 1.2.0 (MIT). 250-ms-Abfragen; beobachteter Median der Abstände zwischen geänderten Messwerten: 1,02 s. Sechs Fälle mit je fünf Wiederholungen, Entladung positiv. Controller, Manager und weitere Leistungsregelungen während des isolierten Tests deaktiviert. HTTP-ACK misst die Antwort der Bridge einschließlich der Gerätequittierung; nicht mit physischem Erreichen der Sollleistung verwechseln.

## Ergebnisse

30 von 30 Messschritten gültig, alle Zielwerte erreicht. Keine Lesefehler am Messgerät; am Ende Standby bestätigt. Angaben in Sekunden, je Fall Median; bei stabil zusätzlich Minimum–Maximum.

| Sollwechsel | Gültig | HTTP-ACK | Totzeit | t90 | Stabil (Spanne) |
|---|---:|---:|---:|---:|---:|
| 100 → 600 W | 5/5 | 0,628 | 2,68 | 3,56 | 3,71 (2,46–3,81) |
| 600 → 100 W | 5/5 | 0,632 | 2,77 | 3,51 | 3,63 (2,77–4,99) |
| 0 → 600 W | 5/5 | 0,624 | 11,22 | 11,86 | 12,3 (11,38–13,03) |
| 600 → -600 W | 5/5 | 0,833 | 2,33 | 15,41 | 16,8 (13,08–17,68) |
| -600 → 600 W | 5/5 | 0,641 | 2,94 | 3,96 | 3,97 (3,74–4,83) |
| 0 → -600 W | 5/5 | 0,869 | 11,2 | 16,71 | 18,37 (18,04–19,26) |

Parallel laufender MQTT-Mitschnitt: 61 MQTT-Schreibtelegramme und 61 zugeordnete positive Gerätequittungen, 63 erfolgreiche HTTP-Schreibantworten und ein HTTP 504 bei der initialen Standby-Prüfung vor Beginn der Messschritte. Die leere Vorprüfungsanfrage HTTP 422 ist kein Leistungsbefehl und nicht in diesen 64 Schreibtransaktionen enthalten.

## Einordnung

Bei gleichgerichteter Entladung wird ein Sollwertsprung in diesem Aufbau nach rund 3,6–3,7 s stabil umgesetzt. Standby-Anlauf und der Wechsel von Entladen zu Laden dauern wesentlich länger. Die kurzen HTTP-Antworten bedeuten nicht, dass die physikalische Reaktion abgeschlossen ist. Die gemessene Zeit enthält neben den Hardwareeigenschaften auch die Bridge und das zeitlich grobe Aktualisierungsverhalten des Mess-Shellys. Keine allgemeine Aussage über alle Hyper-Firmwarestände oder eine garantierte 4,5-s-Regelgüte.

Ergänzend siehe PRAXISTEST_0.6.16.md für die beobachteten Controller-Zeitfenster bei 4,5 und 6 s. Das 6-s-Intervall ist eine Einstellung des Controllers und wird von der Bridge nicht geändert.

Quellhinweis Messverfahren: https://github.com/surfer1264/Zendure-Stuff/tree/main/shelly_script/reaktionszeit

Die privaten Originalmitschnitte und das ausführende Testwerkzeug sind nicht Bestandteil dieses schlanken Übergabepakets.
