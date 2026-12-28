"""Standalone GRID bridge derived from 0.5.10; no Zendure-HA runtime."""
from __future__ import annotations
import copy
import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import signal
import socket
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import supervisor_api as sup
from translator import hyper_command, TranslationError

VERSION="0.6.2"
INGRESS_IP="172.30.32.2"
ID=re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
NAME=re.compile(r"[A-Za-z0-9_-]{1,48}\Z")
HYPER_KEYS={"gda3tb","b3dxda","ja72u0"}
REPORTS={"properties/report","properties/read/reply"}
REPORT_POLL_INTERVAL=60
MAX_MESSAGE=262144
MAX_DEVICES=64
MAX_DISCOVERED=128
# Fixed diagnostic categories only. Never persist or echo rejected request
# payloads, arbitrary property names, headers, passwords or tokens.
WRITE_REJECTION_REASONS={
    "preparation":"Deinstallationsvorbereitung aktiv",
    "device":"Nicht unterstützter oder nicht zugeordneter Speicher",
    "not_armed":"Schreibweg für diesen Speicher nicht freigegeben",
    "source_ip":"Quell-IP nicht freigegeben",
    "virtual":"Virtueller Schreibweg nicht freigegeben",
    "mqtt":"MQTT nicht verbunden",
    "report":"Kein aktueller, eindeutig zugeordneter Gerätereport",
    "body":"Ungültige JSON-Anfrage oder nicht erlaubte Anfragefelder",
    "serial":"Seriennummer fehlt oder stimmt nicht überein",
    "id":"Ungültige Anfrage-ID",
    "complete_power":"Vollständiger Leistungsbefehl erforderlich (acMode, inputLimit, outputLimit)",
    "direction":"Widersprüchliche Richtung und Leistungsgrenzen",
    "smart_mode":"smartMode und Leistungsgrenzen widersprechen sich",
    "translation":"Nicht unterstützte Eigenschaft oder ungültiger Wert",
    "publish":"MQTT-Publish fehlgeschlagen; Freigabe zurückgenommen",
    "path":"Unbekannter HTTP-Pfad oder Gerätezuordnung",
    "relay":"Virtueller Relay-Pfad ungültig oder Relay nicht authentifiziert",
    "io":"HTTP-Anfrage konnte nicht gelesen werden",
}
DEFAULT_OPTIONS={"bridge_host":"","bridge_port":8091,"report_timeout_seconds":120}
INGRESS_PORT=8791

def log(s):
    print(datetime.now().astimezone().isoformat(timespec="seconds")+" | "+s,flush=True)

def finite(v):
    if isinstance(v,float):return math.isfinite(v)
    if isinstance(v,dict):return all(finite(x) for x in v.values())
    if isinstance(v,list):return all(finite(x) for x in v)
    return True

