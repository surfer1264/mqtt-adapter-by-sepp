"""Hardware-independent 0.6.6 regressions; no real battery writes."""
import json,unittest
from unittest.mock import patch
from test_grid import Grid,CTRL,P,DIS,STOP
import bridge as m

class NewGrid(unittest.TestCase):
    def setUp(self,setup=Grid.setUp):
        setup(self)
        self.b.trace_start({"confirm":True})
        self.report()
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def writes(self):
        return [(a[0].split("/",3)[-1],json.loads(a[1])) for a,_ in self.b.client.sent
                if not a[0].endswith("properties/read")]
    def expect(self,status,props=P,peer=CTRL):
        with patch.object(m,"WRITE_TIMEOUT",.025),self.assertRaises(m.RequestError) as e:
            self.write(props,peer=peer)
        self.assertEqual(e.exception.status,status)
    def partial(self,props):
        self.report(props)
    def arm_no_reply(self):
        self.arm();self.b.client.on_command=lambda *args:None
    def reply(self,success=1,index=-1):
        tail,cmd=self.writes()[index]
        self.b.client.emit("iot/gDa3tb/D1/"+tail+"/reply",{"messageId":cmd["messageId"],"success":success})
    def live(self,mode=8,inp=1200,out=1200,grid=750,home=0):
        self.partial(dict(autoModel=mode,inputLimit=inp,outputLimit=out,gridInputPower=grid,outputHomePower=home))
    def phase(self):
        return self.b.status()["devices"][0]["standby"]["phase"]

    def test_pre_zero_before_off_delayed_as_real_hyper(self):
        self.arm_no_reply();self.live()
        self.expect(504,STOP)
        self.assertEqual(self.phase(),"await_pre_zero")
        self.assertEqual(self.writes()[0][0],"properties/write")
        self.assertEqual(self.writes()[0][1]["properties"],{"inputLimit":0,"outputLimit":0})
        self.reply();self.expect(504,STOP)
        # Ack alone cannot trigger the model-off step.
        self.assertEqual(len(self.writes()),1)
        self.now+=8.3;self.partial({"inputLimit":0,"outputLimit":0})
        self.expect(504,STOP);self.assertEqual(len(self.writes()),1)
        self.now+=1.1;self.partial({"autoModel":8})
        self.b.trace_tick();self.b.poll_reports();self.assertEqual(len(self.writes()),1)
        self.expect(504,STOP)
        self.assertEqual([x[0] for x in self.writes()],["properties/write","function/invoke"])
        self.assertEqual(self.writes()[1][1]["arguments"][0]["autoModel"],0)
        self.now+=10;self.live(0,0,0,0)
        self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(self.phase(),"complete");self.assertEqual(len(self.writes()),2)
    def test_pre_zero_never_disables_if_write_ignored(self):
        self.arm_no_reply();self.live();self.expect(504,STOP);self.reply()
        self.now+=10;self.live();self.expect(504,STOP)
        self.assertEqual(len(self.writes()),1)
        self.now+=121;self.live();self.expect(504,STOP)
        self.assertEqual(self.phase(),"failed");self.assertEqual(len(self.writes()),1)
    def test_pre_zero_negative_ack_blocks_off_even_if_zero_report(self):
        self.arm_no_reply();self.live();self.expect(504,STOP);self.reply(0)
        self.live(8,0,0);self.expect(502,STOP)
        self.assertEqual(len(self.writes()),1)
    def test_pre_zero_only_changed_limits(self):
        self.arm_no_reply();self.live(out=0);self.expect(504,STOP)
        self.assertEqual(self.writes()[0][1]["properties"],{"inputLimit":0})
    def test_old_zero_limits_not_used_after_new_active_command(self):
        self.arm_no_reply();self.live(0,0,0,0)
        self.expect(504,P);self.reply()
        self.expect(504,STOP)
        self.assertEqual(self.phase(),"prepare_limits")
        self.assertEqual(len(self.writes()),1)
        self.now+=10;self.live()
        self.expect(504,STOP);self.assertEqual(self.writes()[-1][0],"properties/write")
    def test_missing_or_stale_preflight_no_write(self):
        self.arm_no_reply();self.now+=31;self.partial({"electricLevel":33})
        self.expect(504,STOP);self.assertEqual(self.phase(),"prepare_limits");self.assertFalse(self.writes())
        self.now+=3;self.live();self.expect(504,STOP);self.assertEqual(len(self.writes()),1)
    def test_new_target_aborts_pre_zero(self):
        self.arm_no_reply();self.live();self.expect(504,STOP)
        self.live(8,0,0);self.b.client.on_command=None
        self.assertTrue(self.write(DIS)["success"]);self.assertIsNone(self.b.status()["devices"][0]["standby"])
        self.b.trace_tick();self.assertEqual(len(self.writes()),2)
        self.assertEqual(self.writes()[1][1]["arguments"][0]["autoModel"],8)
    def test_late_positive_ack_reused_only_for_identical_retry(self):
        self.arm_no_reply();self.expect(504);self.now+=4;self.reply()
        self.assertEqual(len(self.writes()),1);self.assertEqual(self.b.confirmed,0)
        result=self.write()
        self.assertEqual(result["status"],"device_confirmed");self.assertIsNone(result["applied"])
        self.assertEqual(result["messageId"],self.writes()[0][1]["messageId"])
        self.assertEqual(len(self.writes()),1)
    def test_missing_ack_fresh_state_on_retry(self):
        self.arm_no_reply();self.expect(504);self.now+=4;self.live(8,1200,1200,750)
        result=self.write()
        self.assertEqual(result["status"],"state_confirmed");self.assertTrue(result["applied"])
        self.assertEqual(len(self.writes()),1)
    def test_old_matching_values_not_success(self):
        self.arm_no_reply();self.live();self.expect(504)
        self.now+=4;self.expect(504);self.assertEqual(len(self.writes()),1)
        # A partial report is insufficient (no fresh opposite power/model).
        self.partial({"gridInputPower":750});self.expect(504)
        self.assertEqual(len(self.writes()),1)
    def test_active_window_expiration_allows_explicit_retry(self):
        self.arm_no_reply();self.expect(504);self.now+=19;self.partial({"electricLevel":35})
        self.expect(504);self.assertEqual(len(self.writes()),2)
    def test_new_target_does_not_use_late_ack(self):
        self.arm_no_reply();self.expect(504);self.now+=4;self.reply()
        self.expect(504,DIS);self.assertEqual(len(self.writes()),2)
        self.assertEqual(self.writes()[-1][1]["arguments"][0]["autoModelValue"]["outPower"],350)
    def test_late_negative_fails_identical_retry(self):
        self.arm_no_reply();self.expect(504);self.reply(0);self.live()
        self.expect(502);self.assertEqual(len(self.writes()),1)
    def test_unknown_command_cancels_active_retry(self):
        self.arm_no_reply();self.expect(504);self.reply()
        self.b.client.emit("iot/gDa3tb/D1/function/invoke",{"messageId":12,"function":"deviceAutomation"})
        self.expect(504);self.assertEqual(len(self.writes()),2)
    def test_disarm_cancels_active_retry(self):
        self.arm_no_reply();self.expect(504);self.reply();self.b.disarm();self.arm()
        self.expect(504);self.assertEqual(len(self.writes()),2)
    def test_first_power_match_is_passive_and_privacy_safe(self):
        self.arm_no_reply();self.expect(504)
        self.now+=4;self.live()
        events=[x for x in self.b.trace_export()["events"] if x["event"]=="first_power_match"]
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["elapsedFromCommandS"],4)
        self.assertEqual(len(self.writes()),1)
    def test_rejected_shape_no_arbitrary_keys_or_values(self):
        self.arm()
        self.expect(422,{"inputLimit":"SECRET-VALUE","SECRET-KEY":42})
        e=[e for e in self.b.trace_export()["events"] if e["event"]=="http_rejection"][-1]
        self.assertEqual(e["shape"]["knownKeys"],["inputLimit"])
        self.assertEqual(e["shape"]["unknownKeyCount"],1)
        self.assertNotIn("SECRET",json.dumps(e))

del Grid
