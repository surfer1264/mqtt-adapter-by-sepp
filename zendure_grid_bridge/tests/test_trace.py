"""Integration checks: diagnostics must not influence real control paths."""
import json
from unittest.mock import patch
import bridge as m
from trace_monitor import Trace
from test_grid import Grid, D, P, STOP, DIS

# Reuse fixture methods, not inherited test_* methods (avoid duplicate count).
import unittest
class TraceGrid(unittest.TestCase):
    def setUp(self,setup=Grid.setUp):
        setup(self)
        self.b.trace_start({"confirm":True})
        self.report()
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def events(self,kind):return [x for x in self.b.trace_export()["events"] if x["event"]==kind]
    def fresh_power(self,grid,out,**kw):
        self.report({"gridInputPower":grid,"outputHomePower":out,"autoModel":8,**kw})
    def test_trace_started_and_report_pseudonym(self):
        e=self.events("report")[-1]
        self.assertEqual(e["device"],"H001")
        self.assertEqual(e["values"]["gridInputPower"],0)
        self.assertEqual(self.b.status()["devices"][0]["traceDevice"],"H001")
        self.assertEqual(self.b.trace_export()["summary"]["commandSubscriptions"],6)
    def test_reply_timing_and_broker_trace(self):
        self.arm();self.write()
        req=self.events("http_request")[-1];reply=self.events("mqtt_reply")[-1]
        self.assertEqual(reply["request"],req["request"])
        self.assertEqual(reply["success"],1);self.assertEqual(reply["latencyMs"],0)
        self.assertFalse(reply["late"]);self.assertTrue(reply["matched"])
        self.assertEqual(self.events("http_result")[-1]["httpStatus"],200)
        self.assertEqual(self.events("broker_ack")[-1]["messageId"],reply["messageId"])
    def test_late_reply_after_504_observed_not_applied(self):
        self.arm();self.b.client.on_command=lambda *a:None
        with patch.object(m,"WRITE_TIMEOUT",.025),self.assertRaises(m.RequestError) as e:
            self.write()
        self.assertEqual(e.exception.status,504)
        mid=int(self.events("mqtt_send")[-1]["messageId"])
        self.now+=4
        self.b.client.emit("iot/gDa3tb/D1/function/invoke/reply",{"messageId":mid,"success":1})
        late=self.events("mqtt_reply")[-1]
        self.assertTrue(late["late"]);self.assertEqual(late["httpStatus"],504)
        self.assertEqual(late["latencyMs"],4000)
        self.assertEqual(self.b.confirmed,0);self.assertEqual(self.b.trace.summary()["lateReplies"],1)
    def test_effect_after_20_seconds_matches_without_extra_writes(self):
        self.arm();self.write()
        n=len(self.b.client.sent);self.now+=19;self.b.trace_tick()
        self.assertFalse(self.events("effect_check"))
        self.now+=1;self.fresh_power(750,0);self.b.trace_tick()
        e=self.events("effect_check")[-1]
        self.assertEqual(e["result"],"matches");self.assertEqual(e["target"],[750,0])
        self.assertEqual(len(self.b.client.sent),n)
    def test_ack_only_then_real_power_deviation(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
        self.b.client.on_command=hook
        self.assertEqual(self.write()["status"],"device_confirmed")
        self.now+=20;self.fresh_power(0,0);self.b.trace_tick()
        self.assertEqual(self.events("effect_check")[-1]["result"],"deviation")
        self.assertEqual(self.b.trace.summary()["checksDeviated"],1)
    def test_missing_post_command_report_not_success(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
        self.b.client.on_command=hook
        self.write();self.now+=20;self.b.trace_tick()
        self.assertEqual(self.events("effect_check")[-1]["result"],"no_fresh_power")
    def test_standby_recheck_at_90_seconds(self):
        self.arm();self.write(STOP)
        self.now+=20
        self.report({"autoModel":0,"inputLimit":0,"outputLimit":0,"gridInputPower":0,"outputHomePower":0})
        self.b.trace_tick();self.assertEqual(self.events("effect_check")[-1]["checkAfterS"],20)
        self.now+=70;self.report({"autoModel":0,"inputLimit":1200,"outputLimit":0,"gridInputPower":1198,"outputHomePower":0})
        n=len(self.b.client.sent);self.b.trace_tick()
        self.assertEqual(self.events("effect_check")[-1]["checkAfterS"],90)
        self.assertEqual(self.events("effect_check")[-1]["result"],"deviation")
        self.assertEqual(len(self.b.client.sent),n)
    def test_superseded_target_not_misclassified(self):
        self.arm();self.write(P);self.now+=10;self.write(DIS)
        self.assertEqual(self.events("effect_cancelled")[-1]["reason"],"superseded")
        self.now+=10;self.b.trace_tick();self.assertFalse(self.events("effect_check"))
        self.now+=10;self.fresh_power(0,350);self.b.trace_tick()
        self.assertEqual(self.events("effect_check")[-1]["target"],[0,350])
    def test_identical_retries_keep_timing(self):
        self.arm();self.write(P);self.now+=10;self.write(P)
        self.now+=10;self.fresh_power(750,0);self.b.trace_tick()
        e=self.events("effect_check")[-1]
        self.assertEqual(e["attempts"],2);self.assertEqual(e["actualElapsedS"],20)
    def test_observed_own_vs_unknown_and_no_new_publish(self):
        self.arm();self.write()
        mid=int(self.events("mqtt_send")[-1]["messageId"]);n=len(self.b.client.sent)
        self.b.client.emit("iot/gDa3tb/D1/function/invoke",{"messageId":mid,"function":"deviceAutomation"})
        self.b.client.emit("iot/gDa3tb/D1/properties/write",{"messageId":9,"properties":{"inputLimit":1000},"isHA":True})
        events=self.events("mqtt_observed_command")
        self.assertEqual([x["origin"] for x in events],["bridge_correlated","unknown"])
        self.now+=20;self.fresh_power(750,0);self.b.trace_tick()
        self.assertEqual(self.events("effect_check")[-1]["result"],"possible_other_command")
        self.assertEqual(len(self.b.client.sent),n)
    def test_optional_command_subscription_failure_keeps_core(self):
        self.b.on_subscribe(self.b.client,None,1,[0]*12+[128]*6+[0]*3)
        self.assertTrue(self.b.connected);self.assertEqual(self.b.trace.summary()["commandSubscriptions"],0)
        self.b.on_subscribe(self.b.client,None,1,[128]+[0]*17);self.assertFalse(self.b.connected)
    def test_privacy_and_only_configured_routes(self):
        self.arm();self.write()
        self.b.client.emit("iot/gDa3tb/D1/function/invoke/reply",{"messageId":"PRIVATE-TOKEN-1","success":"PRIVATE-TOKEN-2","output":"PRIVATE-TOKEN-3"})
        self.b.client.emit("iot/gDa3tb/D1/properties/write",{"messageId":17,"properties":{"inputLimit":500,"password":"PRIVATE-TOKEN-4"}})
        self.report({"gridInputPower":3,"private":"PRIVATE-TOKEN-5"})
        n=len(self.events("mqtt_observed_command"))
        self.b.client.emit("iot/gDa3tb/UNKNOWN/properties/write",{"messageId":2,"properties":{"inputLimit":100}})
        self.assertEqual(len(self.events("mqtt_observed_command")),n)
        raw=json.dumps(self.b.trace_export())
        for secret in ("TESTSERIAL","PRIVATE-TOKEN","192.168.","gDa3tb","hyper01","UNKNOWN"):
            self.assertNotIn(secret,raw)
    def test_trace_error_does_not_break_write(self):
        self.arm()
        with patch.object(self.b.trace,"sent",side_effect=RuntimeError("test")):
            self.assertTrue(self.write()["success"])
        self.assertGreater(self.b.trace.errors,0)
    def test_disconnect_cancels_pending_effect(self):
        self.arm();self.write()
        self.b.on_disconnect(self.b.client,None)
        self.assertEqual(self.events("effect_cancelled")[-1]["reason"],"connection_lost")
        self.assertEqual(self.b.trace.summary()["pendingEffects"],0)
    def test_ring_and_correlation_expire(self):
        t=Trace(lambda:self.now,capacity=3)
        for i in range(5):t.event("test",value=i)
        self.assertEqual(len(t.events),3);self.assertEqual(t.dropped,2)
        self.assertEqual(t.events[0]["value"],2)
        self.arm();self.write();self.now+=181;self.b.trace_tick()
        self.assertFalse(self.b.trace.correlation)
    def test_unknown_reply_format_is_recorded_without_false_success(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":"1","output":"success"})
        self.b.client.on_command=hook
        with patch.object(m,"WRITE_TIMEOUT",.025),self.assertRaises(m.RequestError):self.write()
        e=self.events("mqtt_reply")[-1]
        self.assertIsNone(e["success"]);self.assertEqual(e["successWire"],"1")
        self.assertEqual(e["output"],"success")
    def test_three_devices_independent_effects(self):
        d2=dict(D,name="hyper02",deviceId="D2",sn="TESTSERIAL2")
        d3=dict(D,name="hyper03",deviceId="D3",sn="TESTSERIAL3")
        self.b.save_config([D,d2,d3],self.b.revision())
        for dev,sn in [("D1","TESTSERIAL1"),("D2","TESTSERIAL2"),("D3","TESTSERIAL3")]:
            self.report(dev=dev,sn=sn)
        self.b.arm(dict(names=["hyper01","hyper02","hyper03"],ips=["192.168.10.5"],exclusive=True,persistent=False,revision=self.b.revision()))
        for d,props in zip(self.b.devices,(P,DIS,STOP)):
            self.b.write(d,{"id":1,"sn":d["sn"],"properties":props},"192.168.10.5")
        self.now+=20
        for d,(grid,out) in zip(self.b.devices,((750,0),(0,350),(0,0))):
            self.report({"gridInputPower":grid,"outputHomePower":out},dev=d["deviceId"],sn=d["sn"])
        self.b.trace_tick()
        e=self.events("effect_check")
        self.assertEqual([x["device"] for x in e],["H001","H002","H003"])
        self.assertTrue(all(x["result"]=="matches" for x in e))
    def test_retained_and_wrong_identity_not_observed(self):
        self.arm();self.write()
        n=len(self.events("mqtt_reply"))
        mid=int(self.events("mqtt_send")[-1]["messageId"])
        self.b.client.emit("iot/gDa3tb/D1/function/invoke/reply",{"messageId":mid,"success":1},retain=True)
        self.b.client.emit("iot/gDa3tb/D1/function/invoke/reply",{"messageId":mid,"success":1,"sn":"WRONG"})
        self.assertEqual(len(self.events("mqtt_reply")),n)
    def test_reports_throttled_but_mode_changes_logged(self):
        self.report({"gridInputPower":5})
        n=len(self.events("report"))
        self.report({"gridInputPower":6})
        self.assertEqual(len(self.events("report")),n)
        self.report({"autoModel":8})
        self.assertEqual(len(self.events("report")),n+1)
        self.now+=1;self.report({"gridInputPower":7})
        self.assertEqual(len(self.events("report")),n+2)
    def test_trace_endpoint_ingress_only(self):
        import threading,http.client
        server=m.Server(("127.0.0.1",0),m.UI,self.b)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            def get():
                c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=2)
                try:
                    c.request("GET","/api/trace");r=c.getresponse();return r.status,json.loads(r.read())
                finally:c.close()
            self.assertEqual(get()[0],403)
            with patch.object(m,"INGRESS_IP","127.0.0.1"):
                status,body=get();self.assertEqual(status,200)
                self.assertEqual(body["format"],"zendure-grid-mqtt-trace")
        finally:server.shutdown();server.server_close()
# Do not expose imported Grid in unittest discovery.
del Grid
