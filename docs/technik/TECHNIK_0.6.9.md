# Technische Notiz – 0.6.9

## Abgrenzung

Basis ist das unveränderte GRID-Leistungsprotokoll der 0.6.8. Die drei Zugriffsfunktionen sind eine optionale, getrennte Admin-Ebene. Keine neue Leistungslogik, kein zusätzlicher MQTT-Client, keine automatische Rückschaltung von Manager OFF auf SMART. Die ursprüngliche HA-Bridge 0.5.15 bleibt eigenständig.

## Cloud-MQTT

Die 0.5.15-Implementierung für DNS-/IP-Validierung, temporäre nftables-Zielsets, Trockenprüfung, Zielrevision, explizite Bestätigung und Erneuerung wird mit eigenen Datenpfaden und der getrennten Tabelle `zgrid_cloud_mqtt_guard` verwendet. Nur Zendure-Domains aus dem vorhandenen lokalen `zendure_ha.storage` zulässig. Keine ZHA-Tokenabfrage, kein Cloud-Login, keine Speicherung von Zugangsdaten. Alle GRID-Hyper müssen eindeutig zur ZHA-Geräteliste passen. Vor Erstaktivierung und Änderungen bei aktiver Sperre sind aktuelle lokale Reports erforderlich (maximal 90 s). Die periodische Erneuerung alle 30 s prüft die gespeicherte Identität sowie DNS und Firewall; sie erneuert 300-s-Ziel-Leases. Fehler können zum Auslaufen der Sperre führen. Freigabe löscht nur die eigene Tabelle. Die ältere HA-Bridge-Tabelle bleibt unangetastet. Der HA-Host blockiert öffentliche Ziel-IP und exakt einen bestätigten TCP-MQTT-Port (1883/8883); eine DNS-Änderung oder eine andere Cloud-Schnittstelle kann zusätzliche Maßnahmen erfordern. Kein Nachweis einer vollständigen Internetsperre.

## FRITZ!Box

Die 0.5.15-Zuordnungslogik verwendet ausschließlich die Home-Assistant-Core-API und die FRITZ!Box-Tools-Entitäten. Es werden nur selektierte, auf bestätigte MACs gepinnte, eindeutig zugeordnete reale Hyper geschaltet. Virtuelle/lokal administrierte MACs, HA-IP, bekannter Broker und freigegebene Controller-IPs werden ausgeschlossen. Keine FRITZ!Box-Zugangsdaten, keine Änderung der Router-Konfiguration außerhalb dieser HA-Schalter. Die Zuordnung wird explizit bestätigt. Router-Rückmeldung kann verzögert sein; keine automatische Wiederholung.

## Manager OFF

Die optionale Schaltung verwendet nur GET `states/select.zendure_manager_operation` und POST `services/select/select_option` mit Option OFF. Zustand und Entitätsidentität werden vor und nach dem Aufruf geprüft. Ein bereits bestätigtes OFF sendet keinen weiteren Befehl. Die UI zeigt den zuletzt abgefragten Modus. Ein vorhandener GRID-Schreibweg oder ausstehende Transaktionen verhindert die OFF-Aktion. Der Zustand wird nicht fortlaufend überwacht; andere Automationen könnten ihn ändern. Kein automatischer SMART-Wechsel und keine automatische Wiederfreigabe. Die physische Abschaltung muss separat am Gerät geprüft werden. Der ursprüngliche ZHA-Code kann beim einmaligen Übergang auf OFF die Hyper stoppen.

## Rechte und Bedienung

Die drei Funktionen sind im App-Schema standardmäßig AUS. HA-Core-API und read-only HA-Konfigurationsmount sowie NET_ADMIN werden für die optionalen Funktionen deklariert; das Paket enthält nftables und iproute2. Aktionen laufen nur über den bestehenden Ingress mit Admin-Zugriff, JSON und benutzerdefiniertem Header, nicht über die GRID-Hardware-HTTP-Fassade. Separate Admin-Sperre serialisiert Änderungen. Externe HA- und Firewall-Anfragen laufen nicht unter dem MQTT-Daten-Lock. Keine fremden Firewalltabellen ändern. Backup des aktiven Cloud-Sperrwunschs ist ausgeschlossen; normale Gerätesicherung enthält weiterhin keine Zugänge oder Freigaben.

Die tatsächlichen Rechte im HAOS-Container, der Docker-Build, die FRITZ!Box-Integration und echte Hardware sind noch nicht verifiziert.
