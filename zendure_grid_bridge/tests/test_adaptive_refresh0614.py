"""Offline v0.6.14: simulated delayed field reports, no actual broker/Hyper."""
import json,unittest,threading,time
from unittest.mock import patch
from test_grid import Grid,D,D2,CTRL,P,DIS,STOP
import bridge as m

class AdaptiveRefresh(unittest.TestCase):
    def setUp(self,setup=Grid.setUp):
        setup(self);self.arm();self.b.trace_start({"confirm":True})
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def reads(self):
        return [(a[0],json.loads(a[1]),kw) for a,kw in self.b.client.sent if a[0].endswith("/properties/read")]
    def power_writes(self):
        return [(a[0],json.loads(a[1])) for a,kw in self.b.client.sent if not a[0].endswith("/properties/read")]
    def ack_only(self,c,base,tail,body):
        if tail in ("function/invoke","properties/write"):
            c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
    def start_active(self,props=P):
        self.b.client.on_command=self.ack_only;self.write(props)
    def expect_pending(self):
        # Even with fresh, zero stored limits and a positive ACK, no fake
        # physical standby confirmation is returned.
        with self.assertRaises(m.RequestError) as cm:self.write(STOP)
        self.assertEqual(cm.exception.status,504)
    def test_prefetch_enables_existing_safe_fast_path(self):
        self.b.opts["standby_ack_enabled"]=False  # Original strict HTTP regression.
        # Real trace pattern: explicit setpoints followed by partial MQTT
        # power reports; mode/limits often only arrive in a full report.
        self.b.poll_reports();initial=len(self.reads())
        self.start_active()
        self.now+=14;self.report({"gridInputPower":750})
        self.b.refresh_reports();self.assertEqual(len(self.reads()),initial)
        self.now+=1;self.b.refresh_reports()
        self.assertEqual(len(self.reads()),initial+1)
        self.assertEqual(self.reads()[-1][1]["properties"],["getAll"])
        self.assertEqual(self.reads()[-1][2],{"qos":0,"retain":False})
        # Emulate the full report that arrives ~9-11 s after a read.
        self.now+=10;self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,"gridInputPower":750,"outputHomePower":0})
        self.write(dict(P,inputLimit=450));self.now+=1;self.report({"gridInputPower":450})
        n=len(self.power_writes())
        self.expect_pending();self.assertEqual(len(self.power_writes()),n+1)
        self.assertEqual(self.power_writes()[-1][1]["arguments"][0]["autoModel"],0)
        self.assertEqual(self.b.trace.summary()["standbyFastPreflight"],1)
        self.now+=10;self.report({"autoModel":0,"inputLimit":0,"outputLimit":0,"gridInputPower":0,"outputHomePower":0})
        self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(len(self.power_writes()),n+1)
    def test_same_scenario_disabled_needs_preflight_read_and_wait(self):
        self.b.opts["adaptive_refresh_enabled"]=False
        self.b.poll_reports();self.start_active()
        self.now+=15;self.report({"gridInputPower":750});self.b.refresh_reports()
        # With no prefetch there is no new full mode/limit proof.
        self.now+=10;self.write(dict(P,inputLimit=450));self.now+=1;self.report({"gridInputPower":450})
        n=len(self.power_writes())
        self.expect_pending()
        self.assertEqual(len(self.power_writes()),n)
        self.assertEqual(self.b.status()["devices"][0]["standby"]["phase"],"prepare_limits")

    def test_disabled_feature_never_adds_adaptive_read(self):
        self.b.opts["adaptive_refresh_enabled"]=False
        self.start_active();self.now+=30;self.b.refresh_reports()
        self.assertEqual(self.reads(),[])
    def test_read_only_no_unsolicited_writes_or_reads(self):
        self.b.disarm();self.now+=60;self.b.refresh_reports()
        self.assertEqual(self.b.client.sent,[])
        self.arm();self.now+=60;self.b.refresh_reports()
        self.assertEqual(self.b.client.sent,[])
    def test_cache_get_remains_passive_even_with_stale_values(self):
        self.start_active();self.now+=15
        before=len(self.b.client.sent)
        for _ in range(10):self.b.http_report(self.b.find("hyper01"));self.b.status()
        self.assertEqual(len(self.b.client.sent),before)
        self.b.refresh_reports()
        self.assertEqual(len(self.reads()),1)
    def test_rate_limit_and_fixed_periodic_poll(self):
        self.start_active();self.b.poll_reports()
        self.now+=15;self.b.refresh_reports();self.assertEqual(len(self.reads()),3)
        for _ in range(29):
            self.now+=1;self.b.refresh_reports()
        self.assertEqual(len(self.reads()),3)
        self.now+=1;self.b.refresh_reports();self.assertEqual(len(self.reads()),4)
        self.now+=15;self.b.poll_reports()
        self.assertEqual(len(self.reads()),6)
        self.b.refresh_reports();self.assertEqual(len(self.reads()),6)
        self.assertEqual(self.b.poll_snapshot()["adaptiveAccepted"],2)
    def test_no_extra_just_before_periodic_cycle(self):
        self.start_active();self.b.poll_reports()
        self.now+=56;self.report({"electricLevel":20})
        self.b.refresh_reports();self.assertEqual(len(self.reads()),2)
        self.now+=4;self.b.poll_reports();self.assertEqual(len(self.reads()),4)
    def test_fresh_active_direction_and_limits_no_extra_read(self):
        self.start_active()
        self.now+=6;self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,"gridInputPower":750,"outputHomePower":0})
        self.b.refresh_reports();self.assertEqual(self.reads(),[])
        # Old inactive-direction value alone is not a reason to poll.
        self.now+=9;self.report({"gridInputPower":749})
        self.b.refresh_reports();self.assertEqual(self.reads(),[])
        self.now+=9;self.b.refresh_reports()
        self.assertEqual(len(self.reads()),1)
        self.assertTrue(any(e.get("reason")=="active_power_refresh" for e in self.b.trace_export()["events"]))
    def test_parked_stop_read_after_delay_no_automatic_control(self):
        self.b.client.on_command=self.ack_only
        self.expect_pending()
        n=len(self.power_writes());r=len(self.reads())
        self.now+=14;self.b.refresh_reports();self.assertEqual(len(self.reads()),r)
        self.now+=1;self.b.refresh_reports();self.assertEqual(len(self.reads()),r+1)
        self.assertEqual(len(self.power_writes()),n)
        # Even a new report with nonzero limits cannot cause an automatic write.
        self.report({"autoModel":0,"inputLimit":750,"outputLimit":0,"gridInputPower":750,"outputHomePower":0})
        self.now+=30;self.b.refresh_reports();self.assertEqual(len(self.power_writes()),n)
        self.assertEqual(len(self.reads()),r+1)
        self.expect_pending()
        self.assertEqual(self.power_writes()[-1][1]["properties"],{"inputLimit":0})
    def test_confirmed_stop_does_not_refresh_or_repeat(self):
        self.b.client.on_command=self.ack_only;self.expect_pending()
        self.now+=16;self.report({"autoModel":0,"inputLimit":0,"outputLimit":0,"gridInputPower":0,"outputHomePower":0})
        n=len(self.b.client.sent);self.b.refresh_reports()
        self.assertEqual(len(self.b.client.sent),n)
        self.assertTrue(self.write(STOP)["applied"])
    def test_stop_confirmation_read_after_ack(self):
        timers=[];sequence=[]
        def hook(c,base,tail,body):
            sequence.append(tail)
            if tail=="function/invoke":
                def reply():
                    sequence.append("ack");c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
                t=threading.Timer(.025,reply);timers.append(t);t.start()
        self.b.client.on_command=hook
        try:
            self.expect_pending()
            self.assertEqual(sequence,["function/invoke","ack","properties/read"])
        finally:
            for t in timers:t.cancel();t.join()
    def test_refresh_not_allowed_when_disarmed_or_foreign_command(self):
        self.start_active()
        self.b.client.emit("iot/gDa3tb/D1/function/invoke",{"messageId":1,"function":"deviceAutomation"})
        self.now+=20;self.b.refresh_reports();self.assertEqual(self.reads(),[])
        self.start_active();self.b.disarm();self.arm()
        self.now+=20;self.b.refresh_reports();self.assertEqual(self.reads(),[])
    def test_wrong_broker_and_identity(self):
        self.start_active();self.now+=20
        self.b.broker_host="public.example";self.b.refresh_reports();self.assertEqual(self.reads(),[])
        self.b.broker_host="core-mosquitto";self.b.conflicts.add(m.route(D));self.b.refresh_reports();self.assertEqual(self.reads(),[])
    def test_refresh_failed_attempt_rate_limited(self):
        self.start_active();self.now+=15;self.b.client.rc=1;self.b.refresh_reports()
        self.assertEqual(self.b.trace.summary()["adaptiveReadErrors"],1)
        self.now+=1;self.b.refresh_reports();self.assertEqual(len(self.reads()),1)
        self.assertEqual(self.b.poll_snapshot()["adaptiveFailed"],1)
    def test_global_limit_and_independent_routes(self):
        self.report(dev=D2["deviceId"],sn=D2["sn"])
        self.b.arm(dict(names=[D["name"],D2["name"]],ips=[CTRL],exclusive=True,persistent=False,revision=self.b.revision()))
        self.start_active()
        self.b.write(self.b.find(D2["name"]),{"id":2,"sn":D2["sn"],"properties":P},CTRL)
        self.now+=8;self.b.refresh_reports();self.assertEqual(len(self.reads()),1)
        self.now+=4;self.b.refresh_reports();self.assertEqual(len(self.reads()),1)
        self.now+=1;self.b.refresh_reports();self.assertEqual(len(self.reads()),2)
        self.assertNotEqual(self.reads()[0][0],self.reads()[1][0])
        self.assertEqual(len(self.power_writes()),2)
    def test_grid_off_mode_stays_explicitly_unsupported(self):
        with self.assertRaises(m.RequestError) as cm:self.write({"gridOffMode":0})
        self.assertEqual(cm.exception.status,422);self.assertEqual(self.b.client.sent,[])
        ev=[e for e in self.b.trace_export()["events"] if e["event"]=="http_rejection"][-1]
        self.assertEqual(ev["reason"],"unsupported_grid_off_mode")
        self.assertEqual(ev["shape"]["unknownKeyCount"],1)
    def test_confirmation_v4_must_be_rearmed(self):
        self.arm(persistent=True)
        p=self.path/"write_policy.json";v=json.loads(p.read_text());v["confirmationVersion"]=4;p.write_text(json.dumps(v))
        b=m.Bridge(self.path,{},lambda:self.now);self.assertIsNone(b.policy);self.assertFalse(b.grants)

del Grid
