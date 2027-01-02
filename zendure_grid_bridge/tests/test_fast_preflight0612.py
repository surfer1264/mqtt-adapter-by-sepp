"""Regression of real 0.6.11 trace pattern: ACK every ~4.5s, full mode/limit
reports every ~30s, zero targets before the next full report. Simulated only."""
import unittest,json
from unittest.mock import patch
from test_grid import Grid,D,P,STOP,DIS,CTRL
import bridge as m

class FastPreflight(unittest.TestCase):
    def setUp(self,setup=Grid.setUp):
        setup(self);self.b.opts["standby_ack_enabled"]=False;self.arm();self.b.trace_start({"confirm":True})
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def writes(self):
        return [(a[0].split("/",3)[-1],json.loads(a[1])) for a,_ in self.b.client.sent if not a[0].endswith("properties/read")]
    def ack_only(self,c,base,tail,body):
        if tail in ("function/invoke","properties/write"):
            c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
    def chain(self):
        self.b.client.on_command=self.ack_only
        self.assertTrue(self.write(P)["success"])
        self.now+=4.5
        self.report({"autoModel":8})
        self.assertTrue(self.write(dict(P,inputLimit=660))["success"])
        self.now+=4.5
        self.report({"inputLimit":0,"outputLimit":0})
        self.report({"gridInputPower":630,"outputHomePower":0})
        self.assertTrue(self.write(dict(P,inputLimit=173))["success"])
        self.now+=4.5
        self.report({"gridInputPower":124,"outputHomePower":0})
    def stop_pending(self):
        with patch.object(m,"WRITE_TIMEOUT",.08),self.assertRaises(m.RequestError) as e:
            self.write(STOP)
        self.assertEqual(e.exception.status,504)
    def fast_count(self):
        return self.b.trace.summary()["standbyFastPreflight"]
    def assert_blocked(self):
        n=len(self.writes());self.stop_pending()
        self.assertEqual(len(self.writes()),n)
        self.assertEqual(self.b.status()["devices"][0]["standby"]["phase"],"prepare_limits")
        self.assertEqual(self.fast_count(),0)

    def test_trace_pattern_immediate_off_then_real_confirmation(self):
        self.chain()
        n=len(self.writes())
        self.stop_pending()
        self.assertEqual(len(self.writes()),n+1)
        self.assertEqual(self.writes()[-1][1]["arguments"][0]["autoModel"],0)
        self.assertEqual(self.fast_count(),1)
        self.assertEqual(self.b.status()["devices"][0]["standby"]["phase"],"await_mode")
        # ACK is not a confirmed physical stop; partial mode still not enough.
        self.report({"autoModel":0})
        self.stop_pending();self.assertEqual(len(self.writes()),n+1)
        self.report({"inputLimit":0,"outputLimit":0,"gridInputPower":0,"outputHomePower":0})
        self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(len(self.writes()),n+1)

    def test_first_activation_old_zero_not_eligible(self):
        self.b.client.on_command=self.ack_only
        self.write(P);self.report({"gridInputPower":750})
        self.assert_blocked()

    def test_different_direction_invalidates_chain(self):
        self.chain();self.write(DIS);self.report({"gridInputPower":0,"outputHomePower":350})
        self.assert_blocked()

    def test_foreign_command_invalidates_chain(self):
        self.chain()
        self.b.client.emit("iot/gDa3tb/D1/properties/write",{"messageId":9,"properties":{"minSoc":20}})
        self.assert_blocked()

    def test_nonzero_limit_then_zero_without_new_mode_proof_not_eligible(self):
        self.chain()
        self.report({"inputLimit":1200});self.report({"inputLimit":0})
        self.assert_blocked()

    def test_missing_limit_not_assumed_zero(self):
        self.chain();self.report({"outputLimit":None});self.assert_blocked()

    def test_stale_evidence_not_eligible(self):
        self.chain();self.now+=31;self.report({"gridInputPower":124})
        self.assert_blocked()

    def test_incomplete_command_observation_not_eligible(self):
        self.chain();self.b.on_subscribe(self.b.client,None,1,[0]*12+[128]*6+[0]*3)
        self.assert_blocked()

    def test_negative_late_ack_invalidates_chain(self):
        self.chain()
        mid=self.writes()[-1][1]["messageId"]
        self.b.client.emit("iot/gDa3tb/D1/function/invoke/reply",{"messageId":mid,"success":0})
        self.assert_blocked()

    def test_disarm_rearm_invalidates_chain(self):
        self.chain();self.b.disarm();self.arm();self.assert_blocked()

    def test_mode_change_invalidates_chain(self):
        self.chain();self.report({"autoModel":0});self.assert_blocked()

    def test_pre_zero_for_current_nonzero_limits_stays_strict(self):
        self.chain();self.report({"autoModel":8,"inputLimit":1200,"outputLimit":0})
        n=len(self.writes());self.stop_pending()
        self.assertEqual(len(self.writes()),n+1)
        self.assertEqual(self.writes()[-1][1]["properties"],{"inputLimit":0})
        self.assertEqual(self.fast_count(),0)
        self.stop_pending();self.assertEqual(len(self.writes()),n+1)
        self.report({"autoModel":8,"inputLimit":0,"outputLimit":0})
        self.stop_pending();self.assertEqual(self.writes()[-1][1]["arguments"][0]["autoModel"],0)
        self.assertEqual(self.fast_count(),0)

    def test_new_target_cancels_fast_stop(self):
        self.chain();self.stop_pending();n=len(self.writes())
        self.write(dict(P,inputLimit=125))
        self.now+=10;self.report({"autoModel":8,"inputLimit":0,"outputLimit":0})
        self.b.trace_tick()
        self.assertEqual(len(self.writes()),n+1)
        self.assertIsNone(self.b.status()["devices"][0]["standby"])

    def test_trace_off_does_not_disable_operational_fast_path(self):
        self.chain();self.b.trace_stop()
        before=self.b.trace_export()
        n=len(self.writes());self.stop_pending()
        self.assertEqual(len(self.writes()),n+1)
        self.assertEqual(self.b.trace_export(),before)

del Grid
