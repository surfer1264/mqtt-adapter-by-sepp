"""Optional access management. Never publishes MQTT or runs a regulator."""
import json
import os
import urllib.request
import urllib.error
from pathlib import Path
import cloud_mqtt_guard as cg
import cloud_mqtt_probe as cp
import wan_control as wc

MANAGER = "select.zendure_manager_operation"
MODES = {"off", "manual", "smart", "smart_discharging", "smart_charging", "store_solar"}

class AccessError(ValueError):
    pass

def manager_request(action):
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise AccessError("HA-Core-API nicht verfügbar.")
    base = "http://supervisor/core/api/"
    if action == "state":
        req = urllib.request.Request(base + "states/" + MANAGER,
            headers={"Authorization":"Bearer "+token}, method="GET")
    elif action == "off":
        req = urllib.request.Request(base + "services/select/select_option",
            data=json.dumps({"entity_id":MANAGER,"option":"off"}).encode(),
            headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"}, method="POST")
    else:
        raise AccessError("Nicht freigegebene Manager-Aktion.")
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), wc.NoRedirect())
        with opener.open(req, timeout=10) as resp:
            raw=resp.read(1024*1024+1)
        if len(raw)>1024*1024: raise AccessError("HA-Antwort zu groß.")
        return json.loads(raw)
    except AccessError:
        raise
    except (OSError,ValueError,TypeError):
        raise AccessError("Zendure Manager über HA-Core nicht erreichbar oder Anfrage abgelehnt.") from None

class Manager:
    def __init__(self,call=None):
        self.call=call or manager_request
    def status(self):
        raw=self.call("state")
        if not isinstance(raw,dict) or raw.get("entity_id")!=MANAGER:
            raise AccessError("Zendure Manager nicht eindeutig erkannt.")
        mode=raw.get("state")
        if mode not in MODES: raise AccessError("Zendure Manager nicht verfügbar oder unbekannter Zustand.")
        return {"entity":MANAGER,"mode":mode,"off":mode=="off"}
    def off(self,body):
        if body.get("confirm") is not True: raise AccessError("Manager-Abschaltung ausdrücklich bestätigen.")
        before=self.status()
        if body.get("mode")!=before["mode"]:raise AccessError("Manager-Betriebsmodus geändert. Status neu abfragen.")
        if before["off"]:return dict(before,verified=True,message="Bereits OFF; kein erneuter Abschaltbefehl.")
        try:self.call("off")
        except AccessError:
            raise AccessError("OFF-Anfrage nicht bestätigt; Zustand neu abfragen. Keine automatische Wiederholung.") from None
        after=self.status()
        return dict(after,verified=after["off"],message="Manager OFF bestätigt." if after["off"] else "Manager OFF noch nicht bestätigt; Status erneut abfragen.")

class Access:
    def __init__(self,bridge,root=Path("/homeassistant/.storage")):
        self.b=bridge
        self.root=root
        self.guard=cg.Guard(bridge.path)
        self.diagnosis=cp.CloudDiagnosis(self.guard.firewall.precheck)
        self.wan=wc.WanControl(bridge.path)
        self.manager=Manager()
    def context(self):
        b=self.b
        with b.lock:
            ds=[dict(d) for d in b.devices]
            limit=min(90,b.opts["report_timeout_seconds"])
            rows=[]
            for d in ds:
                ts=b.cache.get((d["prodkey"],d["deviceId"]),{}).get("ts")
                age=b.clock()-ts if ts is not None else None
                try:
                    b.report(d)
                    ready=age is not None and 0<=age<=limit
                    reason="Aktuell" if ready else "Report fehlt oder älter als Prüfgrenze"
                except Exception as exc:
                    ready=False;reason="Kein gültiger lokaler Report"
                rows.append(dict(name=d["name"],label=d["label"],age=round(age,1) if age is not None and age>=0 else None,ready=ready,reason=reason))
            fresh=bool(rows) and b.connected and all(r["ready"] for r in rows)
            return (self.root,ds,b.broker_host,fresh,b.opts["cloud_mqtt_test_enabled"]),dict(maxAgeSeconds=limit,rows=rows,fresh=fresh)
    def guard_inputs(self):return self.context()[0]
    def cloud(self,action,body):
        if action=="guard-off":return self.guard.disable(body)
        if not self.b.opts["cloud_mqtt_test_enabled"]:raise AccessError("Cloud-MQTT-Sperroption in App-Konfiguration aktivieren.")
        with self.guard.lock:
            params,check=self.context()
            desired=self.guard.snapshot()["desired"]
            if action=="targets":return self.guard.update_policy(*params,body)
            if action not in ("inspect","guard-on"):raise AccessError("Unbekannte Cloud-Aktion.")
            if action=="guard-on" and desired:raise AccessError("Cloud-Sperre zuerst freigeben.")
            preview=self.diagnosis.inspect(*params,desired=desired,policy=self.guard.policy,policy_error=self.guard.policy_error)
            if action=="guard-on":return self.guard.enable(*params,preview,body)
            return dict(preview,guard=self.guard.snapshot(),localReportCheck=check)
    def wan_action(self,action,body):
        b=self.b
        if not b.opts["wan_control_enabled"]:raise AccessError("FRITZ!Box-Zugriff in App-Konfiguration aktivieren.")
        with b.lock:
            if not b.host:raise AccessError("HA-LAN-IP zuerst eindeutig ermitteln oder konfigurieren.")
            ds=[dict(d) for d in b.devices]
            excluded_ips={b.host,b.broker_host}|set(b.allowed_ips)|set(b.policy["ips"] if b.policy else [])
            excluded_macs=set()
        if action=="status":return self.wan.discover(ds,excluded_ips,excluded_macs)
        if action=="confirm":return self.wan.confirm(ds,excluded_ips,excluded_macs,body)
        if action=="set":return self.wan.set_access(ds,excluded_ips,excluded_macs,body)
        raise AccessError("Unbekannte FRITZ!Box-Aktion.")
    def manager_action(self,action,body):
        b=self.b
        if not b.opts["manager_control_enabled"]:raise AccessError("Manager-Zugriff in App-Konfiguration aktivieren.")
        if action=="status":return self.manager.status()
        if action!="off":raise AccessError("Unbekannte Manager-Aktion.")
        # No writes may be pending or persistently authorized during the handover.
        with b.lock:
            if b.grants or b.policy or b.pending or b.stop_jobs or b.active_jobs:
                raise AccessError("GRID-Schreibweg zuerst auf Nur Lesen setzen; laufende Anfragen beenden.")
        return self.manager.off(body)
    def snapshot(self):
        return dict(cloudEnabled=self.b.opts["cloud_mqtt_test_enabled"],wanEnabled=self.b.opts["wan_control_enabled"],
                    managerEnabled=self.b.opts["manager_control_enabled"],guard=self.guard.snapshot())
