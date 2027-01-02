"""Regression of the 01 Jan 2027 log pattern, offline synthetic identities.
Default 0.6.16 early ACK applies to a one-step, preflight-proven stop only.
"""
import json,unittest,threading,http.client
from unittest.mock import patch
from test_grid import Grid,D,D2,CTRL,P,DIS,STOP
import bridge as m

class StandbyAck(unittest.TestCase):
    def setUp(self,setup=Grid.setUp):
        setup(self);self.arm();self.b.trace_start({"confirm":True})
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def writes(self):
        return [(a[0],json.loads(a[1])) for a,_ in self.b.client.sent if not a[0].endswith("/properties/read")]
    def ack(self,c,base,tail,body):
        if tail in ("function/invoke","properties/write"):
            c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
    def chain(self,props=P):
        self.b.client.on_command=self.ack
        self.write(props)
        self.now+=4.5
        self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,
                     "gridInputPower":props["inputLimit"],"outputHomePower":props["outputLimit"]})
        self.write(props);self.now+=4.5
    def pending(self):
        result=self.write(dict(STOP,smartMode=1))
        self.assertTrue(result["success"]);self.assertEqual(result["status"],"device_confirmed")
        self.assertIsNone(result["applied"]);self.assertTrue(result["standbyPending"])
        self.assertEqual(self.b.status()["devices"][0]["standby"]["phase"],"await_mode")
        return result
    def error(self,code,props=STOP,peer=CTRL):
        with patch.object(m,"WRITE_TIMEOUT",.05),patch.object(m,"STOP_REPLY_GRACE",.02),self.assertRaises(m.RequestError) as cm:
            self.write(props,peer=peer)
        self.assertEqual(cm.exception.status,code)
    def zero(self):
        self.report({"autoModel":0,"inputLimit":0,"outputLimit":0,
                     "gridInputPower":0,"outputHomePower":0})
    def last_reply(self,success=1,mid=None,retain=False):
        self.b.client.emit("iot/gDa3tb/D1/function/invoke/reply",
            {"messageId":self.writes()[-1][1]["messageId"] if mid is None else mid,"success":success},retain=retain)
    def phase(self):
        return self.b.status()["devices"][0]["standby"]["phase"]

    def test_ack_is_not_physical_power_and_passive_complete(self):
        self.chain();n=len(self.writes());ans=self.pending()
        self.assertEqual(len(self.writes()),n+1)
        self.assertEqual(self.b.report(self.b.find("hyper01"))["properties"]["gridInputPower"],750)
        self.assertEqual(self.b.http_report(self.b.find("hyper01"))["properties"]["autoModel"],8)
        self.assertEqual(self.b.trace.summary()["standbyAckPending"],1)
        self.now+=2;self.report({"autoModel":0});self.assertEqual(self.phase(),"await_mode")
        self.now+=2;self.report({"gridInputPower":0,"outputHomePower":0});self.assertEqual(self.phase(),"await_mode")
        self.now+=4;self.report({"inputLimit":0,"outputLimit":0});self.assertEqual(self.phase(),"complete")
        self.assertEqual(self.b.trace.summary()["standbyObserved"],1)
        self.assertEqual(len(self.writes()),n+1)
        confirmed=self.write(STOP)
        self.assertEqual(confirmed["status"],"state_confirmed");self.assertTrue(confirmed["applied"])
        self.assertEqual(confirmed["messageId"],ans["messageId"]);self.assertNotIn("standbyPending",confirmed)
        self.assertEqual(len(self.writes()),n+1)

    def test_discharge_stop_ack(self):
        self.chain(DIS);self.pending()
        self.assertEqual(self.b.http_report(self.b.find("hyper01"))["properties"]["outputHomePower"],350)
    def test_idempotent_ack_deadline_and_no_resend(self):
        self.chain();a=self.pending();n=len(self.writes())
        self.now+=4.5;b=self.pending();self.assertEqual(a["messageId"],b["messageId"])
        self.now+=6;self.error(504);self.assertEqual(len(self.writes()),n)
        self.zero();self.assertEqual(self.phase(),"complete");self.assertEqual(len(self.writes()),n)
    def test_strict_fallback(self):
        self.b.opts["standby_ack_enabled"]=False
        self.chain();self.error(504);self.assertEqual(self.phase(),"await_mode")
        self.zero();self.assertEqual(self.phase(),"await_mode")
        self.assertTrue(self.write(STOP)["applied"])
    def test_no_device_ack_not_only_broker_puback(self):
        self.chain();self.b.client.on_command=lambda *a:None;self.error(504)
        self.assertEqual(self.b.trace.summary()["standbyAckPending"],0)
    def test_wrong_or_ambiguous_ack(self):
        self.chain()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"]+1,"success":1})
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":"1"})
        self.b.client.on_command=hook;self.error(504)
    def test_retained_ack_does_not_count(self):
        self.chain()
        def hook(c,base,tail,body):
            if tail=="function/invoke":c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1},retain=True)
        self.b.client.on_command=hook;self.error(504)
    def test_negative_ack(self):
        self.chain()
        def hook(c,base,tail,body):
            if tail=="function/invoke":c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":0})
        self.b.client.on_command=hook;self.error(502)
    def test_puback_missing_disarms_even_with_device_ack(self):
        self.chain();self.b.client.ack=False;self.error(503);self.assertFalse(self.b.grants)
    def test_nonzero_prewrite_stays_strict(self):
        self.chain()
        self.report({"autoModel":8,"inputLimit":1200,"outputLimit":0})
        self.error(504);self.assertEqual(self.phase(),"await_pre_zero")
        self.assertTrue(self.writes()[-1][0].endswith("/properties/write"))
        n=len(self.writes())
        self.report({"autoModel":8,"inputLimit":1200,"outputLimit":0})
        self.error(504);self.assertEqual(self.phase(),"await_pre_zero");self.assertEqual(len(self.writes()),n)
        self.report({"autoModel":8,"inputLimit":0,"outputLimit":0})
        self.error(504);self.assertEqual(self.phase(),"await_mode")
        self.assertEqual(self.b.trace.summary()["standbyAckPending"],0)
    def test_new_nonzero_limit_during_stop_disables_ack(self):
        self.chain()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                self.ack(c,base,tail,body)
                self.report({"inputLimit":1200})
        self.b.client.on_command=hook;self.error(504)
        self.assertEqual(self.phase(),"await_mode")
    def test_new_missing_limit_during_stop_disables_ack(self):
        self.chain()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                self.ack(c,base,tail,body);self.report({"inputLimit":None})
        self.b.client.on_command=hook;self.error(504)
    def test_observation_incomplete(self):
        self.chain();self.b.on_subscribe(self.b.client,None,1,[0]*12+[128]*6+[0]*3)
        self.error(504);self.assertEqual(self.b.trace.summary()["standbyAckPending"],0)
    def test_late_negative_after_ack_no_completion(self):
        self.chain();self.pending();n=len(self.writes());self.last_reply(0);self.zero()
        self.assertEqual(self.phase(),"failed");self.error(502);self.assertEqual(len(self.writes()),n)
    def test_no_readback_timeout_no_autonomous_write(self):
        self.chain();self.pending();n=len(self.writes())
        self.now+=121;self.report({"gridInputPower":100});self.b.check_grants()
        self.assertEqual(self.phase(),"failed");self.error(504);self.assertEqual(len(self.writes()),n)
    def test_new_target_cancels_pending_and_no_background_write(self):
        self.chain();self.pending();n=len(self.writes());self.write(dict(P,inputLimit=123))
        self.now+=2;self.zero();self.b.refresh_reports();self.b.trace_tick()
        self.assertEqual(len(self.writes()),n+1)
        self.assertIsNone(self.b.status()["devices"][0]["standby"])
    def test_external_write_cancels_pending(self):
        self.chain();self.pending();n=len(self.writes())
        self.b.client.emit("iot/gDa3tb/D1/function/invoke",{"messageId":4,"function":"deviceAutomation"})
        self.zero();self.assertIsNone(self.b.status()["devices"][0]["standby"]);self.assertEqual(len(self.writes()),n)
    def test_disarm_disconnect_cancels_pending(self):
        self.chain();self.pending();old=self.b.client;self.b.on_disconnect(old,None)
        self.assertFalse(self.b.stop_jobs);self.assertFalse(self.b.grants)
    def test_three_sequential_http_stops_accepted_no_physical_claim(self):
        third=dict(D,name="hyper03",deviceId="D3",sn="TESTSERIAL3")
        ds=[D,D2,third];self.b.save_config(ds,self.b.revision())
        for d in ds:self.report(dev=d["deviceId"],sn=d["sn"])
        self.b.arm(dict(names=[d["name"] for d in ds],ips=[CTRL],exclusive=True,persistent=False,revision=self.b.revision()))
        self.b.allowed_ips.add("127.0.0.1")
        self.b.client.on_command=self.ack
        def call(d,props):
            c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=2)
            try:
                c.request("POST","/"+d["name"]+"/properties/write",body=json.dumps({"id":1,"sn":d["sn"],"properties":props}),headers={"Content-Type":"application/json"})
                r=c.getresponse();return r.status,json.loads(r.read())
            finally:c.close()
        server=m.Server(("127.0.0.1",0),m.Facade,self.b)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            for d in ds:self.assertEqual(call(d,P)[0],200)
            self.now+=4.5
            for d in ds:self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,"gridInputPower":750,"outputHomePower":0},dev=d["deviceId"],sn=d["sn"])
            self.now+=4.5
            for d in ds:
                code,result=call(d,dict(STOP,smartMode=1))
                self.assertEqual(code,200);self.assertEqual(result["status"],"device_confirmed")
                self.assertIsNone(result["applied"]);self.assertTrue(result["standbyPending"])
            self.assertEqual(len(self.writes()),6)
            for d in ds:self.report({"autoModel":0,"inputLimit":0,"outputLimit":0,"gridInputPower":0,"outputHomePower":0},dev=d["deviceId"],sn=d["sn"])
            self.assertEqual([x["standby"]["phase"] for x in self.b.status()["devices"]],["complete"]*3)
            self.assertEqual(len(self.writes()),6)
        finally:server.shutdown();server.server_close()
    def test_old_safety_version_requires_rearming(self):
        self.arm(persistent=True)
        p=self.path/"write_policy.json";v=json.loads(p.read_text());v["confirmationVersion"]=5;p.write_text(json.dumps(v))
        b=m.Bridge(self.path,{},lambda:self.now);self.assertIsNone(b.policy);self.assertFalse(b.grants)
    def test_diagnostics_off_does_not_change_operation(self):
        self.chain();self.b.trace_stop();frozen=self.b.trace_export()
        self.pending();self.zero();self.assertEqual(self.phase(),"complete");self.assertEqual(frozen,self.b.trace_export())

del Grid