def decode(raw):
    def bad(v):raise ValueError("Ungültige JSON-Zahl")
    def unique(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError("Doppelter JSON-Schlüssel")
            d[k]=v
        return d
    result=json.loads(raw,parse_constant=bad,object_pairs_hook=unique)
    if not finite(result):raise ValueError("Nicht endliche Zahl")
    return result

def private_ip(value):
    if not isinstance(value,str):raise ValueError("Private LAN-IPv4 als Text erforderlich")
    ip=ipaddress.IPv4Address(value)
    if not any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        raise ValueError("Private LAN-IPv4 erforderlich")
    return str(ip)

def write_json(path,value):
    tmp=path.with_suffix(".tmp")
    with tmp.open("w",encoding="utf-8") as f:
        os.chmod(tmp,0o600)
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def options(raw):
    if not isinstance(raw,dict):raise ValueError("Ungültige Optionen")
    o={k:raw.get(k,v) for k,v in DEFAULT_OPTIONS.items()}
    if not isinstance(o["bridge_host"],str):raise ValueError("Ungültige LAN-IP")
    if o["bridge_host"]:o["bridge_host"]=private_ip(o["bridge_host"])
    for k,low,high in (("bridge_port",1024,65535),("report_timeout_seconds",120,600)):
        if type(o[k]) is not int or not low<=o[k]<=high:raise ValueError("Ungültige Option "+k)
    if o["bridge_port"]==INGRESS_PORT:raise ValueError("Bridge-Port kollidiert mit Ingress")
    return o

def clean_devices(raw):
    if not isinstance(raw,list) or len(raw)>MAX_DEVICES:raise ValueError("Ungültige Geräteliste")
    result=[]
    for item in raw:
        if not isinstance(item,dict):raise ValueError("Ungültiges Gerät")
        d={}
        for k in ("name","label","prodkey","deviceId","sn"):
            v=item.get(k,"")
            if not isinstance(v,str) or len(v)>128:raise ValueError("Ungültiges Feld "+k)
            d[k]=v.strip()
        if not NAME.fullmatch(d["name"]):raise ValueError("URL-Name ungültig")
        if not ID.fullmatch(d["deviceId"]) or not ID.fullmatch(d["sn"]):raise ValueError("Device-ID und Seriennummer erforderlich")
        if d["prodkey"].lower() not in HYPER_KEYS:raise ValueError("Nur bekannte Hyper-2000-ProductKeys unterstützt")
        if item.get("transport","mqtt")!="mqtt":raise ValueError("Nur lokale Hyper-MQTT-Geräte")
        if item.get("hyper_proto","deviceAutomation")!="deviceAutomation":raise ValueError("Nicht unterstütztes Schreibprotokoll")
        d["label"]=d["label"] or d["name"]
        d.update(kind="hyper",product="Hyper 2000",transport="mqtt",hyper_proto="deviceAutomation")
        result.append(d)
    for k in ("name","sn"):
        vals=[d[k].lower() if k=="name" else d[k] for d in result]
        if len(vals)!=len(set(vals)):raise ValueError("Doppelte Zuordnung: "+k)
    routes=[route(d) for d in result]
    if len(set(routes))!=len(routes):raise ValueError("MQTT-Topic doppelt")
    return result

def is_hyper(d):return d["prodkey"].lower() in HYPER_KEYS
def route(d):return d["prodkey"],d["deviceId"]

# Only the HA MQTT service, via the internal hostname or private address.
def report_broker_local(host):
    if host=="core-mosquitto":return True
    try:private_ip(host);return True
    except (ValueError,TypeError):return False

def mqtt_settings():
    info=sup.supervisor("services/mqtt")
    if not isinstance(info,dict):raise ValueError("Ungültige MQTT-Dienstinformationen")
    host,port=info.get("host"),info.get("port")
    user,pw=info.get("username"),info.get("password")
    ssl=info.get("ssl",False)
    protocol=info.get("protocol","3.1.1")
    if not report_broker_local(host) or type(port) is not int or not 1<=port<=65535:
        raise ValueError("MQTT-Dienst meldet keinen unterstützten lokalen Broker")
    if not isinstance(user,str) or not user or not isinstance(pw,str) or not pw or type(ssl) is not bool or protocol not in ("3.1","3.1.1"):
        raise ValueError("MQTT-Dienst meldet unvollständige Zugangsdaten")
    return host,port,user,pw,ssl,protocol

class RequestError(Exception):
    def __init__(self,status,message):
        super().__init__(message);self.status=status

class Bridge:
    def __init__(self,path,opts,clock=time.monotonic):
        self.path=Path(path);self.path.mkdir(parents=True,exist_ok=True)
        self.opts=options(opts);self.clock=clock;self.lock=threading.RLock()
        self.devices=clean_devices(decode((self.path/"devices.json").read_bytes())) if (self.path/"devices.json").exists() else []
        self.host=self.opts["bridge_host"];self.port=self.opts["bridge_port"]
        self.broker_host="";self.broker_port=None
        self.cache={};self.conflicts=set()
        self.connected=False;self.client=None
        self.grants=set();self.allowed_ips=set()
        self.sequence=secrets.randbelow(1000000000);self.received=0;self.sent=0;self.rejected=0
        self.last={};self.message="Warte auf MQTT-Dienst"
        self.last_rejected=None;self.rejection_reasons={}
        self.poll_last_mono=None;self.poll_last_at=None
        self.poll_accepted=0;self.poll_failed=0;self.poll_last_accepted=0;self.poll_last_failed=0
        self.admin_lock=threading.Lock()
        self.policy=None
        # Policy is checked against the exact saved device configuration and broker.
        try:
            p=decode((self.path/"write_policy.json").read_bytes())
            if (isinstance(p,dict) and p.get("revision")==self.revision() and
                isinstance(p.get("names"),list) and p["names"] and
                all(isinstance(n,str) and self.find(n) is not None for n in p["names"]) and
                isinstance(p.get("ips"),list) and 0<len(p["ips"])<=16 and
                report_broker_local(p.get("brokerHost")) and type(p.get("brokerPort")) is int and
                1<=p["brokerPort"]<=65535):
                self.policy=dict(p,ips=sorted({private_ip(x) for x in p["ips"]}))
        except (OSError,ValueError,TypeError,KeyError):pass

    def revision(self):
        return hashlib.sha256(json.dumps(self.devices,sort_keys=True).encode()).hexdigest()

    def clear_runtime(self):
        self.grants.clear();self.allowed_ips.clear()

    def disarm(self):
        with self.lock:
            self.clear_runtime();self.policy=None
            write_json(self.path/"write_policy.json",{})

    def set_broker(self,host,port):
        with self.lock:
            self.broker_host=host;self.broker_port=port
            if self.policy and (self.policy["brokerHost"],self.policy["brokerPort"])!=(host,port):
                self.disarm()

    def check_grants(self):
        with self.lock:
            if not self.connected or self.client is None:
                self.clear_runtime();return
            desired=set(self.grants)
            if self.policy and (self.policy["brokerHost"],self.policy["brokerPort"])==(self.broker_host,self.broker_port):
                desired=set(self.policy["names"]);self.allowed_ips=set(self.policy["ips"])
            ready=set()
            for name in desired:
                d=self.find(name)
                try:r=self.report(d)
                except RequestError:continue
                if r["sn"]==d["sn"]:ready.add(name)
            self.grants=ready

    def resolve_host(self):
        if self.host:return
        try:
            interfaces=sup.supervisor("network/info")["interfaces"]
            for i in interfaces:
                if i.get("primary") and i.get("connected"):
                    for addr in i.get("ipv4",{}).get("address",[]):
                        try:self.host=private_ip(str(ipaddress.ip_interface(addr).ip));return
                        except ValueError:pass
        except (ValueError,KeyError,TypeError):pass
    def on_connect(self,client,userdata,flags,reason,*args):
        with self.lock:
            self.clear_runtime();self.cache.clear();self.conflicts.clear()
            self.connected=False;self.message="MQTT-Anmeldung fehlgeschlagen"
            if getattr(reason,"value",reason)==0:
                filters=[(prefix+"+/+/"+tail,0) for prefix in ("","/","iot/") for tail in sorted(REPORTS)]
                rc,_=client.subscribe(filters)
                if rc==0:self.message="MQTT verbunden; warte auf Subscription-Bestätigung"
    def on_subscribe(self,client,userdata,mid,reasons,*args):
        with self.lock:
            self.connected=bool(reasons) and all(0<=getattr(r,"value",r)<128 for r in reasons)
            self.message="MQTT verbunden" if self.connected else "MQTT-Abonnement abgelehnt"
            if not self.connected:self.clear_runtime();self.cache.clear()
    def on_disconnect(self,client,userdata,*args):
        with self.lock:
            self.connected=False;self.clear_runtime();self.cache.clear();self.conflicts.clear()
            self.message="MQTT getrennt – Schreibweiterleitung gesperrt"
    def find(self,name):
        return next((d for d in self.devices if d["name"]==name),None)
    def on_message(self,client,userdata,msg):
        if getattr(msg,"retain",False) or len(msg.payload)>MAX_MESSAGE:return
        normalized=msg.topic[4:] if msg.topic.startswith("iot/") else msg.topic.removeprefix("/")
        bits=normalized.split("/",2)
        if len(bits)!=3:return
        prod,dev,tail=bits
        if prod.lower() not in HYPER_KEYS or not ID.fullmatch(dev) or tail not in REPORTS:return
        try:
            body=decode(msg.payload)
            if not isinstance(body,dict) or body.get("isHA") is True:return
            if body.get("deviceId",dev)!=dev or body.get("deviceKey",dev)!=dev:return
            props=body.get("properties",{})
            if not isinstance(props,dict):return
            packs=body.get("packData",props.get("packData"))
            props={k:v for k,v in props.items() if k!="packData"}
            if not props and not isinstance(packs,list):return
            actual=body.get("sn","")
            if actual and (not isinstance(actual,str) or not ID.fullmatch(actual)):return
            r=(prod,dev)
            with self.lock:
                if not self.connected:return
                assigned=next((d for d in self.devices if d["transport"]!="zensdk" and route(d)==r),None)
                if r not in self.cache and len(self.cache)>=MAX_DISCOVERED+MAX_DEVICES and assigned is None:return
                st=self.cache.setdefault(r,{"props":{},"packs":{},"sn":"","product":"","ts":None})
                if actual:
                    rivals={route(d) for d in self.devices if d["sn"]==actual and route(d)!=r and d["transport"]!="zensdk"}
                    rivals.update(k for k,s in self.cache.items() if s["sn"]==actual and k!=r)
                    if rivals or (assigned and assigned["sn"] and actual!=assigned["sn"]) or (st["sn"] and st["sn"]!=actual):
                        self.conflicts.update(rivals|{r})
                        if any(route(d) in self.conflicts for d in self.devices):
                            try:self.disarm()
                            except OSError:log("Schreibfreigabe im RAM gesperrt; Fehler beim Löschen der gespeicherten Freigabe.")
                        return
                if r in self.conflicts:return
                if actual:st["sn"]=actual
                if isinstance(body.get("product"),str):st["product"]=body["product"][:128]
                now=self.clock()
                for k,v in props.items():
                    if v is None:st["props"].pop(k,None)
                    elif (len(st["props"])<512 or k in st["props"]) and len(k)<=128 and len(json.dumps(v,ensure_ascii=False))<=16384:
                        st["props"][k]=(v,now)
                if any(v is not None for v in props.values()):st["ts"]=now
                if isinstance(packs,list) and len(packs)<=128:
                    valid=[p for p in packs if isinstance(p,dict) and isinstance(p.get("sn"),str) and ID.fullmatch(p["sn"])]
                    ids=[p["sn"] for p in valid]
                    if type(props.get("packNum")) is int and props["packNum"]==len(packs)==len(valid)==len(set(ids)):
                        st["packs"]={k:v for k,v in st["packs"].items() if k in ids}
                    for p in valid:
                        if p["sn"] not in st["packs"] and len(st["packs"])>=128:continue
                        values=st["packs"].setdefault(p["sn"],{})
                        for k,v in p.items():
                            if v is None:values.pop(k,None)
                            elif isinstance(v,(str,int,float,bool)) and (k in values or len(values)<256):values[k]=(v,now)
                self.received+=1
        except (ValueError,TypeError,KeyError,RecursionError,OverflowError):return
    def poll_targets(self):
        # Only configured, unambiguous Hyper routes with a serial number.
        # No HA/ZHA API, BLE, import data, virtual IP or online report required.
        return [d for d in self.devices if is_hyper(d) and d["sn"] and route(d) not in self.conflicts]
    def poll_snapshot(self):
        # Called under the bridge lock by status(); strictly read-only.
        enabled=True
        targets=self.poll_targets()
        if not enabled: state,message="off","Aus · passive MQTT-Reports"
        elif not report_broker_local(self.broker_host): state,message="blocked","Gesperrt · MQTT-Broker nicht eindeutig lokal"
        elif not self.connected or self.client is None: state,message="waiting","Warte auf MQTT-Verbindung"
        elif not targets: state,message="waiting","Keine eindeutig zugeordneten Hyper für getAll"
        elif self.poll_last_at is None: state,message="waiting","Warte auf erste getAll-Abfrage"
        elif self.poll_last_failed: state,message="error","Letzte getAll-Abfrage teilweise/komplett fehlgeschlagen"
        else: state,message="active","Ein · getAll alle 60 Sekunden"
        return dict(enabled=enabled,state=state,message=message,interval=REPORT_POLL_INTERVAL,
                    eligible=len(targets),accepted=self.poll_accepted,failed=self.poll_failed,
                    lastCycle=self.poll_last_at,lastAccepted=self.poll_last_accepted,lastFailed=self.poll_last_failed)
    def poll_reports(self):
        # Called by the existing one-second maintenance loop, never by HTTP
        # requests, status rendering, imports, report reception or reconnects.
        with self.lock:
            now=self.clock()
            if self.poll_last_mono is not None and now-self.poll_last_mono<REPORT_POLL_INTERVAL:return
            if (not self.connected or self.client is None
                    or not report_broker_local(self.broker_host)):return
            targets=self.poll_targets()
            if not targets:return
            # One attempt per target per cycle, including on publish failure.
            # Reserve the slot before attempting any publish; no retries on
            # reconnect, no retain, no power/control topic or arbitrary input.
            self.poll_last_mono=now
            self.poll_last_at=datetime.now(timezone.utc).isoformat()
            self.poll_last_accepted=0;self.poll_last_failed=0
            for d in targets:
                self.sequence+=1
                command={"properties":["getAll"],"messageId":self.sequence,
                         "deviceId":d["deviceId"],"timestamp":int(time.time())}
                topic="iot/%s/%s/properties/read"%(d["prodkey"],d["deviceId"])
                try:
                    result=self.client.publish(topic,json.dumps(command,allow_nan=False),qos=0,retain=False)
                    if result.rc!=0:raise OSError("MQTT read publish rejected")
                except Exception:
                    self.poll_failed+=1;self.poll_last_failed+=1
                else:
                    self.poll_accepted+=1;self.poll_last_accepted+=1
    def report(self,d):
        with self.lock:
            if d is None:raise RequestError(404,"Unbekannter Speicher")
            r=route(d);st=self.cache.get(r);now=self.clock();timeout=self.opts["report_timeout_seconds"]
            if r in self.conflicts:raise RequestError(409,"Konflikt der Geräteidentität")
            if not self.connected or not st or st["ts"] is None or now-st["ts"]>timeout:
                raise RequestError(503,"Kein aktueller MQTT-Report")
            props={k:v for k,(v,t) in st["props"].items() if 0<=now-t<=timeout}
            if not props:raise RequestError(503,"Keine aktuellen Eigenschaften")
            packs=[{k:v for k,(v,t) in p.items() if 0<=now-t<=timeout}
                for p in st["packs"].values() if "sn" in p and 0<=now-p["sn"][1]<=timeout]
            body={"sn":st["sn"] or d["sn"],"properties":props}
            if packs:body["packData"]=packs
            return body
    def arm(self,b):
        if b.get("exclusive") is not True:raise ValueError("Nur Zendure GRID darf regeln")
        persistent=b.get("persistent",False)
        if type(persistent) is not bool:raise ValueError("Ungültige dauerhafte Freigabe")
        ips=b.get("ips");names=b.get("names")
        if (not isinstance(ips,list) or not 0<len(ips)<=16 or not isinstance(names,list)
            or not names or len(names)>MAX_DEVICES or not all(isinstance(n,str) for n in names)):
            raise ValueError("Controller-IP und Speicher erforderlich")
        allowed={private_ip(ip) for ip in ips}
        with self.lock:
            if b.get("revision")!=self.revision():raise RequestError(409,"Geräteliste geändert; Freigabe erneut öffnen")
            if not self.connected or not self.client:raise RequestError(503,"MQTT nicht verbunden")
            for name in names:
                d=self.find(name)
                if not d:raise ValueError("Unbekannter Speicher")
                if self.report(d)["sn"]!=d["sn"]:raise ValueError("Seriennummer stimmt nicht überein")
            p={"revision":self.revision(),"names":sorted(set(names)),"ips":sorted(allowed),
                "brokerHost":self.broker_host,"brokerPort":self.broker_port} if persistent else None
            self.clear_runtime();self.policy=None
            write_json(self.path/"write_policy.json",p or {})
            self.policy=p;self.grants=set(names);self.allowed_ips=allowed

    def record_write_rejection(self,d,peer,status,reason,virtual=False):
        # Called under the bridge lock or by the HTTP preflight error path.
        # Constant-sized RAM: one latest entry and a count per fixed category.
        with self.lock:
            if reason not in WRITE_REJECTION_REASONS:reason="body"
            try:source=str(ipaddress.ip_address(peer))
            except (TypeError,ValueError):source=""
            name=d.get("name","") if isinstance(d,dict) else ""
            if not isinstance(name,str) or self.find(name) is None:name=""
            entry={"time":datetime.now(timezone.utc).isoformat(),"device":name,
                   "sourceIp":source,"virtual":bool(virtual),"httpStatus":status,
                   "code":reason,"message":WRITE_REJECTION_REASONS[reason]}
            self.rejected+=1
            self.last_rejected=entry
            self.rejection_reasons[reason]=self.rejection_reasons.get(reason,0)+1
    def write(self,d,body,peer,virtual=False):
        """Only explicit authorized HTTP POSTs may publish control commands."""
        with self.lock:
            self.check_grants()
            reason="device"
            try:
                reason="device"
                if d is not self.find(d["name"]) or not is_hyper(d):raise RequestError(403,"Gerät nicht für Hyper-Übersetzung unterstützt")
                reason="not_armed"
                if d["name"] not in self.grants:raise RequestError(403,"Schreibweg für diesen Speicher nicht freigegeben")
                reason="source_ip"
                if peer not in self.allowed_ips:raise RequestError(403,"Quell-IP nicht freigegeben")
                reason="virtual"
                if virtual:raise RequestError(403,"Virtueller Schreibweg nicht unterstützt")
                reason="mqtt"
                if not self.connected or not self.client:raise RequestError(503,"MQTT nicht verbunden")
                reason="report"
                try:report=self.report(d)
                except RequestError:
                    self.grants.discard(d["name"]);raise
                reason="body"
                if not isinstance(body,dict) or set(body)-{"id","sn","properties"}:
                    raise RequestError(400,"Nur zenSDK-Felder id, sn, properties erlaubt")
                reason="serial"
                if not report["sn"] or body.get("sn")!=report["sn"]:
                    raise RequestError(409,"Seriennummer fehlt oder stimmt nicht überein")
                reason="id"
                if "id" in body and (type(body["id"]) not in (int,str) or len(str(body["id"]))>128):
                    raise RequestError(400,"Ungültige Anfrage-ID")
                reason="translation"
                tail,command=hyper_command(body.get("properties"),d["deviceId"])
                self.sequence+=1
                command=dict(command,messageId=self.sequence,timestamp=int(time.time()),deviceId=d["deviceId"])
                topic="iot/%s/%s/%s"%(d["prodkey"],d["deviceId"],tail)
                reason="publish"
                # No scheduled commands, no retry and no synthetic status updates.
                # QoS 0 and retain=False: do not leave a persistent command on the broker.
                try:
                    result=self.client.publish(topic,json.dumps(command,allow_nan=False),qos=0,retain=False)
                    if result.rc!=0:raise OSError("MQTT publish rejected")
                except Exception:
                    self.disarm()
                    raise RequestError(502,"MQTT-Publish fehlgeschlagen; Freigabe zurückgenommen")
                self.sent+=1
                self.last[d["name"]]={"time":datetime.now(timezone.utc).isoformat(),"topic":tail,
                    "requested":copy.deepcopy(body["properties"]),"messageId":self.sequence,
                    "result":"MQTT-Client angenommen – Geräteausführung nicht bestätigt"}
                return {"success":True,"id":body.get("id"),"sn":report["sn"],"messageId":self.sequence,
                        "status":"mqtt_accepted","applied":None}
            except TranslationError as e:
                message=str(e)
                if message.startswith("Vollständiger Leistungsbefehl"):reason="complete_power"
                elif message.startswith("Widersprüchliche Richtung"):reason="direction"
                elif message.startswith("smartMode"):reason="smart_mode"
                else:reason="translation"
                self.record_write_rejection(d,peer,422,reason,virtual)
                raise RequestError(422,message) from e
            except RequestError as e:
                self.record_write_rejection(d,peer,e.status,reason,virtual)
                raise
    def save_config(self,devices,revision):
        clean=clean_devices(devices)
        with self.lock:
            if revision!=self.revision():raise RequestError(409,"Geräteliste geändert; bitte neu laden")
            self.disarm()
            write_json(self.path/"devices.json",clean)
            self.devices=clean;self.last.clear()
            for d in clean:
                st=self.cache.get(route(d))
                if (st and st["sn"] and st["sn"]!=d["sn"]) or any(k!=route(d) and v["sn"]==d["sn"] for k,v in self.cache.items()):
                    self.conflicts.add(route(d))

    def status(self):
        with self.lock:
            self.check_grants()
            devices=[]
            for d in self.devices:
                st=self.cache.get(route(d),{});ts=st.get("ts");rep={}
                try:rep=self.report(d);online=True;error=""
                except RequestError as e:online=False;error=str(e)
                p=rep.get("properties",{})
                pack_num=p.get("packNum")
                ages={k:round(self.clock()-st["props"][k][1],1) for k in ("acMode","outputHomePower","gridInputPower") if k in p}
                devices.append(dict(d,online=online,error=error,age=round(self.clock()-ts,1) if ts is not None else None,
                    soc=p.get("electricLevel"),packCount=len(rep.get("packData",[])),
                    packExpected=pack_num if type(pack_num) is int and 0<=pack_num<=128 else None,
                    observedSn=st.get("sn",""),writeSupported=True,armed=d["name"] in self.grants,
                    acMode=p.get("acMode"),outputHomePower=p.get("outputHomePower"),gridInputPower=p.get("gridInputPower"),
                    propertyAges=ages,last=self.last.get(d["name"])))
            discoveries=[]
            for k,st in self.cache.items():
                if (k in self.conflicts or st["ts"] is None or
                    self.clock()-st["ts"]>self.opts["report_timeout_seconds"] or
                    any(route(d)==k for d in self.devices)):continue
                discoveries.append(dict(prodkey=k[0],deviceId=k[1],sn=st["sn"],product="Hyper 2000"))
            discoveries.sort(key=lambda d:(d["prodkey"],d["deviceId"]))
            return {"version":VERSION,"host":self.host,"port":self.port,"mqttHost":self.broker_host,
                    "mqttPort":self.broker_port,"connected":self.connected,"message":self.message,
                    "devices":devices,"discovered":discoveries,"revision":self.revision(),
                    "allowedIps":sorted(self.allowed_ips or set(self.policy["ips"] if self.policy else [])),
                    "persistent":self.policy is not None,"persistentNames":self.policy["names"] if self.policy else [],
                    "reports":self.received,"published":self.sent,"rejected":self.rejected,"writeRejections":{
                        "last":dict(self.last_rejected) if self.last_rejected else None,
                        "reasons":[{"code":code,"message":WRITE_REJECTION_REASONS[code],"count":count}
                                   for code,count in sorted(self.rejection_reasons.items(),key=lambda x:(-x[1],x[0]))]},
                    "reportPoll":self.poll_snapshot()}

    def backup(self):
        with self.lock:
            return {"format":"zendure-grid-bridge-config","schema":1,"version":VERSION,"credentials":False,
                    "devices":copy.deepcopy(self.devices)}

    def restore(self,b):
        if not isinstance(b,dict) or b.get("format") not in ("zendure-grid-bridge-config","zendure-mqtt-bridge-config") or b.get("schema")!=1 or b.get("credentials") is not False:
            raise ValueError("Nur Gerätesicherungen ohne Zugangsdaten unterstützt")
        self.save_config(b.get("devices"),self.revision())

def mqtt_endpoint(host,port,tls):
    if host!="core-mosquitto" or tls:return host
    try:socket.getaddrinfo(host,port,socket.AF_INET,socket.SOCK_STREAM);return host
    except OSError:
        try:
            info=sup.supervisor("addons/core_mosquitto/info")
            ip=private_ip(info.get("ip_address",""))
            if info.get("state")=="started" and ipaddress.IPv4Address(ip) in ipaddress.ip_network("172.30.32.0/23"):return ip
        except (ValueError,TypeError,AttributeError):pass
        return host

def start_mqtt(b):
    import paho.mqtt.client as mqtt
    try:host,port,user,pw,tls,protocol=mqtt_settings()
    except (ValueError,OSError,TypeError,AttributeError) as exc:
        # Reason texts carry no credentials (status codes / validation only).
        b.message="MQTT-Dienst nicht verfügbar; neuer Versuch in 30 Sekunden"
        log(b.message+" – Grund: "+(str(exc) or type(exc).__name__));return
    b.set_broker(host,port)
    c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id="zendure-grid-"+uuid.uuid4().hex,
                  protocol=mqtt.MQTTv31 if protocol=="3.1" else mqtt.MQTTv311)
    c.username_pw_set(user,pw)
    if tls:c.tls_set()
    c.on_connect=b.on_connect;c.on_subscribe=b.on_subscribe;c.on_disconnect=b.on_disconnect;c.on_message=b.on_message
    c.reconnect_delay_set(min_delay=1,max_delay=60)
    b.client=c
    c.connect_async(mqtt_endpoint(host,port,tls),port,keepalive=30);c.loop_start()

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    @property
    def bridge(self):return self.server.bridge
    def setup(self):super().setup();self.connection.settimeout(8)
    def log_message(self,*_):pass
    def answer(self,status,data,ctype="application/json; charset=utf-8"):
        payload=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status);self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(len(payload)));self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff");self.end_headers();self.wfile.write(payload)
    def body(self,limit=32768):
        if self.headers.get("Transfer-Encoding") or self.headers.get_content_type()!="application/json":
            raise RequestError(400,"JSON mit Content-Length erforderlich")
        try:n=int(self.headers.get("Content-Length","0"))
        except ValueError:raise RequestError(400,"Ungültige Länge")
        if not 0<n<=limit:raise RequestError(413,"Ungültige Anfragegröße")
        self.raw=self.rfile.read(n)
        if len(self.raw)!=n:raise RequestError(400,"Unvollständige Anfrage")
        return decode(self.raw)
    def process(self,fn):
        try:return fn()
        except RequestError as e:return self.answer(e.status,{"error":str(e)})
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError) as e:return self.answer(400,{"error":str(e)})
        except (OSError,TimeoutError):return self.answer(503,{"error":"Anfrage konnte nicht verarbeitet werden"})
    def parts(self):return urlsplit(self.path).path.strip("/").split("/")

