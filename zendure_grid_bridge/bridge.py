"""Standalone GRID bridge derived from 0.5.10; no Zendure-HA runtime."""
from __future__ import annotations
import copy
from collections import deque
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
from trace_monitor import Trace
from grid_access import Access

VERSION="0.7.2"
INGRESS_IP="172.30.32.2"
ID=re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
NAME=re.compile(r"[A-Za-z0-9_-]{1,48}\Z")
HYPER_KEYS={"gda3tb","b3dxda","ja72u0"}
REPORTS={"properties/report","properties/read/reply"}
REPLIES={"function/invoke/reply","properties/write/reply"}
OBSERVE_COMMANDS={"function/invoke","properties/write"}
ENERGY_TOPIC="properties/energy"  # Diagnostic only; never inserted into report cache.
ENERGY_SUBSCRIPTIONS=3
# GRID controller has a 4-second HTTP timeout. All phases share this budget.
WRITE_TIMEOUT=3.2
PUBACK_TIMEOUT=0.8
POWER_TOLERANCE=10
DIRECTION_MAX_SKEW=60
CONFIRMATION_VERSION=6
ACTIVE_CONFIRM_WINDOW=18
# 0.6.6 device ACKs arrived in 0.574–0.869 s. Wait for them before
# asking for a full report, without changing the 3.2 s HTTP budget.
ACTIVE_READ_GRACE=1.1
# Keep a short opportunity for ACK / immediate state after a new stop
# phase; do not hold GRID's sequential control loop for 3.2 s per Hyper.
STOP_REPLY_GRACE=1.1
# A positive device reply acknowledges the command, not physical standby.
# Give an identical explicit follow-up request a bounded idempotent answer.
STOP_ACK_WINDOW=10
_STOP_ACK_PENDING=object()
# The real Hyper reports autoModel/limits after ~9 s, later than GRID's 4 s HTTP limit.
# Park only validated zero targets, never autonomously continue a parked write.
STOP_MAX_AGE=30
STOP_JOB_TIMEOUT=120
REPORT_POLL_INTERVAL=60
# Additional READS only: full getAll on demand, in the maintenance loop.
# Rate limits include the regular and transaction-triggered read attempts.
REFRESH_MIN_ANY_READ=15
REFRESH_MIN_DEVICE=30
REFRESH_MIN_GLOBAL=5
REFRESH_ACTIVE_WINDOW=90
REFRESH_SETTLE=5
REFRESH_CONTROL_AGE=20
REFRESH_POWER_AGE=8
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
    "unsupported_grid_off_mode":"gridOffMode für Hyper 2000 nicht verifiziert; keine Weiterleitung",
    "publish":"MQTT-Publish fehlgeschlagen; Freigabe zurückgenommen",
    "busy":"Andere Schreibtransaktion für diesen Speicher aktiv",
    "confirmation":"Gerätebestätigung fehlt oder Zustand nicht bestätigt",
    "standby_pending":"Standby noch nicht bestätigt; bei nächstem 0-W-Befehl fortsetzen",
    "active_pending":"Leistungsbefehl noch nicht bestätigt; identischen Folgeauftrag prüfen",
    "standby_failed":"Standby fehlgeschlagen; realen Gerätezustand prüfen",
    "device_rejected":"Hyper hat den Befehl abgelehnt",
    "cancelled":"Schreibtransaktion durch Verbindungs- oder Freigabeänderung beendet",
    "path":"Unbekannter HTTP-Pfad oder Gerätezuordnung",
    "relay":"Virtueller Relay-Pfad ungültig oder Relay nicht authentifiziert",
    "io":"HTTP-Anfrage konnte nicht gelesen werden",
}
DEFAULT_OPTIONS={"bridge_host":"","bridge_port":8091,"report_timeout_seconds":120,"wan_control_enabled":False,"cloud_mqtt_test_enabled":False,"manager_control_enabled":False,"adaptive_refresh_enabled":True,"standby_ack_enabled":True}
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
    for k in ("wan_control_enabled","cloud_mqtt_test_enabled","manager_control_enabled","adaptive_refresh_enabled","standby_ack_enabled"):
        if type(o[k]) is not bool:raise ValueError("Ungültige Option "+k)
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
        self.changed=threading.Condition(self.lock)
        self.pending={};self.stop_jobs={};self.active_jobs={};self.control_rx={};self.stop_fast={};self.own_writes={};self.rx_seq=0;self.retire_client=False
        self.confirmed=0;self.confirmation_failed=0
        self.connected=False;self.client=None
        self.grants=set();self.allowed_ips=set()
        self.sequence=secrets.randbelow(1000000000);self.received=0;self.sent=0;self.rejected=0
        self.last={};self.message="Warte auf MQTT-Dienst"
        self.last_rejected=None;self.rejection_reasons={}
        self.poll_last_mono=None;self.poll_last_at=None
        self.poll_accepted=0;self.poll_failed=0;self.poll_last_accepted=0;self.poll_last_failed=0
        self.last_getall={};self.refresh_last={};self.refresh_last_global=None
        self.refresh_watch={};self.refresh_accepted=0;self.refresh_failed=0
        self.admin_lock=threading.Lock()
        self.access=Access(self)
        self.policy=None
        self.trace=Trace(self.clock,active=False)
        self.trace_command_topics=0
        self.trace_energy_topics=0
        # Policy is checked against the exact saved device configuration and broker.
        try:
            p=decode((self.path/"write_policy.json").read_bytes())
            if (isinstance(p,dict) and p.get("confirmationVersion")==CONFIRMATION_VERSION and p.get("revision")==self.revision() and
                isinstance(p.get("names"),list) and p["names"] and
                all(isinstance(n,str) and self.find(n) is not None for n in p["names"]) and
                isinstance(p.get("ips"),list) and 0<len(p["ips"])<=16 and
                report_broker_local(p.get("brokerHost")) and type(p.get("brokerPort")) is int and
                1<=p["brokerPort"]<=65535):
                self.policy=dict(p,ips=sorted({private_ip(x) for x in p["ips"]}))
        except (OSError,ValueError,TypeError,KeyError):pass

    def trace_call(self,method,*args,**kwargs):
        # The recorder must not influence the success or timing of a control
        # operation if it fails. No IO in MQTT callback paths.
        if not self.trace.active:return None
        try:return getattr(self.trace,method)(*args,**kwargs)
        except Exception:
            self.trace.errors+=1
            return None

    def trace_start(self,body):
        if body.get("confirm") is not True:raise RequestError(400,"Mitschnittstart bestätigen.")
        with self.lock:
            if self.trace.active:raise RequestError(409,"Mitschnitt läuft bereits.")
            if self.trace.started_utc is not None and body.get("replace") is not True:
                raise RequestError(409,"Vorherigen Mitschnitt zuerst speichern oder Ersetzen bestätigen.")
            # Keep request numbering unique across captures, so an already
            # running HTTP transaction cannot correlate with a later capture.
            old_requests=self.trace.requests
            self.trace=Trace(self.clock)
            self.trace.requests=old_requests
            self.trace.command_topics=self.trace_command_topics
            self.trace.energy_topics=self.trace_energy_topics
            self.trace_call("configure",[route(d) for d in self.devices])
            self.trace_call("connection",self.connected)
            return self.trace.summary()

    def trace_stop(self):
        with self.lock:
            self.trace.stop()
            return self.trace.summary()

    def trace_mode(self,r):
        st=self.cache.get(r,{})
        d=next((x for x in self.devices if route(x)==r),None)
        if not d or r in self.conflicts or not self.connected:return None
        p={k:v for k,(v,t) in st.get("props",{}).items() if k in ("gridInputPower","outputHomePower")
           and 0<=self.clock()-t<=self.opts["report_timeout_seconds"]}
        return self.effective_mode(d,p)[0]

    def trace_tick(self):
        with self.lock:
            warnings=self.trace_call("tick",self.cache,self.conflicts,self.connected,self.trace_mode) or []
        for alias,result,phase in warnings:
            log("Testmitschnitt %s: %s nach %s s (keine automatische Gegenmaßnahme)"%(alias,result,phase))

    def trace_export(self):
        with self.lock:
            # Fresh list of immutable event dictionaries; no identity map in export.
            return self.trace.export(VERSION)

    def revision(self):
        return hashlib.sha256(json.dumps(self.devices,sort_keys=True).encode()).hexdigest()

    def cancel_stop(self,r,reason):
        tx=self.stop_jobs.pop(r,None)
        if tx is not None:
            tx["cancelled"]=True
            self.trace_call("event","standby_cancelled",r,reason=reason,phase=tx.get("stopPhase"))
            self.changed.notify_all()

    def cancel_active(self,r,reason):
        tx=self.active_jobs.pop(r,None)
        if tx is not None:
            tx["cancelled"]=True
            self.trace_call("event","active_cancelled",r,reason=reason)
            self.changed.notify_all()

    def clear_runtime(self):
        self.stop_fast.clear();self.refresh_watch.clear()
        for r in list(self.active_jobs):self.cancel_active(r,"freigabe_oder_verbindung")
        for r in list(self.stop_jobs):self.cancel_stop(r,"freigabe_oder_verbindung")
        self.grants.clear();self.allowed_ips.clear()
        for tx in self.pending.values():tx["cancelled"]=True
        self.changed.notify_all()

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
            for d in self.devices:
                if d["name"] not in ready:
                    self.stop_fast.pop(route(d),None);self.refresh_watch.pop(route(d),None)
            for r,tx in list(self.stop_jobs.items()):
                if tx["stopName"] not in ready or tx["peer"] not in self.allowed_ips:
                    self.cancel_stop(r,"freigabe_verloren")
                elif (tx.get("stopAckReturned") and tx["stopPhase"]=="await_mode"
                      and r not in self.pending and self.clock()-tx["stopCreated"]>=STOP_JOB_TIMEOUT):
                    tx["stopPhase"]="failed";tx["stopFailureStatus"]=504
                    self.trace_call("event","standby_failed",r,reason="ack_readback_timeout")
                    log("Standby-Aus-Befehl quittiert, realer Stillstand nicht bestätigt: "+tx["stopName"])
            for r,tx in list(self.active_jobs.items()):
                if tx["name"] not in ready or tx["peer"] not in self.allowed_ips:
                    self.cancel_active(r,"freigabe_verloren")
                elif r not in self.pending and self.clock()-tx["activeCreated"]>=ACTIVE_CONFIRM_WINDOW:
                    self.cancel_active(r,"bestaetigungsfenster_abgelaufen")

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
            if client is not self.client or self.retire_client:return
            self.clear_runtime();self.cache.clear();self.control_rx.clear();self.own_writes.clear();self.conflicts.clear()
            self.connected=False;self.message="MQTT-Anmeldung fehlgeschlagen"
            self.trace_energy_topics=0
            if self.trace.active:self.trace.energy_topics=0
            if getattr(reason,"value",reason)==0:
                filters=[(prefix+"+/+/"+tail,int(tail in REPLIES)) for prefix in ("","/","iot/") for tail in sorted(REPORTS|REPLIES)]
                # Observing command topics is optional; denied observation
                # does not invalidate the original report/reply subscriptions.
                filters += [(prefix+"+/+/"+tail,0) for prefix in ("","/","iot/") for tail in sorted(OBSERVE_COMMANDS)]
                # Optional observation only; append so the command-topic proof
                # continues to count exactly its original six subscriptions.
                filters += [(prefix+"+/+/"+ENERGY_TOPIC,0) for prefix in ("","/","iot/")]
                rc,_=client.subscribe(filters)
                if rc==0:self.message="MQTT verbunden; warte auf Subscription-Bestätigung"
                else:self.retire_client=True
            else:self.retire_client=True
    def on_subscribe(self,client,userdata,mid,reasons,*args):
        with self.lock:
            if client is not self.client or self.retire_client:return
            required=3*len(REPORTS|REPLIES)
            command_end=required+3*len(OBSERVE_COMMANDS)
            self.connected=len(reasons)==command_end+ENERGY_SUBSCRIPTIONS and all(0<=getattr(r,"value",r)<128 for r in reasons[:required])
            self.trace_command_topics=sum(0<=getattr(r,"value",r)<128 for r in reasons[required:command_end]) if self.connected else 0
            self.trace_energy_topics=sum(0<=getattr(r,"value",r)<128 for r in reasons[command_end:]) if self.connected else 0
            if self.trace_command_topics!=3*len(OBSERVE_COMMANDS):self.stop_fast.clear()
            if self.trace.active:
                self.trace.command_topics=self.trace_command_topics
                self.trace.energy_topics=self.trace_energy_topics
            self.trace_call("connection",self.connected)
            self.message="MQTT verbunden" if self.connected else "MQTT-Abonnement abgelehnt"
            if not self.connected:self.clear_runtime();self.cache.clear();self.retire_client=True
    def on_disconnect(self,client,userdata,*args):
        with self.lock:
            if client is not self.client and client is not None:return
            self.retire_client=True
            self.connected=False;self.clear_runtime();self.cache.clear();self.control_rx.clear();self.own_writes.clear();self.conflicts.clear()
            self.message="MQTT getrennt – Schreibweiterleitung gesperrt"
            self.trace_command_topics=0;self.trace_energy_topics=0
            if self.trace.active:
                self.trace.command_topics=0;self.trace.energy_topics=0
            self.trace_call("connection",False)
    def on_connect_fail(self,client,userdata):
        self.on_disconnect(client,userdata)
    def find(self,name):
        return next((d for d in self.devices if d["name"]==name),None)
    def on_message(self,client,userdata,msg):
        if getattr(msg,"retain",False) or len(msg.payload)>MAX_MESSAGE:return
        normalized=msg.topic[4:] if msg.topic.startswith("iot/") else msg.topic.removeprefix("/")
        bits=normalized.split("/",2)
        if len(bits)!=3:return
        prod,dev,tail=bits
        if prod.lower() not in HYPER_KEYS or not ID.fullmatch(dev) or tail not in REPORTS|REPLIES|OBSERVE_COMMANDS|{ENERGY_TOPIC}:return
        if tail==ENERGY_TOPIC and not self.trace.active:return
        try:
            body=decode(msg.payload)
            if not isinstance(body,dict) or (body.get("isHA") is True and tail not in OBSERVE_COMMANDS):return
            if body.get("deviceId",dev)!=dev or body.get("deviceKey",dev)!=dev:return
            if tail==ENERGY_TOPIC:
                # Separate diagnostic path: no identity discovery, cache/age,
                # received/rx counters, device liveness, jobs or ACK effects.
                # In particular this is NOT proof of a physical power value.
                with self.lock:
                    if not self.trace.active or not self.trace_energy_topics or not self.connected or client is not self.client:return
                    r=(prod,dev)
                    d=next((x for x in self.devices if is_hyper(x) and route(x)==r),None)
                    if not d or r in self.conflicts or body.get("sn",d["sn"])!=d["sn"]:return
                    self.trace_call("energy",r,body,self.cache.get(r,{}))
                return
            if tail in REPLIES|OBSERVE_COMMANDS:
                with self.lock:
                    if not self.connected or client is not self.client:return
                    r=(prod,dev)
                    d=next((x for x in self.devices if route(x)==r),None)
                    if not d or r in self.conflicts or body.get("sn",d["sn"])!=d["sn"]:return
                    if tail in OBSERVE_COMMANDS:
                        self.trace_call("observed_command",r,tail,body)
                        observed_mid=body.get("messageId")
                        if type(observed_mid) not in (str,int) or (tail,str(observed_mid)) not in self.own_writes.get(r,()):
                            self.stop_fast.pop(r,None);self.refresh_watch.pop(r,None)
                        job=self.stop_jobs.get(r)
                        if job:
                            mid=body.get("messageId")
                            own=type(mid) in (str,int) and any(
                                str(mid)==str(step["messageId"]) and tail==step["topic"] for step in job["steps"])
                            if not own:
                                self.control_rx[r]=self.rx_seq
                                self.stop_fast.pop(r,None)
                                self.cancel_stop(r,"weiterer_mqtt_befehl")
                        active=self.active_jobs.get(r)
                        if not job and not active:
                            mid=body.get("messageId")
                            known=type(mid) in (str,int) and (tail,str(mid)) in self.own_writes.get(r,())
                            if not known:self.control_rx[r]=self.rx_seq
                        if active:
                            mid=body.get("messageId")
                            own=type(mid) in (str,int) and any(
                                str(mid)==str(step["messageId"]) and tail==step["topic"] for step in active["steps"])
                            if not own:
                                self.control_rx[r]=self.rx_seq
                                self.stop_fast.pop(r,None)
                                self.cancel_active(r,"weiterer_mqtt_befehl")
                        return
                    # Capture correlated AND late/unknown replies, even if
                    # their HTTP transaction has ended. Only the exact current
                    # phase of a parked standby job may receive a late reply.
                    self.trace_call("reply",r,tail,body)
                    proof=self.stop_fast.get(r)
                    if proof and tail=="function/invoke/reply" and type(body.get("messageId")) in (str,int) and str(body["messageId"])==str(proof.get("mid")) and type(body.get("success")) in (bool,int) and body["success"]==0:
                        self.stop_fast.pop(r,None);self.refresh_watch.pop(r,None)
                    tx=self.pending.get(r) or self.stop_jobs.get(r) or self.active_jobs.get(r)
                    if not tx or tx["cancelled"] or tx.get("replyTail")!=tail:return
                    mid=body.get("messageId")
                    if type(mid) not in (int,str) or str(mid)!=str(tx["messageId"]):return
                    if body.get("sn",tx["sn"])!=tx["sn"]:return
                    # Correlation alone is not proof of success. Unknown reply
                    # schemas must be verified via a post-command report.
                    success=body.get("success")
                    if type(success) in (bool,int) and success in (0,1):
                        if tx.get("reply") is not False:tx["reply"]=bool(success)
                    tx["replySeen"]=True
                    if tx.get("steps"):
                        tx["steps"][-1].update(replySeen=True,deviceReply=tx["reply"])
                    if tx.get("stopAckReturned") and tx.get("stopPhase")=="await_mode" and tx.get("reply") is False:
                        tx["stopPhase"]="failed";tx["stopFailureStatus"]=502
                        self.trace_call("event","standby_failed",r,reason="late_device_rejected")
                        log("Standby-Aus-Befehl nach Quittung abgelehnt: "+tx["stopName"])
                    self.changed.notify_all()
                return
            props=body.get("properties",{})
            if not isinstance(props,dict):return
            packs=body.get("packData",props.get("packData"))
            props={k:v for k,v in props.items() if k!="packData"}
            if not props and not isinstance(packs,list):return
            actual=body.get("sn","")
            if actual and (not isinstance(actual,str) or not ID.fullmatch(actual)):return
            r=(prod,dev)
            with self.lock:
                if not self.connected or client is not self.client:return
                assigned=next((d for d in self.devices if d["transport"]!="zensdk" and route(d)==r),None)
                if r not in self.cache and len(self.cache)>=MAX_DISCOVERED+MAX_DEVICES and assigned is None:return
                st=self.cache.setdefault(r,{"props":{},"prop_rx":{},"packs":{},"sn":"","product":"","ts":None})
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
                self.rx_seq+=1
                for k,v in props.items():
                    if v is None:
                        st["props"].pop(k,None);st["prop_rx"].pop(k,None)
                    elif (len(st["props"])<512 or k in st["props"]) and len(k)<=128 and len(json.dumps(v,ensure_ascii=False))<=16384:
                        st["props"][k]=(v,now);st["prop_rx"][k]=self.rx_seq
                if r in self.stop_fast:
                    expected={"autoModel":8,"inputLimit":0,"outputLimit":0}
                    if any(k in props and (type(props[k]) not in (int,float) or props[k]!=v)
                           for k,v in expected.items()):
                        self.stop_fast.pop(r,None)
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
                job=self.stop_jobs.get(r)
                if job and job.get("stopAckEligible"):
                    # Any contradictory/missing control value after publication
                    # revokes early ACK eligibility; keep strict readback/cleanup.
                    if any(k in props and (type(props[k]) not in (int,float) or
                           props[k] not in allowed) for k,allowed in
                           (("autoModel",(0,8)),("inputLimit",(0,)),("outputLimit",(0,)))):
                        job["stopAckEligible"]=False
                if assigned and job and r not in self.pending:
                    self.observe_acknowledged_stop(assigned,job)
                self.received+=1;self.changed.notify_all()
                if assigned and self.trace.active:
                    # Direction calculation can fail for invalid device data;
                    # keep raw events and never break report handling.
                    try:derived=self.trace_mode(r)
                    except (ValueError,TypeError,KeyError,OverflowError):derived=None
                    self.trace_call("report",r,st,props,derived,tail,body.get("messageId"))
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
                    lastCycle=self.poll_last_at,lastAccepted=self.poll_last_accepted,lastFailed=self.poll_last_failed,
                    adaptiveEnabled=self.opts["adaptive_refresh_enabled"],adaptiveAccepted=self.refresh_accepted,
                    adaptiveFailed=self.refresh_failed)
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
                self.last_getall[route(d)]=now
                try:
                    result=self.client.publish(topic,json.dumps(command,allow_nan=False),qos=0,retain=False)
                    if result.rc!=0:raise OSError("MQTT read publish rejected")
                except Exception:
                    self.poll_failed+=1;self.poll_last_failed+=1
                    self.trace_call("event","mqtt_read_request",route(d),messageId=str(self.sequence),reason="periodic",accepted=False)
                else:
                    self.poll_accepted+=1;self.poll_last_accepted+=1
                    self.trace_call("event","mqtt_read_request",route(d),messageId=str(self.sequence),reason="periodic",accepted=True)
    def refresh_reports(self):
        """Bounded, asynchronous getAll ONLY. No control, no wait in GET/POST.
        Prioritize a parked stop; never advance it or synthesize telemetry.
        For active control, fetch missing mode/limits early enough for the
        next explicit stop, or refresh an aging active-direction power value.
        """
        with self.lock:
            if (not self.opts["adaptive_refresh_enabled"] or not self.connected or self.client is None
                    or not report_broker_local(self.broker_host)):return
            now=self.clock()
            if self.refresh_last_global is not None and now-self.refresh_last_global<REFRESH_MIN_GLOBAL:return
            # Do not add a read just before the known periodic full poll.
            if self.poll_last_mono is not None and 0<=REPORT_POLL_INTERVAL-(now-self.poll_last_mono)<=REFRESH_MIN_GLOBAL:return
            candidates=[]
            for d in self.poll_targets():
                r=route(d)
                if d["name"] not in self.grants or r in self.pending:continue
                try:
                    if self.report(d)["sn"]!=d["sn"]:continue
                except RequestError:continue
                if now-self.last_getall.get(r,-math.inf)<REFRESH_MIN_ANY_READ:continue
                if now-self.refresh_last.get(r,-math.inf)<REFRESH_MIN_DEVICE:continue
                job=self.stop_jobs.get(r)
                if job and job["stopPhase"] not in ("complete","failed") and not job["cancelled"]:
                    if (job["client"] is not self.client or job["peer"] not in self.allowed_ips
                            or job.get("reply") is False or now-job["stopCreated"]>=STOP_JOB_TIMEOUT):continue
                    f=self.fresh(d,job["afterRx"],STOP_MAX_AGE)
                    phase=job["stopPhase"]
                    if phase=="prepare_limits":
                        if self.stop_preflight(d,job,f) is not None:continue
                    elif phase=="await_pre_zero":
                        if self.valid_stop_limits(f) and f["inputLimit"]==f["outputLimit"]==0:continue
                    elif phase in ("await_mode","await_zero"):
                        if self.standby_state(f) is True:continue
                        if phase=="await_mode" and self.valid_stop_limits(f) and f["autoModel"]==0 and (f["inputLimit"] or f["outputLimit"]):continue
                    else:continue
                    candidates.append((0,self.refresh_last.get(r,-math.inf),r,"standby_refresh"))
                    continue
                # A watch exists only for a successful, authorized active POST.
                w=self.refresh_watch.get(r)
                if not w or job or r in self.active_jobs:continue
                if (w["client"] is not self.client or w["peer"] not in self.allowed_ips
                        or now-w["at"]>REFRESH_ACTIVE_WINDOW or now-w["first"]<REFRESH_SETTLE):continue
                st=self.cache.get(r,{})
                def old(key,age):
                    pair=st.get("props",{}).get(key)
                    return (not pair or type(pair[0]) not in (int,float) or not math.isfinite(pair[0])
                            or pair[0]<0 or not 0<=now-pair[1]<age)
                control_keys=("autoModel","inputLimit","outputLimit")
                # New mode/limits evidence since the beginning of this active
                # chain is needed for the already-strict 0.6.12 fast preflight.
                controls_old=any(old(k,REFRESH_CONTROL_AGE) or st.get("prop_rx",{}).get(k,0)<=w["floor"] for k in control_keys)
                power_key="gridInputPower" if w["direction"]==1 else "outputHomePower"
                power_old=old(power_key,REFRESH_POWER_AGE)
                if controls_old or power_old:
                    candidates.append((1,self.refresh_last.get(r,-math.inf),r,"active_controls_refresh" if controls_old else "active_power_refresh"))
            if not candidates:return
            _,_,r,reason=min(candidates)
            # Reserve budget for failed attempts too. No retry loop, and
            # never run on receipt of a report or from an HTTP read.
            self.refresh_last_global=now;self.refresh_last[r]=now;self.last_getall[r]=now
            self.sequence+=1
            cmd={"properties":["getAll"],"messageId":self.sequence,"deviceId":r[1],"timestamp":int(time.time())}
            try:accepted=self.client.publish("iot/%s/%s/properties/read"%r,json.dumps(cmd),qos=0,retain=False).rc==0
            except Exception:accepted=False
            if accepted:self.refresh_accepted+=1
            else:self.refresh_failed+=1
            self.trace_call("adaptive_read",r,str(self.sequence),reason,accepted)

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
    def effective_mode(self,d,p):
        """Only for the HTTP compatibility facade, never alter raw MQTT."""
        st=self.cache.get(route(d),{});values=st.get("props",{})
        grid,out=p.get("gridInputPower"),p.get("outputHomePower")
        def valid(v):return type(v) in (int,float) and math.isfinite(v) and v>=0
        if not valid(grid) or not valid(out):return None,"Leistungswerte fehlen oder ungültig"
        if abs(values["gridInputPower"][1]-values["outputHomePower"][1])>DIRECTION_MAX_SKEW:
            return None,"Leistungswerte zeitlich nicht vergleichbar"
        if grid>POWER_TOLERANCE and out>POWER_TOLERANCE:return None,"Leistungsrichtung widersprüchlich"
        return (2,"Entladen") if out>POWER_TOLERANCE else (1,"Laden/Bereitschaft")
    def http_report(self,d):
        with self.lock:
            r=self.report(d)
            mode,reason=self.effective_mode(d,r["properties"])
            if mode is None:raise RequestError(503,"Keine eindeutige Betriebsrichtung: "+reason)
            r["properties"]["acMode"]=mode
            return r

    def tx_check(self,d,tx,check_reply=True):
        if (tx["cancelled"] or self.client is not tx["client"] or not self.connected
                or d["name"] not in self.grants or route(d) in self.conflicts
                or self.find(d["name"]) is not d):
            raise RequestError(503,"Schreibtransaktion abgebrochen")
        if tx.get("stopPhase") is not None:
            if self.stop_jobs.get(route(d)) is not tx or tx["peer"] not in self.allowed_ips:
                raise RequestError(503,"Standby-Auftrag nicht mehr freigegeben")
            if tx["stopPhase"]=="failed":
                raise RequestError(tx.get("stopFailureStatus",504),"Standby fehlgeschlagen; realen Gerätezustand prüfen")
            if tx["stopPhase"]!="complete" and self.clock()-tx["stopCreated"]>=STOP_JOB_TIMEOUT:
                # A timeout before any control publish is distinct from an
                # uncertain or rejected write. Only a new authorized 0-W POST
                # may replace such a read-only preflight (see write()).
                tx["stopPreflightExpired"]=(tx["stopPhase"]=="prepare_limits" and not tx["steps"])
                tx["stopPhase"]="failed";tx["stopFailureStatus"]=504
                self.trace_call("event","standby_failed",route(d),reason="job_timeout")
                raise RequestError(504,"Standby nicht innerhalb von 120 Sekunden bestätigt; realen Gerätezustand prüfen")
        if check_reply and tx.get("reply") is False:
            if tx.get("stopPhase") is not None:
                tx["stopPhase"]="failed";tx["stopFailureStatus"]=502
                self.trace_call("event","standby_failed",route(d),reason="device_rejected")
            raise RequestError(502,"Hyper meldet success=0")
        if time.monotonic()>=tx["deadline"]:
            raise RequestError(504,"Keine rechtzeitige Gerätebestätigung")
    def stop_observation_complete(self):
        return self.trace_command_topics==3*len(OBSERVE_COMMANDS)

    def update_stop_evidence(self,d,tx,tail):
        r=route(d)
        if tail!="function/invoke" or tx.get("stopPhase") is not None or not self.stop_observation_complete():
            self.stop_fast.pop(r,None)
            return
        direction=1 if tx["requested"]["inputLimit"]>0 else 2
        old=self.stop_fast.get(r)
        # Repeated deviceAutomation model-8 updates in the same direction only
        # modify the automation setpoint, not explicit stored limit properties.
        # Evidence must originate after the first command in this confirmed
        # uninterrupted chain; unknown writes/mode/limit changes invalidate it.
        carry=bool(old and old["confirmed"] and old["direction"]==direction and
                   old["peer"]==tx["peer"] and old["client"] is tx["client"] and
                   old["lastRx"]==self.control_rx.get(r,0))
        proof=dict(floor=old["floor"] if carry else self.rx_seq,
                   lastRx=self.rx_seq,direction=direction,peer=tx["peer"],
                   client=tx["client"],confirmed=False)
        self.stop_fast[r]=proof
        tx["stopEvidence"]=proof

    def stop_preflight(self,d,tx,f):
        if self.valid_stop_limits(f):return f
        # Only the initial preflight can use a separate evidence epoch.
        # All pre-zero write readback and final OFF/0 W checks stay strict.
        if tx.get("stopPhase")!="prepare_limits" or tx["steps"]:return None
        r=route(d);p=self.stop_fast.get(r)
        if (not self.stop_observation_complete() or not p or not p["confirmed"] or
                p["client"] is not self.client or p["peer"]!=tx["peer"] or
                p["lastRx"]!=self.control_rx.get(r,0)):
            return None
        observed=self.fresh(d,p["floor"],STOP_MAX_AGE)
        if (self.valid_stop_limits(observed) and observed["autoModel"]==8 and
                observed["inputLimit"]==observed["outputLimit"]==0):
            return observed
        return None

    def tx_publish(self,d,tx,tail,command,stop_cleanup=False,stop_prepare=False):
        with self.lock:
            self.tx_check(d,tx)
            if stop_cleanup or stop_prepare:
                f=self.fresh(d,tx["afterRx"],STOP_MAX_AGE)
                allowed=(0,8) if stop_prepare else (0,)
                if not self.valid_stop_limits(f) or f["autoModel"] not in allowed:
                    raise RequestError(504,"Modell oder Leistungsgrenzen nicht mehr bestätigt")
                command={"properties":{k:0 for k in ("inputLimit","outputLimit") if f[k]!=0}}
                if not command["properties"]:return False
            elif tx.get("stopPhase") is not None:
                # The actual automation-off publish is permitted only with
                # current zero limits, including readback after any prewrite.
                after=tx["afterRx"]
                f=self.fresh(d,after,STOP_MAX_AGE)
                strict=self.valid_stop_limits(f)
                checked=self.stop_preflight(d,tx,f) if tx["stopPhase"]=="prepare_limits" else f
                if checked is None or not self.valid_stop_limits(checked) or checked["inputLimit"]!=0 or checked["outputLimit"]!=0:
                    raise RequestError(504,"Vor Abschalten müssen beide Limits als 0 bestätigt sein")
                if not strict:
                    self.trace_call("standby_fast_preflight",route(d),tx.get("traceId"))
                # Only a one-step automation-off after positively proven zero
                # stored limits may use device-ACK acceptance. Prewrites,
                # cleanup, uncertain limits and non-automatic states stay strict.
                tx["stopAckEligible"]=bool(self.opts["standby_ack_enabled"] and
                    self.stop_observation_complete() and tx["stopPhase"]=="prepare_limits"
                    and not tx["steps"] and checked["autoModel"]==8)
                tx["stopAckAt"]=self.clock()
            if stop_cleanup or stop_prepare:
                tx["stopAckEligible"]=False
            self.update_stop_evidence(d,tx,tail)
            self.sequence+=1
            tx.update(puback=False,messageId=self.sequence,replyTail=tail+"/reply",reply=None,replySeen=False,
                      afterRx=self.rx_seq,readSent=False)
            if tx.get("stopEvidence") is self.stop_fast.get(route(d)) and tx.get("stopEvidence") is not None:
                tx["stopEvidence"]["mid"]=self.sequence
            self.control_rx[route(d)]=self.rx_seq
            self.own_writes.setdefault(route(d),deque(maxlen=32)).append((tail,str(self.sequence)))
            if tail=="function/invoke" and tx.get("stopPhase") is None:
                tx["readNotBefore"]=time.monotonic()+ACTIVE_READ_GRACE
            tx["steps"].append({"topic":tail,"messageId":self.sequence,"puback":False,
                                "replySeen":False,"deviceReply":None})
            if tx.get("stopPhase") is not None:
                tx["stopWaitUntil"]=min(tx["deadline"],time.monotonic()+STOP_REPLY_GRACE)
                tx["stopPhase"]="await_pre_zero" if stop_prepare else "await_zero" if stop_cleanup else "await_mode"
                if "firstMessageId" not in tx:tx["firstMessageId"]=self.sequence
                self.trace_call("event","standby_phase",route(d),phase=tx["stopPhase"],messageId=str(self.sequence))
            cmd=dict(command,messageId=self.sequence,timestamp=int(time.time()),deviceId=d["deviceId"])
            topic="iot/%s/%s/%s"%(d["prodkey"],d["deviceId"],tail)
            self.trace_call("sent",route(d),tx.get("traceId"),self.sequence,tail,cmd,tx["requested"],self.rx_seq)
            try:
                info=tx["client"].publish(topic,json.dumps(cmd,allow_nan=False),qos=1,retain=False)
                if info.rc!=0:raise OSError("Publish abgelehnt")
                self.sent+=1
            except Exception:
                self.trace_call("broker_ack",route(d),tx["messageId"],tail,False)
                self.disarm();self.retire_client=True;self.connected=False
                raise RequestError(502,"MQTT-Publish fehlgeschlagen")
        # No bridge-wide lock while waiting: MQTT callbacks must run.
        try:
            info.wait_for_publish(timeout=max(0,min(PUBACK_TIMEOUT,tx["deadline"]-time.monotonic())))
            if not info.is_published():raise TimeoutError("PUBACK fehlt")
        except Exception:
            with self.lock:
                # A new client prevents queued QoS1 writes from being replayed
                # by automatic reconnection after an uncertain publish.
                self.trace_call("broker_ack",route(d),tx["messageId"],tail,False)
                if self.client is tx["client"]:
                    self.disarm();self.retire_client=True;self.connected=False
            raise RequestError(503,"MQTT-PUBACK fehlt; Schreibfreigabe zurückgenommen")
        with self.lock:
            tx["puback"]=True;tx["steps"][-1]["puback"]=True
            self.trace_call("broker_ack",route(d),tx["messageId"],tail,True)
            self.tx_check(d,tx)
            return True
    def fresh(self,d,after,max_age=None):
        st=self.cache.get(route(d),{})
        limit=self.opts["report_timeout_seconds"] if max_age is None else min(max_age,self.opts["report_timeout_seconds"])
        return {k:v for k,(v,t) in st.get("props",{}).items()
                if st.get("prop_rx",{}).get(k,0)>after and 0<=self.clock()-t<=limit}
    def tx_read(self,d,tx):
        # One explicit read per command phase, never a power retry.
        self.tx_check(d,tx)
        if tx["readSent"]:return
        tx["readSent"]=True;self.sequence+=1
        self.last_getall[route(d)]=self.clock()
        cmd={"properties":["getAll"],"messageId":self.sequence,"deviceId":d["deviceId"],"timestamp":int(time.time())}
        try:accepted=tx["client"].publish("iot/%s/%s/properties/read"%route(d),json.dumps(cmd),qos=0,retain=False).rc==0
        except Exception:accepted=False  # passive live reports may still confirm
        self.trace_call("event","mqtt_read_request",route(d),messageId=str(self.sequence),reason="confirmation",accepted=accepted)
        if "activeCreated" in tx:
            self.trace_call("active_read_fallback",route(d),accepted)
    def stop_ack_allowed(self,d,tx):
        # Caller holds the lock and has checked tx_check. Never equate
        # broker PUBACK, a preparation/cleanup ACK, or old power with OFF.
        return (self.opts["standby_ack_enabled"] and tx.get("stopAckEligible") is True
                and self.stop_observation_complete() and tx.get("stopPhase")=="await_mode"
                and tx.get("replyTail")=="function/invoke/reply" and len(tx["steps"])==1
                and tx.get("puback") is True and tx.get("reply") is True
                and 0<=self.clock()-tx.get("stopAckAt",-math.inf)<=STOP_ACK_WINDOW
                and self.stop_jobs.get(route(d)) is tx)

    def tx_wait(self,d,tx,predicate,fast=False,defer_read=False,stop_quick=False,accept_stop_ack=False):
        max_age=STOP_MAX_AGE if tx.get("stopPhase") is not None else None
        with self.changed:
            while True:
                self.tx_check(d,tx)
                result=predicate(self.fresh(d,tx["afterRx"],max_age))
                if result is not None:return result
                # Active nonzero commands normally receive an ACK in <1 s.
                # Wait for the reply or fresh state instead of asking getAll
                # immediately. Standby and settings keep immediate readback.
                now=time.monotonic()
                read_at=tx.get("readNotBefore",0) if defer_read else 0
                if not tx["readSent"] and now<read_at:
                    if fast:raise RequestError(504,"Warte auf frischen Gerätereport oder Gerätebestätigung")
                    self.changed.wait(max(0,min(tx["deadline"],read_at)-now))
                    continue
                if (self.opts["adaptive_refresh_enabled"] and stop_quick and not fast and not tx["readSent"]
                        and tx.get("puback") and tx.get("reply") is not True
                        and now<tx.get("stopWaitUntil",now)):
                    self.changed.wait(max(0,min(tx["deadline"],tx["stopWaitUntil"])-now))
                    continue
                self.tx_read(d,tx)
                # Re-check after a read (also works with synchronous fake brokers).
                self.tx_check(d,tx)
                result=predicate(self.fresh(d,tx["afterRx"],max_age))
                if result is not None:return result
                # A stop is not complete just because the device ACK arrived.
                # If telemetry is missing, release the serial HTTP controller
                # early; keep the same authorized job for its next 0-W POST.
                if stop_quick:
                    if accept_stop_ack and self.stop_ack_allowed(d,tx):
                        return _STOP_ACK_PENDING
                    now=time.monotonic()
                    cutoff=tx.get("stopWaitUntil",now)
                    if fast or tx.get("reply") is True or now>=cutoff:
                        reason=("report_pending" if fast else "device_ack_report_pending" if tx.get("reply") is True else "short_wait_elapsed")
                        self.trace_call("standby_quick_pending",route(d),tx.get("traceId"),tx["stopPhase"],reason)
                        raise RequestError(504,"Standby noch nicht bestätigt; bei nächstem 0-W-Befehl fortsetzen")
                    self.changed.wait(max(0,min(tx["deadline"],cutoff)-now))
                    continue
                if fast:raise RequestError(504,"Warte auf frischen Gerätereport oder Gerätebestätigung")
                self.changed.wait(max(0,tx["deadline"]-time.monotonic()))
    @staticmethod
    def standby_state(f):
        """Strict observed state; missing fields are never assumed zero."""
        keys=("autoModel","inputLimit","outputLimit","gridInputPower","outputHomePower")
        if not all(type(f.get(k)) in (int,float) and 0<=f[k]<=1e9 for k in keys):return None
        return (f["autoModel"]==f["inputLimit"]==f["outputLimit"]==0 and
                f["gridInputPower"]<=POWER_TOLERANCE and f["outputHomePower"]<=POWER_TOLERANCE)

    @staticmethod
    def valid_stop_limits(f):
        return (type(f.get("autoModel")) in (int,float) and f["autoModel"] in (0,8)
                and all(type(f.get(k)) in (int,float) and 0<=f[k]<=1200 and int(f[k])==f[k]
                        for k in ("inputLimit","outputLimit")))

    def execute_stop(self,d,tx,command):
        # The very same transaction object survives HTTP 504, but is NEVER
        # executed from a timer, report callback or background task. Every
        # continuation requires a new fully validated explicit 0-W request.
        with self.lock:
            self.tx_check(d,tx)
            if tx["stopPhase"]=="complete":
                f=self.fresh(d,tx["afterRx"],STOP_MAX_AGE)
                state=self.standby_state(f)
                if state is True:return "state_confirmed",True,tx["firstMessageId"]
                if state is None:raise RequestError(504,"Bestätigter Standby benötigt aktuelle Werte")
                # A new explicit stop after a known state change can start
                # a new job. Do not indefinitely report an old success.
                tx.update(stopPhase="start",stopCreated=self.clock(),steps=[],reply=None,
                          puback=False,replySeen=False,afterRx=0,readSent=False)
                for key in ("firstMessageId","stopAckEligible","stopAckAt","stopAckReturned"):
                    tx.pop(key,None)
            fresh_send=False
            if tx["stopPhase"]=="start":
                tx["stopPhase"]="prepare_limits"
                tx.update(afterRx=self.control_rx.get(route(d),0),readSent=False)
                self.trace_call("event","standby_phase",route(d),phase="prepare_limits")
        if tx["stopPhase"]=="prepare_limits":
            # A full read takes several seconds on real Hyper firmware.
            # Request it once; no write until the required fresh limits exist.
            f=self.tx_wait(d,tx,lambda f: self.stop_preflight(d,tx,f),fast=True,stop_quick=True)
            if f["inputLimit"] or f["outputLimit"]:
                fresh_send=self.tx_publish(d,tx,"properties/write",{"properties":{}},stop_prepare=True)
                if not fresh_send:
                    fresh_send=self.tx_publish(d,tx,"function/invoke",command)
            else:
                fresh_send=self.tx_publish(d,tx,"function/invoke",command)
        if tx["stopPhase"]=="await_pre_zero":
            # Never assume a positive ACK means the stored limits changed.
            self.tx_wait(d,tx,lambda f: True if self.valid_stop_limits(f) and
                         f["inputLimit"]==f["outputLimit"]==0 else None,fast=not fresh_send,stop_quick=True)
            fresh_send=self.tx_publish(d,tx,"function/invoke",command)
        def stopped_model(f):
            if not self.valid_stop_limits(f) or f["autoModel"]!=0:return None
            changed={k:0 for k in ("inputLimit","outputLimit") if f[k]!=0}
            if changed:return changed
            return {} if self.standby_state(f) is True else None
        if tx["stopPhase"]=="await_mode":
            changed=self.tx_wait(d,tx,stopped_model,fast=not fresh_send,stop_quick=True,accept_stop_ack=True)
            if changed is _STOP_ACK_PENDING:
                # The HTTP caller may continue, but the job stays parked.
                # Only real post-command telemetry can complete standby.
                return "device_confirmed",None,tx["firstMessageId"]
            if changed:
                # The send path rechecks both limits and current autoModel
                # atomically with publication. Existing nonzero fields only.
                fresh_send=self.tx_publish(d,tx,"properties/write",{"properties":changed},stop_cleanup=True)
        self.tx_wait(d,tx,lambda f: True if self.standby_state(f) is True else None,fast=not fresh_send,stop_quick=True)
        with self.lock:
            self.tx_check(d,tx)
            # Guard against new/invalid telemetry between wait and completion.
            if self.standby_state(self.fresh(d,tx["afterRx"],STOP_MAX_AGE)) is not True:
                raise RequestError(504,"Standby noch nicht durch aktuelle Werte bestätigt")
            tx["stopPhase"]="complete"
            self.trace_call("event","standby_complete",route(d),messageId=str(tx["firstMessageId"]),steps=len(tx["steps"]))
        return "state_confirmed",True,tx["firstMessageId"]

    def execute(self,d,tx,tail,command,props):
        power=tail=="function/invoke"
        if power and props["inputLimit"]==props["outputLimit"]==0:
            return self.execute_stop(d,tx,command)
        resumed=tx.get("activeResumed",False)
        if not resumed:self.tx_publish(d,tx,tail,command)
        first_id=tx["messageId"]
        def num(v):return type(v) in (int,float) and math.isfinite(v) and v>=0
        def matches(f,k,v):return k in f and num(f[k]) and f[k]==v
        if not power:
            def settings(f):
                if all(matches(f,k,v) for k,v in props.items()):return ("state_confirmed",True)
                if tx["reply"] is True:return ("device_confirmed",None)
                return None
            status,applied=self.tx_wait(d,tx,settings)
        else:
            def active(f):
                # If no explicit success reply, require fresh mode + measured
                # matching direction and power (not requested/cached setpoints).
                inp,out=props["inputLimit"],props["outputLimit"]
                if matches(f,"autoModel",8) and all(num(f.get(k)) for k in ("gridInputPower","outputHomePower")):
                    if abs(f["gridInputPower"]-inp)<=POWER_TOLERANCE and abs(f["outputHomePower"]-out)<=POWER_TOLERANCE:
                        return ("state_confirmed",True)
                if tx["reply"] is True:return ("device_confirmed",None)
                return None
            status,applied=self.tx_wait(d,tx,active,fast=resumed,defer_read=True)
            if resumed:self.trace_call("event","active_confirmed_later",route(d),messageId=str(first_id),result=status)
        return status,applied,first_id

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
            p={"confirmationVersion":CONFIRMATION_VERSION,"revision":self.revision(),"names":sorted(set(names)),"ips":sorted(allowed),
                "brokerHost":self.broker_host,"brokerPort":self.broker_port} if persistent else None
            self.clear_runtime();self.policy=None
            write_json(self.path/"write_policy.json",p or {})
            self.policy=p;self.grants=set(names);self.allowed_ips=allowed

    def record_write_rejection(self,d,peer,status,reason,virtual=False,shape=None):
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
            if shape is not None:entry["shape"]=shape
            self.trace_call("event","http_rejection",route(d) if name else None,httpStatus=status,reason=reason,**({"shape":shape} if shape is not None else {}))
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
                reason="busy"
                r=route(d)
                if r in self.pending:raise RequestError(409,"Andere Schreibtransaktion läuft")
                is_stop=tail=="function/invoke" and body["properties"]["inputLimit"]==body["properties"]["outputLimit"]==0
                job=self.stop_jobs.get(r)
                resumed=False
                if not (tail=="function/invoke" and not is_stop):
                    self.refresh_watch.pop(r,None)
                if job and not is_stop:
                    self.cancel_stop(r,"neuer_sollwert_oder_einstellung")
                    job=None
                active=self.active_jobs.get(r)
                is_active=tail=="function/invoke" and not is_stop
                if active and (not is_active or active["requested"]!=body["properties"] or active["peer"]!=peer):
                    self.cancel_active(r,"neuer_sollwert_oder_einstellung")
                    active=None
                if job and is_stop:
                    if job["peer"]!=peer:
                        raise RequestError(409,"Standby-Auftrag gehört zu anderer autorisierter Quell-IP")
                    # Steps are registered before any control publish attempt.
                    # Never replace a job after one, even if its ACK was lost.
                    # No timer, read or MQTT callback can trigger this path.
                    expired_preflight=(not job["steps"] and job.get("reply") is not False and
                        ((job["stopPhase"]=="prepare_limits" and self.clock()-job["stopCreated"]>=STOP_JOB_TIMEOUT)
                         or (job["stopPhase"]=="failed" and job.get("stopPreflightExpired") is True
                             and job.get("stopFailureStatus")==504)))
                    if expired_preflight:
                        self.trace_call("event","standby_preflight_restart",r,ageSeconds=self.clock()-job["stopCreated"])
                        self.cancel_stop(r,"vorpruefung_abgelaufen_neuer_nullauftrag")
                        job=None
                if job and is_stop:
                    tx=job;resumed=True
                    tx["deadline"]=time.monotonic()+WRITE_TIMEOUT
                elif active and is_active:
                    tx=active;tx["activeResumed"]=True
                    tx["deadline"]=time.monotonic()+WRITE_TIMEOUT
                else:
                    tx={"client":self.client,"deadline":time.monotonic()+WRITE_TIMEOUT,
                        "cancelled":False,"sn":report["sn"],"reply":None,"puback":False,"steps":[]}
                    if is_stop:
                        tx.update(stopPhase="start",stopCreated=self.clock(),stopName=d["name"],peer=peer)
                        self.stop_jobs[r]=tx
                    elif is_active:
                        tx.update(activeCreated=self.clock(),peer=peer,name=d["name"],activeResumed=False)
                        self.active_jobs[r]=tx
                tx["resumed"]=resumed
                self.pending[r]=tx
                tx["requested"]=copy.deepcopy(body["properties"])
                try:mode=self.trace_mode(r) if self.trace.active else None
                except (ValueError,TypeError,KeyError,OverflowError):mode=None
                tx["traceId"]=self.trace_call("request",r,tx["requested"],self.cache.get(r,{}),mode,peer)
                if resumed:
                    self.trace_call("resume_stop",r,tx.get("traceId"),tx["stopPhase"])
                elif tx.get("activeResumed"):
                    self.trace_call("resume_active",r,tx.get("traceId"),tx.get("messageId"))
            except TranslationError as e:
                message=str(e)
                if message.startswith("Vollständiger Leistungsbefehl"):reason="complete_power"
                elif message.startswith("Widersprüchliche Richtung"):reason="direction"
                elif message.startswith("smartMode"):reason="smart_mode"
                else:reason="translation"
                raw=body.get("properties") if isinstance(body,dict) else None
                if isinstance(raw,dict) and set(raw)=={"gridOffMode"}:reason="unsupported_grid_off_mode"
                allowed={"acMode","inputLimit","outputLimit","smartMode","minSoc","socSet","gridReverse"}
                shape={"isObject":isinstance(raw,dict)}
                if isinstance(raw,dict):
                    shape.update(knownKeys=sorted(allowed.intersection(raw)),unknownKeyCount=len(set(raw)-allowed),
                                 invalidTypes=sorted(k for k in allowed.intersection(raw) if type(raw[k]) not in (int,float)))
                self.record_write_rejection(d,peer,422,reason,virtual,shape=shape)
                raise RequestError(422,message) from e
            except RequestError as e:
                self.record_write_rejection(d,peer,e.status,reason,virtual)
                raise
        # Validation and registration are atomic; wait outside the global lock.
        error=None;status="Interner Transaktionsfehler"
        try:
            status,applied,mid=self.execute(d,tx,tail,command,body["properties"])
            with self.lock:
                self.tx_check(d,tx)
                ack_pending=bool(is_stop and status=="device_confirmed" and applied is None)
                if ack_pending:
                    if not self.stop_ack_allowed(d,tx):
                        raise RequestError(504,"Standby-Quittung nicht mehr als gültig nachweisbar")
                    # Re-evaluate real state in case the report arrived between
                    # the wait and final HTTP response. Do not lose evidence.
                    if self.standby_state(self.fresh(d,tx["afterRx"],STOP_MAX_AGE)) is True:
                        tx["stopPhase"]="complete";status="state_confirmed";applied=True
                        ack_pending=False
                        self.trace_call("event","standby_complete",r,messageId=str(mid),steps=len(tx["steps"]))
                    else:
                        tx["stopAckReturned"]=True
                        self.trace_call("standby_ack_pending",r,tx.get("traceId"),mid)
                self.confirmed+=1
                p=tx.get("stopEvidence")
                if p is not None and self.stop_fast.get(r) is p:
                    if tx.get("reply") is True and tx.get("puback") and self.stop_observation_complete():
                        p["confirmed"]=True
                    else:self.stop_fast.pop(r,None)
                if "activeCreated" in tx and not tx["readSent"]:self.trace_call("active_read_skipped",r)
                if "activeCreated" in tx:
                    direction=1 if tx["requested"]["inputLimit"] else 2
                    now=self.clock();old=self.refresh_watch.get(r)
                    same=bool(old and old["direction"]==direction and old["peer"]==peer
                              and old["client"] is self.client and now-old["at"]<=REFRESH_ACTIVE_WINDOW)
                    self.refresh_watch[r]={"first":old["first"] if same else now,"at":now,
                                           "floor":old["floor"] if same else tx["afterRx"],
                                           "direction":direction,"peer":peer,"client":self.client}
                if self.active_jobs.get(r) is tx:self.active_jobs.pop(r,None)
                response={"success":True,"id":body.get("id"),"sn":report["sn"],"messageId":mid,
                          "status":status,"applied":applied}
                if ack_pending:response["standbyPending"]=True
                return response
        except RequestError as e:
            error=e
            with self.lock:
                self.confirmation_failed+=1
                if "activeCreated" in tx:self.stop_fast.pop(r,None);self.refresh_watch.pop(r,None)
                reason=("standby_failed" if tx.get("stopPhase")=="failed" else
                        "standby_pending" if e.status==504 and tx.get("stopPhase") in ("prepare_limits","await_pre_zero","await_mode","await_zero","complete") else
                        "active_pending" if e.status==504 and self.active_jobs.get(r) is tx and tx.get("puback") and tx.get("activeResumed") else
                        "device_rejected" if tx.get("reply") is False else
                        "cancelled" if tx["cancelled"] and tx.get("messageId") is None else
                        "publish" if "Publish" in str(e) or "PUBACK" in str(e) else
                        "cancelled" if e.status==503 else "confirmation")
                self.record_write_rejection(d,peer,e.status,reason,virtual)
                if self.active_jobs.get(r) is tx and (e.status!=504 or not tx.get("puback")):
                    self.active_jobs.pop(r,None)
            raise
        finally:
            with self.lock:
                self.trace_call("http_result",r,tx.get("traceId"),error.status if error else (200 if status!="Interner Transaktionsfehler" else 500),
                                "error" if error else status)
                self.last[d["name"]]={"time":datetime.now(timezone.utc).isoformat(),"topic":tail,
                    "requested":copy.deepcopy(body["properties"]),"messageId":tx.get("messageId"),
                    "puback":tx["puback"],"replySeen":tx.get("replySeen",False),"deviceReply":tx.get("reply"),
                    "steps":copy.deepcopy(tx["steps"]),"result":str(error) if error else status,
                    "standbyPhase":tx.get("stopPhase")}
                if error is None and status=="Interner Transaktionsfehler" and self.active_jobs.get(r) is tx:
                    self.active_jobs.pop(r,None);self.stop_fast.pop(r,None)
                if self.pending.get(r) is tx:self.pending.pop(r,None)
                if error is None and is_stop:self.observe_acknowledged_stop(d,tx)
    def save_config(self,devices,revision):
        clean=clean_devices(devices)
        with self.lock:
            if revision!=self.revision():raise RequestError(409,"Geräteliste geändert; bitte neu laden")
            self.disarm()
            write_json(self.path/"devices.json",clean)
            self.devices=clean;self.last.clear()
            self.control_rx={r:x for r,x in self.control_rx.items() if any(route(d)==r for d in clean)}
            self.own_writes={r:x for r,x in self.own_writes.items() if any(route(d)==r for d in clean)}
            self.last_getall={r:x for r,x in self.last_getall.items() if any(route(d)==r for d in clean)}
            self.refresh_last={r:x for r,x in self.refresh_last.items() if any(route(d)==r for d in clean)}
            if self.trace.active:
                for rr in list(self.trace.watches):self.trace_call("finish_watch",rr,"configuration_changed")
                self.trace.correlation.clear()
                self.trace_call("configure",[route(d) for d in clean])
            for d in clean:
                st=self.cache.get(route(d))
                if (st and st["sn"] and st["sn"]!=d["sn"]) or any(k!=route(d) and v["sn"]==d["sn"] for k,v in self.cache.items()):
                    self.conflicts.add(route(d))

    def observe_acknowledged_stop(self,d,tx):
        # Passive readback, not a continuation of the write transaction.
        # May also be called after a report arrived during the HTTP finalizer.
        r=route(d)
        if (not tx.get("stopAckReturned") or tx.get("stopPhase")!="await_mode"
                or tx.get("reply") is not True or not tx.get("puback")
                or tx["cancelled"] or tx["client"] is not self.client
                or not self.connected or self.stop_jobs.get(r) is not tx
                or r in self.conflicts or d["name"] not in self.grants
                or tx["peer"] not in self.allowed_ips
                or not 0<=self.clock()-tx["stopCreated"]<STOP_JOB_TIMEOUT):
            return
        if self.standby_state(self.fresh(d,tx["afterRx"],STOP_MAX_AGE)) is True:
            tx["stopPhase"]="complete"
            self.trace_call("standby_observed",r,tx["firstMessageId"],len(tx["steps"]))

    def stop_summary(self,tx):
        phase=tx["stopPhase"]
        elapsed=max(0,self.clock()-tx["stopCreated"])
        if phase not in ("complete","failed") and elapsed>=STOP_JOB_TIMEOUT:
            phase="expired"
        return {"phase":phase,"elapsedS":round(elapsed,1),"commands":len(tx["steps"]),
                "reply":tx.get("reply"),"failureStatus":tx.get("stopFailureStatus"),
                "ackAccepted":bool(tx.get("stopAckReturned")),
                "ackPending":bool(tx.get("stopAckReturned") and phase=="await_mode" and tx.get("reply") is True)}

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
                ages={k:round(self.clock()-st["props"][k][1],1) for k in ("acMode","outputHomePower","gridInputPower","autoModel","inputLimit","outputLimit") if k in p}
                mode,mode_reason=self.effective_mode(d,p)
                devices.append(dict(d,online=online,error=error,age=round(self.clock()-ts,1) if ts is not None else None,
                    soc=p.get("electricLevel"),packCount=len(rep.get("packData",[])),
                    packExpected=pack_num if type(pack_num) is int and 0<=pack_num<=128 else None,
                    observedSn=st.get("sn",""),writeSupported=True,armed=d["name"] in self.grants,
                    acMode=p.get("acMode"),outputHomePower=p.get("outputHomePower"),gridInputPower=p.get("gridInputPower"),
                    effectiveAcMode=mode,directionReason=mode_reason,autoModel=p.get("autoModel"),inputLimit=p.get("inputLimit"),outputLimit=p.get("outputLimit"),
                    propertyAges=ages,last=self.last.get(d["name"]),
                    standby=(self.stop_summary(self.stop_jobs[route(d)]) if route(d) in self.stop_jobs else None),
                    activePending=route(d) in self.active_jobs,
                    traceDevice=self.trace.aliases.get(route(d)),traceEffect=self.trace.last_effect.get(route(d))))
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
                    "reports":self.received,"published":self.sent,"confirmed":self.confirmed,"confirmationFailed":self.confirmation_failed,"pending":len(self.pending),"activePending":sum(r not in self.pending for r in self.active_jobs),"rejected":self.rejected,"writeRejections":{
                        "last":dict(self.last_rejected) if self.last_rejected else None,
                        "reasons":[{"code":code,"message":WRITE_REJECTION_REASONS[code],"count":count}
                                   for code,count in sorted(self.rejection_reasons.items(),key=lambda x:(-x[1],x[0]))]},
                    "reportPoll":self.poll_snapshot(),"standbyAckEnabled":self.opts["standby_ack_enabled"],"trace":self.trace.summary(),"access":self.access.snapshot()}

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
                  protocol=mqtt.MQTTv31 if protocol=="3.1" else mqtt.MQTTv311,
                  clean_session=True,reconnect_on_failure=False)
    c.username_pw_set(user,pw)
    if tls:c.tls_set()
    c.on_connect=b.on_connect;c.on_subscribe=b.on_subscribe;c.on_disconnect=b.on_disconnect;c.on_message=b.on_message;c.on_connect_fail=b.on_connect_fail
    c.reconnect_delay_set(min_delay=1,max_delay=60)
    with b.lock:b.client=c;b.retire_client=False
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
    def answer(self,status,data,ctype="application/json; charset=utf-8"):
        timing=getattr(self,"_read_timing",None)
        if timing is None:return super().answer(status,data,ctype)
        # Measure the actual server response path, including JSON encoding and
        # socket write. A completed write does not prove client receipt.
        start=time.perf_counter()
        timing["responseAttempts"]+=1
        timing.setdefault("firstHttpStatus",status)
        timing["httpStatus"]=status
        if "prepareMs" not in timing:
            timing["prepareMs"]=round((start-timing["_locked"])*1000,3)
        timing["responseWritten"]=False
        try:
            result=super().answer(status,data,ctype)
            timing["responseWritten"]=True
            return result
        finally:
            timing["responseMs"]=round(timing["responseMs"]+(time.perf_counter()-start)*1000,3)

    def do_GET(self):
        b=self.bridge;capture=b.trace
        # No read tracing or cache snapshot unless a manual capture is active.
        entry=time.perf_counter() if capture.active else None
        started_utc=capture.utc() if entry is not None else None
        self._read_timing=None
        def run():
            lock_start=time.perf_counter() if entry is not None else None
            with b.lock:
                p=self.parts()
                if p in ([""],["list"]):
                    return self.answer(200,{"version":VERSION,"protocol":"zenSDK-style HTTP / MQTT","identityWrite":0,"controlProtocol":0,
                        "devices":[{"name":d["name"],"label":d["label"],"sn":d["sn"],"transport":"mqtt"} for d in b.devices]})
                if (entry is not None and b.trace is capture and capture.active
                        and len(p)==3 and p[1:]==["properties","report"]):
                    locked=time.perf_counter()
                    self._read_timing={"requestStarted":started_utc,"device":"unassigned",
                        "client":b.trace_call("client_alias",self.client_address[0]),
                        "authorizedWriteSource":self.client_address[0] in b.allowed_ips,
                        "lockWaitMs":round((locked-lock_start)*1000,3),"_locked":locked,
                        "httpStatus":None,"responseAttempts":0,"responseWritten":False,"responseMs":0.0}
                d=self.device("report")
                timing=self._read_timing
                if timing is not None:timing["device"]=capture.aliases.get(route(d),"unassigned")
                report=b.http_report(d)
                if timing is not None:
                    timing["prepareMs"]=round((time.perf_counter()-timing["_locked"])*1000,3)
                    snapshot=b.trace_call("read_snapshot",b.cache.get(route(d),{}),report["properties"])
                    if snapshot is not None:timing.update(snapshot)
                return self.answer(200,report)
        try:
            self.process(run)
        finally:
            timing=self._read_timing;self._read_timing=None
            if timing is not None:
                # Record only after the response, not while the socket is
                # awaiting a reply. Never transfer an in-flight request into a
                # stopped/replaced capture. The private timing marker is omitted.
                timing["serverElapsedMs"]=round((time.perf_counter()-entry)*1000,3)
                timing.pop("_locked",None)
                with b.lock:
                    if b.trace is capture and capture.active:b.trace_call("http_read",timing)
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
            if p==["api","trace"]:return self.answer(200,b.trace_export())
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
                elif p==["api","trace-start"]:return self.answer(200,b.trace_start(body))
                elif p==["api","trace-stop"]:return self.answer(200,b.trace_stop())
                elif p==["api","restore"]:
                    if body.get("confirm") is not True:raise ValueError("Wiederherstellung bestätigen")
                    b.restore(body.get("backup"))
                elif len(p)==2 and p[0]=="api" and p[1] in ("cloud-inspect","cloud-guard-on","cloud-guard-off","cloud-targets"):
                    return self.answer(200,b.access.cloud(p[1][6:],body))
                elif len(p)==2 and p[0]=="api" and p[1] in ("wan-status","wan-confirm","wan-set"):
                    return self.answer(200,b.access.wan_action(p[1][4:],body))
                elif len(p)==2 and p[0]=="api" and p[1] in ("manager-status","manager-off"):
                    return self.answer(200,b.access.manager_action(p[1][8:],body))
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
        threading.Thread(target=b.access.guard.run,args=(stop,b.access.guard_inputs),daemon=True).start()
        next_mqtt=0
        while not stop.is_set():
            old=None
            with b.lock:
                if b.retire_client and b.client:
                    old=b.client;b.client=None;b.connected=False;b.clear_runtime();b.cache.clear()
            if old:
                old.disconnect();old.loop_stop()
                next_mqtt=min(next_mqtt,time.monotonic()+1)
            if b.client is None and time.monotonic()>=next_mqtt:
                start_mqtt(b);next_mqtt=time.monotonic()+30
            b.check_grants();b.poll_reports();b.refresh_reports();b.trace_tick()
            if stop.wait(1):break
    finally:
        with b.lock:b.clear_runtime()
        if b.client:b.client.disconnect();b.client.loop_stop()
        for server in servers:
            if server in started:server.shutdown()
            server.server_close()

if __name__=="__main__":main()
