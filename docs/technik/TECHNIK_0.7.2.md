# 0.7.2 – Abgelaufene Standby-Vorprüfung

## Befund am 02.01.2027 (0.7.1)

Im parallelen Controller- und MQTT-Mitschnitt wurde nach einem positiv
quittierten niedrigen Ladesollwert eine 0-W-Anforderung gestellt. Die
Vorprüfung wartete auf aktuelle Modell- und Limitwerte; sie hatte
lediglich eine Leseabfrage ausgelöst und keinen Steuerbefehl versucht.
Passende Reports folgten, aber die nächste 0-W-Anforderung kam erst
138 Sekunden nach der ersten. Der Auftrag wurde deshalb nach Ablauf
des 120-s-Fensters als fehlgeschlagen markiert. Spätere 0-W-Anforderungen
blieben hängen, bis ein neuer von null verschiedener Sollwert erschien.

## Änderung

Bei einer neu validierten, expliziten 0-W-Anforderung derselben Quell-IP
darf ausschließlich eine abgelaufene, noch schreibfreie Vorprüfung
ersetzt werden. Der neue Auftrag durchläuft die vorhandene Vorprüfung
mit deren unveränderten Anforderungen an Modell, Limitwerte und
Frische. Die Prüfung, ob eine Steuerung versucht wurde, nutzt die
Transaktionsschritte, die vor Veröffentlichung des Steuertelegramms
registriert werden. Ein abgelaufener Auftrag nach einem Schreibversuch
oder eine Geräteablehnung bleiben gesperrt.

Keine automatische Steuerung, Wiederholung oder Fortsetzung durch
Hintergrundprozesse, keine Änderung des 120-s-Fensters, der
Reportfrische, des Regeltakts oder der Übersetzung. Physischer
Stillstand wird weiterhin ausschließlich durch die vorhandenen
aktuellen MQTT-Werte bestätigt. Im laufenden Mitschnitt protokolliert
das Ereignis `standby_preflight_restart` die Ersetzung.

## Validierung

225 Python-Tests unter Linux (218 bisherige, 7 neue) und
DOM-Simulation bestanden. Die neue Regression bildet insbesondere
die zeitlich verzögerte 0-W-Folgeanforderung nach. Kein Geräteschreibzugriff,
kein HAOS-Build und kein Hardwaretest der 0.7.2. Der Einfluss auf die
reale Netzregelung muss im Betrieb überprüft werden. Sicherheitsversion 6
bleibt unverändert; keine neue Option und keine Migration.
