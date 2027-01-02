"""0.6.5: simulate delayed telemetry from the real 0.6.4 capture.
No real MQTT broker or device is contacted. Tests use synthetic identities.
"""
import json,time,unittest
from unittest.mock import patch
from test_grid import Grid,D,D2,CTRL,P,DIS,STOP
import bridge as m

class StandbyResume(unittest.TestCase):
    def setUp(self,setup=Grid.setUp):
        setup(self)
        self.b.trace_start({"confirm":True})
        self.report()
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def writes(self,b=None):
        b=b or self.b
        return [(args[0],json.loads(args[1])) for args,_ in b.client.sent if
                not args[0].endswith("properties/read")]
    def zero(self,grid=0,dev="D1",sn="TESTSERIAL1"):
        self.report({"autoModel":0,"inputLimit":0,"outputLimit":0,
                     "gridInputPower":grid,"outputHomePower":0},dev=dev,sn=sn)
    def delayed(self):
        def hook(c,base,tail,body):
            if tail in ("function/invoke","properties/write"):
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
        self.b.client.on_command=hook
    def expect(self,status,props=STOP,peer=CTRL):
        with patch.object(m,"WRITE_TIMEOUT",.035),self.assertRaises(m.RequestError) as e:
            self.write(props,peer=peer)
        self.assertEqual(e.exception.status,status)
    def phase(self,dev=0):
        return self.b.status()["devices"][dev]["standby"]["phase"]
    def first(self):
        self.arm();self.delayed();self.expect(504);self.assertEqual(self.phase(),"await_mode")
    def limits_ready(self,inp=1200,out=1200):
        self.now+=8.3;self.report({"inputLimit":inp,"outputLimit":out,"acMode":1})
        self.now+=1.1;self.report({"autoModel":0})
        self.now+=4;self.report({"gridInputPower":1200,"outputHomePower":0})
    def test_real_capture_delayed_mode_and_limits_across_three_requests(self):
        self.first()
        self.now+=8.28;self.report({"inputLimit":1200,"outputLimit":1200,"acMode":1})
        self.expect(504);self.assertEqual(len(self.writes()),1)
        self.now+=1.04;self.report({"autoModel":0})
        self.now+=4.2;self.report({"gridInputPower":1200,"outputHomePower":0})
        # The next authorized HTTP request advances the existing stop job.
        self.expect(504);self.assertEqual(self.phase(),"await_zero")
        writes=self.writes()
        self.assertEqual(len(writes),2)
        self.assertEqual(writes[1][1]["properties"],{"inputLimit":0,"outputLimit":0})
        self.now+=9.4;self.zero()
        result=self.write(STOP)
        self.assertEqual(result["status"],"state_confirmed");self.assertTrue(result["applied"])
        self.assertEqual(result["messageId"],writes[0][1]["messageId"])
        self.assertEqual(self.phase(),"complete");self.assertEqual(len(self.writes()),2)
        events=self.b.trace_export()["events"]
        self.assertEqual(sum(e["event"]=="standby_complete" for e in events),1)
        self.assertGreaterEqual(sum(e["event"]=="standby_resume" for e in events),3)
    def test_parked_stop_never_writes_without_new_http(self):
        self.first();self.limits_ready()
        self.b.trace_tick();self.b.check_grants();self.b.status()
        self.b.poll_reports()
        self.assertEqual(len(self.writes()),1)
        self.assertEqual(self.phase(),"await_mode")
    def test_early_repeated_zero_is_fast_and_not_resent(self):
        self.first()
        n=len(self.b.client.sent);self.now+=4
        start=time.monotonic()
        with self.assertRaises(m.RequestError) as cm:self.write(STOP)
        self.assertEqual(cm.exception.status,504)
        self.assertLess(time.monotonic()-start,.5)
        self.assertEqual(len(self.b.client.sent),n)
    def test_only_confirmed_nonzero_limit_is_written(self):
        self.first();self.limits_ready(inp=1200,out=0);self.expect(504)
        self.assertEqual(self.writes()[-1][1]["properties"],{"inputLimit":0})
        self.now+=10;self.zero();self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(len(self.writes()),2)
    def test_stale_mode_no_cleanup(self):
        self.first();self.limits_ready()
        self.now+=31;self.report({"gridInputPower":1200,"outputHomePower":0})
        self.expect(504);self.assertEqual(len(self.writes()),1)
    def test_no_cleanup_if_recent_model_changed_back(self):
        self.first();self.limits_ready()
        self.report({"autoModel":8})
        self.expect(504);self.assertEqual(len(self.writes()),1)
    def test_zero_before_cleanup_does_not_send_unnecessary_write(self):
        self.first();self.now+=9.4;self.zero()
        self.assertTrue(self.write(STOP)["applied"]);self.assertEqual(len(self.writes()),1)
    def test_ack_after_http_timeout_correlates_to_parked_job(self):
        self.arm();self.b.client.on_command=lambda *a:None;self.expect(504)
        mid=self.writes()[0][1]["messageId"]
        self.now+=1;self.b.client.emit("iot/gDa3tb/D1/function/invoke/reply",{"messageId":mid,"success":1})
        self.assertTrue(self.b.status()["devices"][0]["standby"]["reply"])
        self.limits_ready();self.delayed();self.expect(504)
        self.assertEqual(len(self.writes()),2)
    def test_late_negative_reply_blocks_cleanup(self):
        self.arm();self.b.client.on_command=lambda *a:None;self.expect(504)
        mid=self.writes()[0][1]["messageId"]
        self.b.client.emit("iot/gDa3tb/D1/function/invoke/reply",{"messageId":mid,"success":0})
        self.limits_ready();self.expect(502)
        self.assertEqual(self.phase(),"failed");self.assertEqual(len(self.writes()),1)
    def test_cleanup_positive_reply_but_actual_power_nonzero(self):
        self.first();self.limits_ready();self.expect(504)
        self.now+=9.4;self.zero(grid=1200)
        self.expect(504);self.assertEqual(len(self.writes()),2)
        self.now+=3;self.zero();self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(len(self.writes()),2)
    def test_cleanup_ack_ignored_if_only_old_zero_fields_available(self):
        self.first();self.limits_ready();self.expect(504)
        self.now+=10;self.report({"gridInputPower":0,"outputHomePower":0})
        self.expect(504);self.assertEqual(len(self.writes()),2)
    def test_new_target_cancels_parked_stop(self):
        self.first();self.limits_ready()
        self.assertTrue(self.write(P)["success"]);self.assertEqual(len(self.writes()),2)
        self.assertIsNone(self.b.status()["devices"][0]["standby"])
        self.now+=12;self.zero();self.b.trace_tick()
        self.assertEqual(len(self.writes()),2)
        self.expect(504);self.assertEqual(len(self.writes()),3)
        self.assertEqual(self.writes()[-1][1]["arguments"][0]["autoModel"],0)
    def test_settings_write_also_invalidates_old_stop(self):
        self.first();self.limits_ready()
        self.assertTrue(self.write({"minSoc":150})["success"])
        self.assertIsNone(self.b.status()["devices"][0]["standby"])
        self.assertEqual(self.writes()[-1][1]["properties"],{"minSoc":150})
    def test_unknown_mqtt_command_cancels_parked_stop(self):
        self.first();self.limits_ready()
        self.b.client.emit("iot/gDa3tb/D1/function/invoke",{"messageId":1,"function":"deviceAutomation","arguments":[{"autoModel":8}]})
        self.assertIsNone(self.b.status()["devices"][0]["standby"])
        # An unknown observed command invalidates the prior report barrier.
        self.expect(504);self.assertEqual(len(self.writes()),1)
        self.now+=2;self.limits_ready()
        self.expect(504);self.assertEqual(len(self.writes()),2)
        self.assertTrue(self.writes()[-1][0].endswith("properties/write"))
    def test_own_echo_does_not_cancel(self):
        self.first()
        mid=self.writes()[0][1]["messageId"]
        self.b.client.emit("iot/gDa3tb/D1/function/invoke",{"messageId":mid,"function":"deviceAutomation"})
        self.assertEqual(self.phase(),"await_mode")
    def test_disarm_and_rearm_cancel_pending_cleanup(self):
        self.first();self.limits_ready();self.b.disarm()
        self.assertFalse(self.b.stop_jobs);self.expect(403)
        self.arm();self.expect(504)
        self.assertEqual(len(self.writes()),2)
        self.assertTrue(self.writes()[-1][0].endswith("properties/write"))
    def test_disconnect_cancels_and_old_reply_cannot_revive(self):
        self.first();old=self.b.client;mid=self.writes()[0][1]["messageId"]
        self.b.on_disconnect(old,None);self.assertFalse(self.b.stop_jobs)
        self.connect(self.b);self.report();self.arm()
        old.emit("iot/gDa3tb/D1/function/invoke/reply",{"messageId":mid,"success":1})
        self.assertFalse(self.b.stop_jobs)
    def test_wrong_permitted_peer_cannot_resume_same_job(self):
        self.b.arm(dict(names=["hyper01"],ips=[CTRL,"192.168.10.6"],exclusive=True,persistent=False,revision=self.b.revision()))
        self.delayed();self.expect(504);self.limits_ready()
        self.expect(409,peer="192.168.10.6");self.assertEqual(len(self.writes()),1)
    def test_expired_job_latches_no_automatic_resend(self):
        self.first();self.now+=121
        self.report({"autoModel":0,"inputLimit":1200,"outputLimit":1200,
                     "gridInputPower":1201,"outputHomePower":0})
        self.expect(504);self.assertEqual(self.phase(),"failed")
        self.expect(504);self.assertEqual(len(self.writes()),1)
    # 0.7.2: A delayed follow-up 0 W request must not be blocked forever
    # by a preflight that never attempted a device write.
    def preflight_only(self):
        self.arm();self.delayed();self.write(dict(P,inputLimit=40))
        self.now+=8;self.report({"gridInputPower":40})
        self.expect(504);self.assertEqual(self.phase(),"prepare_limits")
        self.assertEqual(len(self.writes()),1)
        return self.b.stop_jobs[m.route(D)]

    def test_preflight_expires_then_fresh_zero_request_restarts(self):
        old=self.preflight_only()
        self.now+=8;self.report({"autoModel":8,"inputLimit":0,"outputLimit":0})
        # The controller waits more than two minutes before its next 0 W.
        self.now+=130;self.report({"gridInputPower":40,"outputHomePower":0})
        self.expect(504)
        self.assertTrue(old["cancelled"])
        self.assertIsNot(old,self.b.stop_jobs[m.route(D)])
        self.assertEqual(self.phase(),"prepare_limits")
        self.assertEqual(len(self.writes()),1)  # stale limits cannot authorize OFF
        self.report({"autoModel":8,"inputLimit":0,"outputLimit":0})
        self.b.client.on_command=None
        self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(len(self.writes()),2)
        self.assertEqual(self.writes()[-1][1]["arguments"][0]["autoModel"],0)
        self.assertTrue(any(e["event"]=="standby_preflight_restart" for e in self.b.trace_export()["events"]))

    def test_expired_preflight_current_limits_can_authorize_new_stop(self):
        old=self.preflight_only()
        self.now+=121
        self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,
                     "gridInputPower":40,"outputHomePower":0})
        self.b.client.on_command=None
        self.assertTrue(self.write(STOP)["applied"])
        self.assertTrue(old["cancelled"]);self.assertEqual(len(self.writes()),2)

    def test_expired_preflight_never_restarts_from_background_or_report(self):
        old=self.preflight_only()
        self.now+=130
        self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,"gridInputPower":40,"outputHomePower":0})
        self.b.trace_tick();self.b.check_grants();self.b.poll_reports();self.b.status()
        self.assertIs(old,self.b.stop_jobs[m.route(D)])
        self.assertEqual(len(self.writes()),1)
        self.assertEqual(self.phase(),"expired")

    def test_expired_preflight_cannot_restart_from_another_peer(self):
        self.b.arm(dict(names=["hyper01"],ips=[CTRL,"192.168.10.6"],exclusive=True,persistent=False,revision=self.b.revision()))
        self.delayed();self.write(dict(P,inputLimit=40))
        self.now+=8;self.report({"gridInputPower":40});self.expect(504)
        old=self.b.stop_jobs[m.route(D)]
        self.now+=121
        self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,"gridInputPower":40,"outputHomePower":0})
        self.expect(409,peer="192.168.10.6")
        self.expect(403,peer="192.168.10.99")
        self.assertIs(old,self.b.stop_jobs[m.route(D)])
        self.assertEqual(len(self.writes()),1)

    def test_preflight_timeout_detected_inside_request_can_be_replaced(self):
        old=self.preflight_only()
        self.now+=121
        self.report({"gridInputPower":40,"outputHomePower":0})
        # Simulate the deadline being crossed within an already admitted POST.
        with self.b.lock,self.assertRaises(m.RequestError) as err:
            self.b.tx_check(self.b.find("hyper01"),old)
        self.assertEqual(err.exception.status,504)
        self.assertEqual(self.phase(),"failed")
        self.assertTrue(old["stopPreflightExpired"])
        self.report({"autoModel":8,"inputLimit":0,"outputLimit":0})
        self.b.client.on_command=None
        self.assertTrue(self.write(STOP)["applied"])
        self.assertTrue(old["cancelled"]);self.assertEqual(len(self.writes()),2)

    def test_expired_preflight_nonzero_limits_still_need_pre_zero(self):
        self.preflight_only();self.now+=121
        self.report({"autoModel":8,"inputLimit":1200,"outputLimit":0,"gridInputPower":40,"outputHomePower":0})
        self.expect(504)
        self.assertEqual(self.phase(),"await_pre_zero")
        self.assertEqual(self.writes()[-1][1]["properties"],{"inputLimit":0})
        self.assertEqual(len(self.writes()),2)
        # Even the pre-zero write alone makes the expired job non-restartable.
        self.now+=121;self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,"gridInputPower":40,"outputHomePower":0})
        self.expect(504);self.expect(504)
        self.assertEqual(self.phase(),"failed")
        self.assertEqual(len(self.writes()),2)

    def test_expired_rejected_stop_does_not_restart(self):
        self.arm()
        def reject(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":0})
        self.b.client.on_command=reject
        self.expect(502);self.assertEqual(self.phase(),"failed")
        self.now+=121;self.report()
        self.expect(502);self.assertEqual(len(self.writes()),1)

    def test_completed_stop_reconfirm_current_data_without_resend(self):
        self.arm();self.assertTrue(self.write(STOP)["applied"])
        self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(len(self.writes()),1)
        self.now+=31
        self.expect(504);self.assertEqual(len(self.writes()),1)
        self.zero();self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(len(self.writes()),1)
    def test_completed_stop_new_nonzero_state_needs_new_explicit_stop(self):
        self.arm();self.assertTrue(self.write(STOP)["applied"])
        self.now+=5;self.report({"autoModel":8,"inputLimit":1200,"outputLimit":1200,
                                "gridInputPower":300,"outputHomePower":0})
        self.assertTrue(self.write(STOP)["applied"]);self.assertEqual(len(self.writes()),3)
        self.assertEqual([x[0].split("/")[-2:] for x in self.writes()][1:],[["properties","write"],["function","invoke"]])
    def test_prior_confirmation_version_invalidated(self):
        self.arm(persistent=True);p=self.path/"write_policy.json"
        obj=json.loads(p.read_text());obj["confirmationVersion"]=2;p.write_text(json.dumps(obj))
        b=m.Bridge(self.path,{},lambda:self.now)
        self.assertIsNone(b.policy);self.assertFalse(b.grants)
    def test_three_hyper_independent_pending_jobs(self):
        third=dict(D,name="hyper03",deviceId="D3",sn="TESTSERIAL3")
        ds=[D,D2,third];self.b.save_config(ds,self.b.revision())
        for d in ds:self.report(dev=d["deviceId"],sn=d["sn"])
        self.b.arm(dict(names=[d["name"] for d in ds],ips=[CTRL],exclusive=True,persistent=False,revision=self.b.revision()))
        self.delayed()
        def stop(d):
            with patch.object(m,"WRITE_TIMEOUT",.025):
                return self.b.write(self.b.find(d["name"]),{"id":1,"sn":d["sn"],"properties":STOP},CTRL)
        for d in ds:
            with self.assertRaises(m.RequestError):stop(d)
        self.assertEqual(len(self.b.stop_jobs),3);self.assertEqual(len(self.writes()),3)
        self.now+=10
        for d in ds:
            self.report({"autoModel":0,"inputLimit":1200,"outputLimit":1200,"gridInputPower":1200,"outputHomePower":0},
                        dev=d["deviceId"],sn=d["sn"])
        for d in ds:
            with self.assertRaises(m.RequestError):stop(d)
        self.assertEqual(len(self.writes()),6)
        self.now+=10
        for d in ds:self.zero(dev=d["deviceId"],sn=d["sn"])
        for d in ds:self.assertTrue(stop(d)["applied"])
        self.assertEqual(len(self.writes()),6)
del Grid
