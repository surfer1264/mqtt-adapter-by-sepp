"""Optional, explicit FRITZ!Box per-device WAN access through HA Core.
No router credentials, broker operations, arbitrary services, or startup changes.
"""
import hashlib
import ipaddress
import json
import os
import re
import urllib.request
import urllib.error
from pathlib import Path
import access_store as ns

MAX_REPLY = 2 * 1024 * 1024
# Home Assistant uses localized entity IDs for the same FRITZ!Box switch.
ENTITY = re.compile(r"switch\.[a-z0-9_]+_(?:internet_access|internetzugang)(?:_[0-9]+)?\Z")
MAC = re.compile(r"[0-9a-f]{2}(?::[0-9a-f]{2}){5}\Z")
# Static template, no user-supplied expressions. Device trackers provide hardware
# identity and actual router IP; the switch must belong to the same HA device.
TEMPLATE = """{% set es = integration_entities('fritz') %}
{% set out = namespace(rows=[]) %}
{% for t in es if t.startswith('device_tracker.') %}
{% set d = device_id(t) %}
{% set ip = state_attr(t,'ip') or state_attr(t,'ip_address') %}
{% set mac = state_attr(t,'mac') or state_attr(t,'mac_address') %}
{% if d and ip and mac %}
{% set s = namespace(items=[]) %}
{% for e in es if e.startswith('switch.') and device_id(e)==d %}
{% set s.items = s.items + [dict(entity=e, state=states(e))] %}
{% endfor %}
{% set out.rows = out.rows + [dict(tracker=t,device=d,ip=ip|string,mac=mac|string,
host=state_attr(t,'host_name') or '', label=device_attr(d,'name_by_user') or device_attr(d,'name') or '',
present=states(t),switches=s.items)] %}
{% endif %}
{% endfor %}
{{ out.rows | to_json }}"""
class WanError(ValueError):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise WanError("Weiterleitung der lokalen HA-Anfrage abgelehnt.")

