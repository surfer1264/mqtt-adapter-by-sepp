# GRID 0.6.11 – Manueller Diagnosemitschnitt

Die Aufzeichnung beginnt nicht mehr automatisch. Die Start-/Stopp-Endpunkte
sind ausschließlich im autorisierten HA-Ingress per POST verfügbar. Bei
inaktiver Aufzeichnung überspringt Bridge die Trace-Hooks und die zusätzliche
Trace-Richtungsberechnung. Operative MQTT-Subscriptions, Cache, Fremdbefehl-
Überwachung, Regelübersetzung, Bestätigung und Polling bleiben unverändert.

Der Start erzeugt einen neuen begrenzten Ringpuffer (16.000 Ereignisse).
Ein bestehender beendeter Mitschnitt wird nur nach expliziter Bestätigung
ersetzt. Das Stoppen beendet ausstehende optionale Leistungs-Nachprüfungen
mit dokumentiertem Abbruchgrund; es beendet keine Steuertransaktionen.
Das Diagnosejournal bleibt danach unverändert exportierbar, auch nach
MQTT-Wiederverbindung. Bei App-Neustart ist das Journal leer und inaktiv.
Die Aufnahme kann auch während einer laufenden Regelung begonnen werden;
bereits begonnene Steuertransaktionen können dadurch nur teilweise im
neuen Mitschnitt enthalten sein. Keine zusätzliche Geräteabfrage oder
Steueraktion wird ausschließlich durch Start oder Stopp ausgelöst.

Die Aufzeichnung läuft nach manuellem Start bis Stopp oder App-Neustart,
auch wenn das Webfenster geschlossen wird. Normaler Gerätebetrieb sowie
alle Cloud-/FRITZ!Box-/Manager-Funktionen aus 0.6.10 bleiben unabhängig.