class Facade(Handler):
    def device(self,tail):
        p=self.parts()
        if not (len(p)==3 and p[1:]==["properties",tail]):raise RequestError(404,"Unbekannter Pfad")
        d=self.bridge.find(p[0])
        if not d:raise RequestError(404,"Unbekannter Speicher")
        return d
    def do_GET(self):
        def run():
            b=self.bridge
            with b.lock:
                if self.parts() in ([""],["list"]):
                    return self.answer(200,{"version":VERSION,"protocol":"zenSDK-style HTTP / MQTT","identityWrite":0,"controlProtocol":0,
                        "devices":[{"name":d["name"],"label":d["label"],"sn":d["sn"],"transport":"mqtt"} for d in b.devices]})
                return self.answer(200,b.report(self.device("report")))
        self.process(run)
    def do_POST(self):
        def run():
            b=self.bridge;d=None;peer=self.client_address[0]
            try:body=self.body()
            except RequestError as e:b.record_write_rejection(d,peer,e.status,"body");raise
            except (ValueError,TypeError,KeyError,OverflowError,RecursionError):b.record_write_rejection(d,peer,400,"body");raise
            except (OSError,TimeoutError):b.record_write_rejection(d,peer,503,"io");raise
            with b.lock:
                try:d=self.device("write")
                except RequestError as e:b.record_write_rejection(d,peer,e.status,"path");raise
                return self.answer(200,b.write(d,body,peer))
        self.process(run)