def request(path, body):
    if path not in ("template","services/switch/turn_on","services/switch/turn_off"):
        raise WanError("Nicht freigegebene HA-Aktion.")
    token=os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise WanError("HA-Core-API nicht verfügbar.")
    req=urllib.request.Request("http://supervisor/core/api/"+path,
        data=json.dumps(body).encode(),method="POST",
        headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(req,timeout=10) as response:
            raw=response.read(MAX_REPLY+1)
        if len(raw)>MAX_REPLY:
            raise WanError("HA-Antwort zu groß.")
        return json.loads(raw)
    except WanError:
        raise
    except urllib.error.HTTPError as e:
        raise WanError("HA-Core-API hat die Anfrage abgelehnt (HTTP %d)."%e.code) from None
    except (OSError,ValueError,TypeError):
        raise WanError("HA-Core-API nicht erreichbar oder ungültige Antwort.") from None

def mac_address(value):
    if not isinstance(value,str):
        raise WanError("MAC-Adresse fehlt.")
    mac=value.lower().replace("-",":")
    if not MAC.fullmatch(mac) or int(mac[:2],16)&1 or mac=="00:00:00:00:00:00":
        raise WanError("Ungültige Hardware-MAC.")
    return mac

def norm(value):
    return re.sub(r"[^a-z0-9]","",value.lower()) if isinstance(value,str) else ""

def identity(d):
    return "|".join((d["prodkey"],d["deviceId"],d["sn"]))

def matches(d,r):
    # A name is a discovery hint ONLY. First explicit confirmation pins the MAC.
    # Common router naming convention: Hyper2000-01-130.
    names={norm(d["label"]),norm(d["name"]),norm(d["sn"])}-{""}
    candidate={norm(r["host"]),norm(r["label"])}-{""}
    octet=r["ip"].rsplit(".",1)[-1]
    return bool(candidate & (names | {n+octet for n in names}))

class WanControl:
    def __init__(self,path,call=None):
        self.path=Path(path)/"wan_targets.json"
        self.call=call or request

    def saved(self):
        if not self.path.exists():
            return {}
        try:
            if self.path.stat().st_size>65536:raise ValueError()
            data=json.loads(self.path.read_text())
            if not isinstance(data,dict):raise ValueError()
            return {k:mac_address(v) for k,v in data.items() if isinstance(k,str)}
        except (OSError,ValueError,TypeError):
            raise WanError("Gespeicherte FRITZ!Box-Zuordnung ungültig.") from None

    def inventory(self,excluded_ips,excluded_macs):
        rows=self.call("template",{"template":TEMPLATE})
        if not isinstance(rows,list) or len(rows)>4096:
            raise WanError("FRITZ!Box-Geräteliste nicht lesbar.")
        result=[]
        for r in rows:
            if not isinstance(r,dict):continue
            try:
                ip=ns.private_ip(r.get("ip"))
                mac=mac_address(r.get("mac"))
            except (TypeError,ValueError):continue
            if ip in excluded_ips or mac in excluded_macs:continue
            # Explicitly exclude locally administered addresses: virtual MACs
            # used by this bridge and other emulated hardware are not targets.
            if int(mac[:2],16)&2:continue
            if not isinstance(r.get("tracker"),str) or not re.fullmatch(r"device_tracker\.[a-z0-9_]+",r["tracker"]):continue
            if not isinstance(r.get("device"),str) or not r["device"]:continue
            sw=r.get("switches",[])
            if not isinstance(sw,list):continue
            sw=[s for s in sw if isinstance(s,dict) and isinstance(s.get("entity"),str) and ENTITY.fullmatch(s["entity"])]
            switch=sw[0] if len(sw)==1 else {}
            result.append(dict(ip=ip,mac=mac,host=str(r.get("host") or "")[:128],
                label=str(r.get("label") or "")[:128],tracker=r["tracker"],device=r["device"],
                present=r.get("present"),entity=switch.get("entity",""),
                state=switch.get("state","unknown")))
        return result

    def discover(self,devices,excluded_ips,excluded_macs):
        pinned=self.saved()
        rows=self.inventory(excluded_ips,excluded_macs)
        results=[]
        for d in devices:
            key=identity(d) if d["sn"] else ""
            base=dict(name=d["name"],label=d["label"],sn=d["sn"],ip="",mac="",entity="",
                      state="unknown",confirmed=False,ready=False,reason="Kein eindeutiger FRITZ!Box-Tracker.")
            if not key:
                base["reason"]="Seriennummer fehlt; zuerst GRID-Gerät zuordnen."
                results.append(base);continue
            pin=pinned.get(key)
            candidates=[r for r in rows if (r["mac"]==pin if pin else matches(d,r))]
            if len(candidates)!=1:
                if len(candidates)>1:base["reason"]="Mehrdeutige Netzwerkzuordnung."
                elif pin:base["reason"]="Bestätigte MAC nicht mehr in FRITZ!Box-Tools gefunden."
                results.append(base);continue
            r=candidates[0]
            # One physical MAC / IP / switch in the entire inventory only.
            if any(sum(x[k]==r[k] for x in rows)>1 for k in ("ip","mac","device","tracker")) or (
                    r["entity"] and sum(x["entity"]==r["entity"] for x in rows)>1):
                base["reason"]="Doppelte IP-, MAC- oder Routerzuordnung."
                results.append(base);continue
            confirmed=pin==r["mac"]
            reason=("Zuordnung einmal bestätigen." if not confirmed else
                    "Kein eindeutiger Internetzugangsschalter erkannt. Entität in FRITZ!Box Tools prüfen." if not r["entity"] else
                    "FRITZ!Box-Schalter nicht verfügbar." if r["state"] not in ("on","off") else
                    "Gerät nicht als verbunden gemeldet." if r["present"]!="home" else "Bereit")
            results.append(dict(base,ip=r["ip"],mac=r["mac"],routerName=r["host"] or r["label"],
                tracker=r["tracker"],entity=r["entity"],state=r["state"] if r["state"] in ("on","off") else "unknown",
                confirmed=confirmed,ready=confirmed and reason=="Bereit",reason=reason))
        for r in results:
            if r["mac"] and sum(x["mac"]==r["mac"] for x in results)>1:
                r.update(confirmed=False,ready=False,reason="Mehrere Hyper passen zu demselben Router-Gerät.")
        # Revision excludes state (which can change as a result of a command),
        # but binds all target identities, IPs, MACs, and exact entity IDs.
        fingerprint=[{k:r[k] for k in ("name","sn","ip","mac","entity","confirmed")} for r in results]
        revision=hashlib.sha256(json.dumps(fingerprint,sort_keys=True).encode()).hexdigest()
        return dict(rows=results,revision=revision,allReady=bool(results) and all(r["ready"] for r in results))

    def confirm(self,devices,excluded_ips,excluded_macs,body):
        if body.get("confirm") is not True:raise WanError("Zuordnung bitte bestätigen.")
        result=self.discover(devices,excluded_ips,excluded_macs)
        if body.get("revision")!=result["revision"]:raise WanError("Netzwerkzuordnung hat sich geändert. Neu erkennen.")
        rows=result["rows"]
        if not rows or any(not r["mac"] for r in rows) or len({r["mac"] for r in rows})!=len(rows):
            raise WanError("Nicht alle Hyper sind eindeutig erkannt.")
        pins=self.saved()
        for d,r in zip(devices,rows):pins[identity(d)]=r["mac"]
        ns.write_json(self.path,pins)
        return self.discover(devices,excluded_ips,excluded_macs)

    def set_access(self,devices,excluded_ips,excluded_macs,body):
        if body.get("confirm") is not True or type(body.get("allow")) is not bool:
            raise WanError("Internetänderung ausdrücklich bestätigen.")
        before=self.discover(devices,excluded_ips,excluded_macs)
        if body.get("revision")!=before["revision"]:raise WanError("Netzwerkzuordnung hat sich geändert. Neu erkennen.")
        names=body.get("names")
        if not isinstance(names,list) or not names or any(not isinstance(n,str) for n in names) or len(set(names))!=len(names):
            raise WanError("Hyper-Auswahl ungültig.")
        chosen=[r for r in before["rows"] if r["name"] in names]
        if len(chosen)!=len(names) or not all(r["ready"] for r in chosen):
            raise WanError("Nicht alle ausgewählten Hyper sind eindeutig und schaltbereit.")
        goal="on" if body["allow"] else "off"
        entities=[r["entity"] for r in chosen if r["state"]!=goal]
        error=""
        if entities:
            try:self.call("services/switch/turn_"+goal,{"entity_id":entities})
            except WanError:error="HA-Aktion nicht bestätigt. Keine automatische Wiederholung."
        try:after=self.discover(devices,excluded_ips,excluded_macs)
        except WanError:
            return dict(rows=before["rows"],revision="",allReady=False,verified=False,
                        message="Anfrage möglicherweise ausgeführt; aktueller Status nicht lesbar. Neu erkennen.")
        actual={r["name"]:r for r in after["rows"]}
        verified=after["revision"]==before["revision"] and all(n in actual and actual[n]["ready"] and actual[n]["state"]==goal for n in names)
        return dict(after,verified=verified,message=error or (
            "FRITZ!Box-Schalter melden den gewünschten Zustand." if verified else
            "Anfrage gesendet; Zustand noch nicht vollständig bestätigt. Status in ca. 30 Sekunden prüfen."))
