# Technische Notiz – 0.6.5

## Befund aus dem 0.6.4-Mitschnitt vom 29.12.2026

601 Ereignisse, 24 tatsächliche MQTT-Steuerbefehle und 24 passende positive Gerätequittungen, Latenz 347–1298,9 ms; 7 HTTP 200 für aktive Befehle, 17 HTTP 504 für Standby. Keine fremden Befehle in den sechs beobachteten Schreibtopic-Abos. Die ersten nach dem Stopp eingegangenen Limit-Reports kamen nach rund 8,3–8,6 s; autoModel=0 wurde nach 9,3–9,7 s gemeldet. Beide Limits blieben bei 1200 W. Zwei Speicher meldeten nach 90 s Standby 1201 W Netzladen. KEIN properties/write zum Nullsetzen war im Mitschnitt enthalten. Das vorherige 3,2-s-Transaktionsbudget reichte für die Rückleseprüfung nicht aus.

Der Mitschnitt belegt nicht, dass die zweite Schreibphase auf echter Hardware funktioniert. Es liegen noch keine realen Antworten auf diese Schreibphase vor. Die neue Ausführung wurde mit einem simulierten Broker anhand der beobachteten Zeitverzögerungen getestet, nicht an echten Hypern.

## Ablauf

- Ein vollständiger autorisierter 0-W-POST startet pro Speicher einen Standby-Auftrag. MQTT deviceAutomation-Aus bleibt wie in 0.6.4.
- HTTP-Budget weiterhin 3,2 s (Controller wartet höchstens 4 s). Erfolg nur bei den frischen, tatsächlich gemeldeten Nullzuständen; andernfalls HTTP 504. Der Auftrag bleibt im RAM erhalten. Die Anzeige trennt „Standby noch nicht bestätigt“ von einem endgültigen Fehler.
- Der nächste gültige 0-W-POST derselben autorisierten Quell-IP, Gerätezuordnung, Verbindung und Freigabe setzt die bestehende Transaktion fort. Warten ohne neue Sendung liefert bei noch fehlenden Daten sofort 504 statt erneut 3,2 s zu blockieren.
- Nach dem ursprünglichen Stopp müssen autoModel=0 und beide Limits als nach diesem Stopp empfangene Werte vorliegen und jeweils höchstens 30 s alt sein. Ausschließlich noch von 0 verschiedene, zulässige Limits werden im bestehenden properties/write-Format einmal auf 0 geschrieben. Der Zustand wird unter demselben Lock unmittelbar vor dem Publish erneut geprüft.
- Anschließend werden nach der Nullsetzung empfangene Reports für autoModel=0, inputLimit=0, outputLimit=0 sowie beide gemessenen Leistungsrichtungen <=10 W verlangt. Bis dahin bleibt HTTP 504. Positiver Geräte-Ack allein ist kein Stillstand. Bereits abgeschlossener Auftrag wird nur mit weiterhin aktuellen passenden Werten wieder als Erfolg gemeldet. Bei nachgewiesener Zustandsänderung ist ein neuer ausdrücklicher Stopp möglich.
- Bei altem oder fehlendem Report, Abweisung, PUBACK-Fehler, fremdem/unklarem beobachtetem Befehl, neuem Sollwert, Einstellungsschreibvorgang, Freigabe-/Konfigurationsänderung, Identitätskonflikt oder Verbindungsverlust keine Fortführung mit veraltetem Auftrag. Eine Ablehnung oder nicht bestätigter Auftrag nach 120 s sperrt weitere Schreibschritte dieses Auftrags, bis eine neue Freigabe oder ein neuer gültiger anderer Befehl erteilt wurde. Kein Wiederholungsversand bereits gesendeter Phasen.
- Keine automatische spätere Leistungsänderung im MQTT-Callback, Zeitgeber oder Hintergrund. Der Controller muss erneut 0 W anfordern. Im realen Mitschnitt kamen solche Anfragen in rund 13–14 s Abstand. Ohne erneute Anforderung geht die zweite Phase nicht weiter. Die bekannte Controller-Lücke nach HTTP-Fehler bleibt separat offen. Kein Autoregeln, keine Änderung von SoC-/Schutzgrenzen, kein hemsEP.

## Diagnose & Update

0.6.4-Mitschnitt bleibt aktiv, zusätzliche Ereignisse standby_phase, standby_resume, standby_complete, standby_cancelled, standby_failed. Status pro Gerät unter Diagnose → Standby-Aufträge. Die bisherige Freigabedatei aus 0.6.4 erhält absichtlich keine automatische Freigabe für den geänderten Schreibpfad (confirmationVersion 2); Gerätezuordnung, Repo/App-Slug, Ports bleiben gleich. Aufträge sind nie persistent. QoS 1, PUBACK-Prüfung, Report-Format/60-s-getAll und bestehende Schutzmechanismen bleiben unverändert.

Der RAM-Ringpuffer bleibt 16.000 Ereignisse groß; vor Neustart exportieren. Keine persönlichen Daten aus dem realen Mitschnitt befinden sich im Paket. Die Testfälle verwenden synthetische Kennungen und die gemessenen Verzögerungen. Für Prüfung auf Hardware bitte die Installationsanleitung beachten.