class UI(Handler):
    def auth(self):
        if self.client_address[0]!=INGRESS_IP:raise RequestError(403,"Nur Home Assistant Ingress")
    def do_GET(self):
        def run():
            self.auth();p=self.parts();b=self.bridge
            if p==[""]:return self.answer(200,Path(__file__).with_name("index.html").read_bytes(),"text/html; charset=utf-8")
            if p in (["api","status"],["api","diagnostic"]):return self.answer(200,b.status())
            if p==["api","backup"]:return self.answer(200,b.backup())
            if len(p)==3 and p[:2]==["api","report"]:
                with b.lock:
                    d=b.find(p[2])
                    if not d:raise RequestError(404,"Unbekannter Speicher")
                    return self.answer(200,b.report(d))
            raise RequestError(404,"Unbekannter Pfad")
        self.process(run)
    def do_POST(self):
        def run():
            self.auth()
            # Browser cross-site form submission cannot set this custom header or JSON.
            if self.headers.get("X-ZMB-UI")!="1" or self.headers.get("Sec-Fetch-Site")=="cross-site":
                raise RequestError(403,"Ungültige UI-Anfrage")
            b=self.bridge;p=self.parts();body=self.body(1024*1024)
            if not isinstance(body,dict):raise ValueError("Objekt erforderlich")
            if not b.admin_lock.acquire(False):
                raise RequestError(409,"Andere Admin-Anfrage läuft. Bitte erneut versuchen.")
            try:
                if p==["api","devices"]:b.save_config(body.get("devices"),body.get("revision"))
                elif p==["api","arm"]:b.arm(body)
                elif p==["api","disarm"]:b.disarm()
                elif p==["api","restore"]:
                    if body.get("confirm") is not True:raise ValueError("Wiederherstellung bestätigen")
                    b.restore(body.get("backup"))
                else:raise RequestError(404,"Unbekannter Pfad")
                return self.answer(200,{"success":True})
            finally:b.admin_lock.release()
        self.process(run)

