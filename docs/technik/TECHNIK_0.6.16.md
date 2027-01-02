# GRID 0.6.16 – Gerätekontrollquittung / realer Standby
Stand 01.01.2027, Basis: ausgeliefertes Gesamtpaket 0.6.15.

## Befund (lokale Systemzeit MEZ)
Mitschnitt 10:16:40–10:25:08, Controller-Log 10:16:09–10:24:55.
- 222/222 HTTP-Leseantworten erfolgreich, mittlere Serverzeit 2,329 ms.
- 165 HTTP-Schreibanforderungen: 143 Ladebefehle HTTP 200, ein Ladebefehl (Hyper 01, ACK fehlte) HTTP 504, 21 Standby-HTTP-504.
- 161 MQTT-Schreibtelegramme, 161 Brokerquittungen, 160 positive Gerätequittungen. 17 tatsächliche Automation-Aus-Befehle positiv quittiert, bei HTTP-Rückmeldung noch nicht alle realen Stillstandsfelder vorhanden. Vier Standby-Anforderungen ohne neues Aus-Telegramm. Kein fremder beobachteter Befehl. In allen 17 Aus-Fällen waren im vorangegangenen Cache Modell 8 und beide Limits 0 enthalten. Die bisherige Vorprüfung entschied bereits über die Zulässigkeit des Telegramms.
- Median Gerätequittung 871,9 ms; Median erste passende Leistungsmeldung (32 beobachtete Treffer) 8,081 s. Diese Zeit ist kein reiner MQTT-Transport- oder physikalischer Reaktionszeitmesswert.
- Controller: 46 übersprungene Takte; von 45 vollständig erfassten Zyklen mit drei erfolgreichen Befehlen hatten 44 einen übersprungenen Takt. Das bleibt ein separates serielles Timing-Problem, nicht nur eine Standby-Fehlerfolge.
- 0 Energie-Topic-Meldungen trotz 3/3 akzeptierter Abonnements. Diese Information bleibt reine Diagnose.

## Geänderte Antwortsemantik
Nur der tatsächliche, einstufige Automation-Aus-Befehl (Modell 8 -> Modell 0) mit bereits nach bisherigen Regeln bestätigten Null-Limits kann eine vorgezogene Gerätequittierung erhalten. Voraussetzung: gültiger exklusiv freigegebener HTTP-Auftrag, aktuelle eindeutige Route, vollständige Beobachtung der sechs Schreibtopics, unverändert passende MQTT-Clientinstanz, Broker-PUBACK und korrelierte positive Gerätequittung mit genau der erwarteten Message-ID/Reply-Topic. Widersprüchliche oder gelöschte Mode-/Limit-Felder widerrufen die Berechtigung. Physische Bestätigung, wenn bereits vorhanden, hat Vorrang.

- HTTP 200, status=device_confirmed, applied=null, standbyPending=true: nur Befehl quittiert, **nicht** Stillstand bestätigt.
- HTTP 200, status=state_confirmed, applied=true: der tatsächliche Zustand erfüllt die bisherigen strengen Kriterien (Modell 0, beide Limits 0, beide Leistungswerte <=10 W; alle nötigen Felder seit dem betreffenden MQTT-Schreibvorgang empfangen und höchstens 30 s alt).
- HTTP 504: fehlende Bestätigung/Vorprüfung oder ausstehende Bestätigung außerhalb des kurzen ACK-Fensters. Negative Geräteantwort weiterhin HTTP 502. Fehler der Vor-Nullsetzung/Mehrschritt-Cleanup bleiben strikt behandelt.

Ein identischer expliziter Folge-Stop kann innerhalb von 10 s ab tatsächlichem Aus-Telegramm dieselbe Gerätequittung ohne Nachsendung erhalten. Bei neuem Sollwert, Einstellung, Fremdbefehl, Freigabe- oder Verbindungsverlust wird der alte Auftrag wie bisher verworfen. Ein bestätigter Aus-Befehl, der noch nicht in Ruhe ist, bleibt als offener Job gespeichert. Die passive Meldung darf den Job erst nach vollständiger echter Zustandsbestätigung als abgeschlossen markieren. Sie löst keine Steuertelegramme aus. Bereits vorhandene bedarfsabhängige/regelmäßige getAll-Abfragen bleiben; fehlende reale Bestätigung nach 120 s bzw. nachträgliche Ablehnung werden als Fehler angezeigt und protokolliert. Keine Wiederholung von Steuerbefehlen im Hintergrund. Nachfolgeaufträge verbleiben in der Verantwortung des einzigen Controllers, einschließlich seiner Richtungssperre; keine neue Regelung in der Bridge.

## Freigabe und Grenzen
App-Option standby_ack_enabled standardmäßig true; false aktiviert die unveränderte strenge HTTP-Bestätigung. Sicherheitsversion 6, nach Upgrade neu freigeben. Dashboard, Controller 5.4.2/KVS, Sollwerte, Ladegrenzen, Abfragetakt, Cache, MQTT-Übersetzung, Cloud-/FRITZ!Box-/Manager-Steuerung und Mitschnitt-Start/Stopp unverändert. 17 frühere Fehler fallen grundsätzlich in den untersuchten Quittungstyp; das ist keine Vorhersage des tatsächlichen Ergebnisses (neue HTTP-Antwort beeinflusst den Controller und dadurch den weiteren Ablauf). Die vier übrigen Standby-Anfragen und der fehlende Lade-ACK werden nicht pauschal als erfolgreich behandelt. Neue Version nur offline geprüft; ein tatsächliches Firmware-Verhalten und Netzregelgüte sind nicht belegt. Ein längeres Controller-Intervall von 6000 ms ist ein separater Test, nicht Teil des Updates.
