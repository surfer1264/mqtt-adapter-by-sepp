"""Bounded, passive and pseudonymized test journal. No MQTT/network writes.
The owning Bridge holds its existing RLock when invoking these methods.
Only numeric, explicitly selected device properties and protocol enums leave
the monitor; routes/identities/credentials are never exported.
"""
from collections import deque, OrderedDict
from datetime import datetime, timezone
import math

TRACE_CAPACITY=16000
CORRELATION_CAPACITY=4096
CORRELATION_TTL=180
CHECK_AFTER=20
STOP_RECHECK=90
REPORT_SAMPLE=1
CHECK_MAX_AGE=30
FIELDS=("acMode","autoModel","inputLimit","outputLimit","gridInputPower",
        "outputHomePower","hemsState","packInputPower",
        "outputPackPower","solarInputPower","electricLevel","socLimit","gridReverse",
        "chargingType","chargeLimit","hemsMode","sysState","faultLevel")
COMMAND_FIELDS=("acMode","autoModel","inputLimit","outputLimit","smartMode",
                "autoModelProgram","chargingPower","outPower","chargePower",
                "outputPower","hemsState","minSoc","socSet","gridReverse")
POWER_KEYS=("gridInputPower","outputHomePower")
ENERGY_KEYS=("chargePower","outputPower","gridInputPower","outputHomePower")
IMPORTANT=("acMode","autoModel","inputLimit","outputLimit","hemsState","socLimit","gridReverse")
FUNCTIONS={"deviceAutomation","hemsEP"}
# Only known numeric properties from the actual response; never identities,
# arbitrary property names, headers, request paths or serialized bodies.
READ_FIELDS=FIELDS+("minSoc","socSet","smartMode","inverseMaxPower","chargeMaxLimit")
READ_CLIENT_CAPACITY=32

def numeric(v):
    # Bound size as well as type; do not export arbitrary MQTT content.
    return type(v) in (int,float) and abs(v)<=1e9 and math.isfinite(v)

def numbers(raw,keys):
    if not isinstance(raw,dict):return {}
    return {k:raw[k] for k in keys if k in raw and numeric(raw[k])}

def safe_mid(mid):
    if type(mid) is int and 0<=mid<10**18:return str(mid)
    if type(mid) is str and 0<len(mid)<=18 and mid.isascii() and mid.isdecimal():return mid
    return None

def wire_summary(body):
    result=numbers(body.get("properties"),COMMAND_FIELDS)
    fn=body.get("function")
    if isinstance(fn,str) and fn in FUNCTIONS:result["function"]=fn
    args=body.get("arguments")
    if isinstance(args,list) and args and isinstance(args[0],dict):
        result.update(numbers(args[0],COMMAND_FIELDS))
        result.update(numbers(args[0].get("autoModelValue"),COMMAND_FIELDS))
    return result