class Server(ThreadingHTTPServer):
    daemon_threads=True;allow_reuse_address=True
    def __init__(self,address,handler,bridge):
        self.bridge=bridge;self.slots=threading.BoundedSemaphore(32);super().__init__(address,handler)
    def process_request(self,request,address):
        if not self.slots.acquire(False):self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()

def main():
    os.umask(0o077)
    data=Path("/data")
    b=Bridge(data,decode((data/"options.json").read_bytes()))
    b.resolve_host()
    servers=[];started=[];stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,lambda *_:stop.set())
    try:
        # Bind both before starting MQTT. Port conflicts fail without publishing.
        for port,handler in ((b.port,Facade),(INGRESS_PORT,UI)):
            servers.append(Server(("0.0.0.0",port),handler,b))
        for server in servers:
            threading.Thread(target=server.serve_forever,daemon=True).start();started.append(server)
        log("Zendure GRID MQTT Bridge "+VERSION+" – lokale Reports, keine eigene Regelung")
        next_mqtt=0
        while not stop.is_set():
            if b.client is None and time.monotonic()>=next_mqtt:
                start_mqtt(b);next_mqtt=time.monotonic()+30
            b.check_grants();b.poll_reports()
            if stop.wait(1):break
    finally:
        with b.lock:b.clear_runtime()
        if b.client:b.client.disconnect();b.client.loop_stop()
        for server in servers:
            if server in started:server.shutdown()
            server.server_close()

if __name__=="__main__":main()