class Trace:
    def __init__(self,clock,capacity=TRACE_CAPACITY,active=True):
        self.clock=clock;self.started=clock();self.active=active
        self.started_utc=self.utc() if active else None;self.stopped_utc=None
        self.events=deque(maxlen=capacity);self.seq=0;self.dropped=0;self.errors=0
        self.aliases={};self.alias_seq=0;self.requests=0
        self.correlation=OrderedDict();self.watches={};self.last_sample={}
        self.last_effect={};self.command_topics=0;self.command_topics_total=6
        self.clients={};self.read_total_ms=0.0
        self.energy_topics=0;self.energy_topics_total=3
        self.power_sources={}
        self.counts={"requests":0,"replies":0,"lateReplies":0,"unmatchedReplies":0,
                     "unknownCommands":0,"checksMatched":0,"checksDeviated":0,
                     "checksUnclear":0,"superseded":0,"firstPowerMatches":0,"activeResumes":0,"activeReadSkipped":0,"activeReadFallback":0,"standbyQuickPending":0,"standbyFastPreflight":0,"standbyAckPending":0,"standbyObserved":0,
                     "energyMessages":0,"energyPowerMessages":0,"energyNoPowerMessages":0,
                     "regularPowerMessages":0,"readReplyPowerMessages":0,
                     "adaptiveReads":0,"adaptiveReadErrors":0,"httpReads":0,"httpReadErrors":0,"httpReadMaxMs":None,"httpReadMaxPowerAgeS":None}
    @staticmethod
    def utc():return datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    def event(self,kind,r=None,**data):
        self.seq+=1
        e={"seq":self.seq,"time":self.utc(),"elapsedS":round(self.clock()-self.started,3),"event":kind}
        if r is not None:e["device"]=self.aliases.get(r,"unassigned")
        e.update(data)
        if len(self.events)==self.events.maxlen:self.dropped+=1
        self.events.append(e)
    def configure(self,routes):
        new=set(routes)
        for r in list(self.watches):
            if r not in new:
                self.finish_watch(r,"configuration_changed")
        # Never retain removed identities or unlimited alias mappings.
        self.aliases={r:a for r,a in self.aliases.items() if r in new}
        for r in routes:
            if r not in self.aliases:
                self.alias_seq+=1;self.aliases[r]="H%03d"%self.alias_seq
        self.last_sample={r:v for r,v in self.last_sample.items() if r in new}
        self.last_effect={r:v for r,v in self.last_effect.items() if r in new}
        self.power_sources={r:v for r,v in self.power_sources.items() if r in new}
        self.correlation=OrderedDict((k,v) for k,v in self.correlation.items() if k[0] in new)
        self.event("configuration",deviceCount=len(self.aliases))
    def prune(self):
        now=self.clock()
        while self.correlation:
            if len(self.correlation)>CORRELATION_CAPACITY or now-next(iter(self.correlation.values()))["sent"]>CORRELATION_TTL:
                self.correlation.popitem(last=False)
            else:break
    def snapshot(self,st,mode=None):
        now=self.clock();values={};ages={};rx={}
        for k in FIELDS:
            pair=st.get("props",{}).get(k)
            if pair and numeric(pair[0]):
                v,t=pair
                if now>=t:
                    values[k]=v;ages[k]=round(now-t,3);rx[k]=st.get("prop_rx",{}).get(k,0)
        return {"values":values,"ageS":ages,"rx":rx,"effectiveAcMode":mode}
    def count_power(self,r,source,values):
        """Count every numeric field arrival, independently of report sampling.
        Fixed sources and field names, bounded by configured routes. Times are
        MQTT receipt times, never asserted to be physical measurement times.
        """
        if not values:return
        by_field=self.power_sources.setdefault(r,{}).setdefault(source,{})
        now=self.clock()-self.started
        for k in values:
            item=by_field.get(k)
            if item is None:
                by_field[k]={"count":1,"firstS":round(now,3),"lastS":round(now,3),"maxGapS":None}
            else:
                gap=max(0,now-item["lastS"])
                item["count"]+=1;item["lastS"]=round(now,3)
                item["maxGapS"]=round(max(item["maxGapS"] or 0,gap),3)
    def energy(self,r,body,st):
        if r not in self.aliases:return
        self.counts["energyMessages"]+=1
        # Sun reads these two fields from properties. Observe additional
        # explicit power keys and top-level placement, without translating.
        # Missing/unknown schemas are recorded as such; no arbitrary payload.
        nested=numbers(body.get("properties"),ENERGY_KEYS)
        top=numbers(body,ENERGY_KEYS)
        self.counts["energyPowerMessages" if nested or top else "energyNoPowerMessages"]+=1
        self.count_power(r,"energyProperties",nested)
        self.count_power(r,"energyTopLevel",top)
        snap=self.snapshot(st)
        self.event("energy_observation",r,topic="properties/energy",messageId=safe_mid(body.get("messageId")),
                   propertiesValues=nested,topLevelValues=top,hasProperties=isinstance(body.get("properties"),dict),
                   regularValues={k:snap["values"][k] for k in POWER_KEYS if k in snap["values"]},
                   regularAgeS={k:snap["ageS"][k] for k in POWER_KEYS if k in snap["ageS"]})
    def power_source_summary(self):
        # Only aliases, never routes. Copy; previously exported summaries must
        # not change when a later MQTT message arrives.
        devices=[]
        for r,a in self.aliases.items():
            sources={}
            for source,fields in self.power_sources.get(r,{}).items():
                sources[source]={k:dict(v,meanGapS=round((v["lastS"]-v["firstS"])/(v["count"]-1),3) if v["count"]>1 else None) for k,v in fields.items()}
            devices.append({"device":a,"sources":sources})
        return devices
    def report(self,r,st,fields,mode,tail,mid=None):
        if r not in self.aliases:return
        power=numbers(fields,POWER_KEYS)
        if power:
            is_reply=tail=="properties/read/reply"
            self.counts["readReplyPowerMessages" if is_reply else "regularPowerMessages"]+=1
            self.count_power(r,"readReply" if is_reply else "report",power)
        snap=self.snapshot(st,mode)
        updated=[k for k in FIELDS if k in fields]
        if not updated:return
        now=self.clock();important={k:snap["values"].get(k) for k in IMPORTANT}
        old=self.last_sample.get(r)
        if tail!="properties/read/reply" and old is not None and now-old[0]<REPORT_SAMPLE and old[1]==important:return
        self.last_sample[r]=(now,important)
        self.event("report",r,topic=tail,messageId=safe_mid(mid),updated=updated,**snap)
        # Passive: estimate report latency for even short-lived targets. A
        # power match is NOT an MQTT acknowledgement or proof of standby.
        w=self.watches.get(r)
        if w and not w.get("firstPowerMatch") and not w["possibleInterference"]:
            inp,out=w["target"]
            fresh=all(k in snap["values"] and snap["values"][k]>=0 and snap["rx"][k]>w["afterRx"]
                      and snap["ageS"][k]<=CHECK_MAX_AGE for k in POWER_KEYS)
            if fresh and abs(snap["values"]["gridInputPower"]-inp)<=10 and abs(snap["values"]["outputHomePower"]-out)<=10:
                w["firstPowerMatch"]=True
                self.counts["firstPowerMatches"]+=1
                self.event("first_power_match",r,request=w["lastRequest"],target=w["target"],
                           elapsedFromCommandS=round(now-w["start"],3),**snap)
    def client_alias(self,peer):
        # Map only in RAM, bounded per capture; the addresses never leave it.
        if peer is None:return None
        if peer not in self.clients:
            if len(self.clients)>=READ_CLIENT_CAPACITY:return "C-overflow"
            self.clients[peer]="C%03d"%(len(self.clients)+1)
        return self.clients[peer]
    def read_snapshot(self,st,served):
        now=self.clock();values=numbers(served,READ_FIELDS);ages={}
        for k in values:
            pair=st.get("props",{}).get(k)
            if pair and numeric(pair[0]) and now>=pair[1]:ages[k]=round(now-pair[1],3)
        raw_mode=st.get("props",{}).get("acMode")
        ts=st.get("ts")
        return {"servedValues":values,"sourceAgeS":ages,
                "rawAcMode":raw_mode[0] if raw_mode and numeric(raw_mode[0]) else None,
                "reportAgeS":round(now-ts,3) if ts is not None and now>=ts else None}
    def http_read(self,data):
        self.counts["httpReads"]+=1
        if data.get("httpStatus")!=200 or not data.get("responseWritten"):
            self.counts["httpReadErrors"]+=1
        ms=data["serverElapsedMs"];self.read_total_ms+=ms
        old=self.counts["httpReadMaxMs"]
        self.counts["httpReadMaxMs"]=ms if old is None else max(old,ms)
        if data.get("httpStatus")==200 and data.get("responseWritten"):
            power_ages=[v for k,v in data.get("sourceAgeS",{}).items() if k in POWER_KEYS]
            if power_ages:
                old=self.counts["httpReadMaxPowerAgeS"]
                largest=max(power_ages)
                self.counts["httpReadMaxPowerAgeS"]=largest if old is None else max(old,largest)
        self.event("http_read",**data)
    def request(self,r,props,st,mode,peer=None):
        self.requests+=1;self.counts["requests"]+=1
        i=self.requests
        self.event("http_request",r,request=i,target=numbers(props,COMMAND_FIELDS),
                   client=self.client_alias(peer),before=self.snapshot(st,mode))
        return i
    def sent(self,r,request,mid,tail,body,props,rx):
        self.prune()
        key=(r,tail,safe_mid(mid))
        self.correlation[key]={"sent":self.clock(),"request":request,"httpStatus":None,"replySeen":False}
        self.prune()
        self.event("mqtt_send",r,request=request,messageId=safe_mid(mid),topic=tail,
                   qos=1,command=wire_summary(body))
        if tail=="function/invoke":
            target=(props["inputLimit"],props["outputLimit"])
            w=self.watches.get(r)
            if w and tuple(w["target"])==target:
                w["attempts"]+=1;w["lastRequest"]=request;w["lastHttpStatus"]=None
            else:
                if w:self.finish_watch(r,"superseded")
                self.watches[r]={"target":list(target),"start":self.clock(),"afterRx":rx,
                    "firstRequest":request,"lastRequest":request,"attempts":1,"lastHttpStatus":None,
                    "possibleInterference":False,"phase":20}
    def resume_stop(self,r,request,phase):
        self.event("standby_resume",r,request=request,phase=phase)
        w=self.watches.get(r)
        if w and tuple(w["target"])==(0,0):
            w["lastRequest"]=request;w["lastHttpStatus"]=None
            w["httpRetries"]=w.get("httpRetries",0)+1
    def adaptive_read(self,r,mid,reason,accepted):
        self.counts["adaptiveReads"]+=1
        if not accepted:self.counts["adaptiveReadErrors"]+=1
        self.event("mqtt_read_request",r,messageId=safe_mid(mid),reason=reason,accepted=accepted)

    def standby_fast_preflight(self,r,request):
        self.counts["standbyFastPreflight"]+=1
        self.event("standby_fast_preflight",r,request=request,reason="confirmed_same_direction_chain")
    def standby_ack_pending(self,r,request,mid):
        self.counts["standbyAckPending"]+=1
        self.event("standby_ack_pending",r,request=request,messageId=safe_mid(mid))

    def standby_observed(self,r,mid,steps):
        self.counts["standbyObserved"]+=1
        self.event("standby_complete",r,messageId=safe_mid(mid),steps=steps,source="passive_report")

    def standby_quick_pending(self,r,request,phase,reason):
        self.counts["standbyQuickPending"]+=1
        self.event("standby_quick_pending",r,request=request,phase=phase,reason=reason)
    def active_read_skipped(self,r):
        self.counts["activeReadSkipped"]+=1
    def active_read_fallback(self,r,accepted):
        self.counts["activeReadFallback"]+=1
    def resume_active(self,r,request,mid):
        self.counts["activeResumes"]+=1
        self.event("active_resume",r,request=request,messageId=safe_mid(mid))
        w=self.watches.get(r)
        if w:
            w["lastRequest"]=request;w["lastHttpStatus"]=None
            w["httpRetries"]=w.get("httpRetries",0)+1
    def broker_ack(self,r,mid,tail,ok):
        self.prune()
        item=self.correlation.get((r,tail,safe_mid(mid)))
        self.event("broker_ack" if ok else "broker_ack_failed",r,messageId=safe_mid(mid),
                   request=item["request"] if item else None,
                   latencyMs=round((self.clock()-item["sent"])*1000,1) if item else None)
    def reply(self,r,tail,body,retained=False):
        if r not in self.aliases:return
        self.prune()
        mid=safe_mid(body.get("messageId"));base=tail.removesuffix("/reply")
        item=self.correlation.get((r,base,mid)) if mid is not None else None
        success=body.get("success")
        val=int(success) if type(success) in (bool,int) and success in (0,1) else None
        output=body.get("output")
        out=output if isinstance(output,str) and output in ("success","error","fail","failed") else None
        late=bool(item and item["httpStatus"] is not None)
        duplicate=bool(item and item["replySeen"])
        if item:item["replySeen"]=True
        self.counts["replies"]+=1
        if late:self.counts["lateReplies"]+=1
        if item is None:self.counts["unmatchedReplies"]+=1
        self.event("mqtt_reply",r,topic=tail,messageId=mid,request=item["request"] if item else None,
                   matched=item is not None,late=late,duplicate=duplicate,success=val,
                   successType=type(success).__name__ if "success" in body else "missing",
                   successWire=success if isinstance(success,str) and success in ("0","1","true","false","success","error") else val,
                   output=out,code=body.get("code") if numeric(body.get("code")) else None,
                   httpStatus=item["httpStatus"] if item else None,
                   latencyMs=round((self.clock()-item["sent"])*1000,1) if item else None)
    def observed_command(self,r,tail,body):
        if r not in self.aliases:return
        self.prune()
        mid=safe_mid(body.get("messageId"))
        item=self.correlation.get((r,tail,mid)) if mid is not None else None
        own=item is not None
        if not own:
            self.counts["unknownCommands"]+=1
            if r in self.watches:self.watches[r]["possibleInterference"]=True
        self.event("mqtt_observed_command",r,topic=tail,messageId=mid,
                   request=item["request"] if item else None,
                   origin="bridge_correlated" if own else "unknown",command=wire_summary(body))
    def http_result(self,r,request,status,result):
        for (rr,tail,mid),item in self.correlation.items():
            if rr==r and item["request"]==request:item["httpStatus"]=status
        w=self.watches.get(r)
        if w and w["lastRequest"]==request:w["lastHttpStatus"]=status
        self.event("http_result",r,request=request,httpStatus=status,result=result)
    def finish_watch(self,r,reason):
        w=self.watches.pop(r,None)
        if not w:return
        if reason=="superseded":self.counts["superseded"]+=1
        self.event("effect_cancelled",r,reason=reason,firstRequest=w["firstRequest"],
                   lastRequest=w["lastRequest"],target=w["target"],attempts=w["attempts"])
    def connection(self,connected):
        self.event("mqtt_connection",connected=connected,observedCommandSubscriptions=self.command_topics,
                   observedEnergySubscriptions=self.energy_topics)
        if not connected:
            for r in list(self.watches):self.finish_watch(r,"connection_lost")
    def tick(self,cache,conflicts,connected,mode_for):
        now=self.clock();self.prune();warnings=[]
        for r,w in list(self.watches.items()):
            if not connected or r in conflicts:
                self.finish_watch(r,"connection_lost" if not connected else "identity_conflict")
                continue
            if now-w["start"]<w["phase"]:continue
            st=cache.get(r,{})
            snap=self.snapshot(st,mode_for(r))
            inp,out=w["target"];tol=10 if inp==out==0 else max(30,0.10*max(inp,out))
            fresh=all(k in snap["values"] and snap["values"][k]>=0 and snap["rx"][k]>w["afterRx"]
                      and snap["ageS"][k]<=CHECK_MAX_AGE for k in POWER_KEYS)
            if w["possibleInterference"]:result="possible_other_command"
            elif not fresh:result="no_fresh_power"
            elif abs(snap["values"]["gridInputPower"]-inp)<=tol and abs(snap["values"]["outputHomePower"]-out)<=tol:
                result="matches"
            else:result="deviation"
            key={"matches":"checksMatched","deviation":"checksDeviated"}.get(result,"checksUnclear")
            self.counts[key]+=1
            data=dict(result=result,checkAfterS=w["phase"],actualElapsedS=round(now-w["start"],2),
                      target=w["target"],toleranceW=tol,firstRequest=w["firstRequest"],
                      lastRequest=w["lastRequest"],attempts=w["attempts"],httpRetries=w.get("httpRetries",0),httpStatus=w["lastHttpStatus"],**snap)
            self.last_effect[r]=dict(data,time=self.utc())
            self.event("effect_check",r,**data)
            if result!="matches":warnings.append((self.aliases[r],result,w["phase"]))
            if w["phase"]==CHECK_AFTER and inp==out==0:
                w["phase"]=STOP_RECHECK
            else:self.watches.pop(r,None)
        return warnings
    def stop(self):
        if not self.active:return
        for r in list(self.watches):self.finish_watch(r,"recording_stopped")
        self.correlation.clear();self.clients.clear()
        self.event("recording_stopped")
        self.stopped_utc=self.utc()
        self.active=False
    def summary(self):
        return {"active":self.active,"hasCapture":self.started_utc is not None,
                "started":self.started_utc,"stopped":self.stopped_utc,"events":len(self.events),
                "capacity":self.events.maxlen,"dropped":self.dropped,"errors":self.errors,
                "pendingEffects":len(self.watches),"commandSubscriptions":self.command_topics,
                "commandSubscriptionsTotal":self.command_topics_total,
                "energySubscriptions":self.energy_topics,"energySubscriptionsTotal":self.energy_topics_total,
                "powerSources":self.power_source_summary(),
                "oldest":self.events[0]["time"] if self.events else None,
                "httpReadMeanMs":round(self.read_total_ms/self.counts["httpReads"],3) if self.counts["httpReads"] else None,**self.counts}
    def export(self,version):
        return {"format":"zendure-grid-mqtt-trace","schema":1,"version":version,
                "pseudonymized":True,"storage":"bounded RAM; retained after recording stops; export before a new recording or app restart",
                "summary":self.summary(),"targetOrder":["gridInputPower","outputHomePower"],
                "events":list(self.events)}
