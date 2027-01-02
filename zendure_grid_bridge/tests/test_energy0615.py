"""Offline: observe candidate additional power data without touching control state."""
import copy,json,types,unittest
from unittest.mock import patch
import test_grid as base
import bridge as m
from trace_monitor import Trace

class EnergyObservation(unittest.TestCase):
    setUp=base.Grid.setUp
    tearDown=base.Grid.tearDown
    connect=base.Grid.connect
    report=base.Grid.report
    arm=base.Grid.arm
    write=base.Grid.write

    def start(self):return self.b.trace_start({"confirm":True})
    def energy(self,body=None,topic="iot/gDa3tb/D1/properties/energy",retain=False,client=None):
        self.b.on_message(self.b.client if client is None else client,None,types.SimpleNamespace(
            topic=topic,retain=retain,payload=json.dumps(body if body is not None else {"properties":{"chargePower":600,"outputPower":0}}).encode()))
    def events(self):return [e for e in self.b.trace_export()["events"] if e["event"]=="energy_observation"]
    def snapshot(self):
        b=self.b
        return copy.deepcopy((b.cache,b.control_rx,b.rx_seq,b.received,b.stop_fast,b.refresh_watch,b.grants,b.allowed_ips,b.conflicts,b.client.sent))

    def test_subscriptions_optional_and_observation_proof_separate(self):
        self.assertEqual(len(self.b.client.filters),21)
        self.assertEqual(self.b.client.filters[-3:],[("+/+/properties/energy",0),("/+/+/properties/energy",0),("iot/+/+/properties/energy",0)])
        self.b.on_subscribe(self.b.client,None,1,[0]*18+[128]*3)
        self.assertTrue(self.b.connected);self.assertEqual(self.b.trace_command_topics,6)
        self.assertEqual(self.b.trace_energy_topics,0);self.assertTrue(self.b.stop_observation_complete())
        self.arm();self.start();self.energy();self.assertEqual(self.events(),[])
        self.assertTrue(self.write(base.P)["success"])
    def test_command_denial_not_masked_by_energy_grants(self):
        self.b.on_subscribe(self.b.client,None,1,[0]*12+[128]*6+[0]*3)
        self.assertTrue(self.b.connected);self.assertEqual(self.b.trace_command_topics,0)
        self.assertEqual(self.b.trace_energy_topics,3);self.assertFalse(self.b.stop_observation_complete())
        self.start();self.energy();self.assertEqual(len(self.events()),1)
    def test_required_subscription_denial_still_blocks(self):
        self.b.on_subscribe(self.b.client,None,1,[128]+[0]*20)
        self.assertFalse(self.b.connected);self.assertTrue(self.b.retire_client)
        self.assertEqual(self.b.trace_energy_topics,0)
    def test_disabled_then_started_then_stopped(self):
        before=self.snapshot();self.energy();self.assertEqual(self.snapshot(),before);self.assertEqual(self.events(),[])
        self.start();self.energy();self.assertEqual(len(self.events()),1)
        stopped=self.b.trace_stop();self.energy();self.assertEqual(self.b.trace.summary(),stopped)
        self.assertEqual(self.snapshot(),before)
        self.b.trace_start({"confirm":True,"replace":True});self.assertEqual(self.b.trace.summary()["energyMessages"],0)
        self.energy();self.assertEqual(len(self.events()),1)
    def test_capture_isolated_from_cache_and_control(self):
        self.arm();self.start();self.report({"gridInputPower":500,"outputHomePower":0,"autoModel":8})
        self.now+=4;before=self.snapshot();d=self.b.find("hyper01");old=self.b.http_report(d)
        self.energy({"properties":{"chargePower":999,"outputPower":31,"gridInputPower":999,"autoModel":0,"inputLimit":0,"outputLimit":0,"electricLevel":100}})
        self.assertEqual(self.snapshot(),before);self.assertEqual(self.b.http_report(d),old)
        e=self.events()[0];self.assertEqual(e["propertiesValues"],{"chargePower":999,"outputPower":31,"gridInputPower":999})
        self.assertEqual(e["regularValues"],{"gridInputPower":500,"outputHomePower":0})
        self.assertEqual(e["regularAgeS"],{"gridInputPower":4,"outputHomePower":4})
    def test_valid_prefixes_and_two_routes(self):
        self.start()
        for prefix in ("","/","iot/"):self.energy(topic=prefix+"gDa3tb/D1/properties/energy")
        self.energy(topic="iot/gDa3tb/D2/properties/energy")
        self.assertEqual([x["device"] for x in self.events()],["H001"]*3+["H002"])
        self.assertNotIn(("gDa3tb","D2"),self.b.cache) # no device discovery or liveness
    def test_untrusted_or_identifying_data_not_recorded(self):
        self.start();before=self.snapshot()
        for kwargs in ({"retain":True},{"topic":"iot/gDa3tb/unknown/properties/energy"},
                       {"topic":"iot/solarFlowPro/X/properties/energy"},{"client":object()},
                       {"body":{"sn":"wrong","properties":{"chargePower":500}}},
                       {"body":{"deviceId":"D2","properties":{"chargePower":1}}},
                       {"body":{"isHA":True,"properties":{"chargePower":1}}}):self.energy(**kwargs)
        self.assertEqual(self.events(),[]);self.assertEqual(self.snapshot(),before)
        self.energy({"sn":"TESTSERIAL1","messageId":"not-a-number-secret","token":"secret-credential","properties":{"outputPower":"secret","chargePower":True,"gridInputPower":3e14,"outputHomePower":0,"token":"secret-credential"}})
        e=self.events()[0];self.assertEqual(e["propertiesValues"],{"outputHomePower":0});self.assertIsNone(e["messageId"])
        wire=json.dumps(self.b.trace_export());self.assertNotIn("secret",wire);self.assertNotIn("TESTSERIAL",wire);self.assertNotIn("gDa3tb",wire)
    def test_conflict_ignored_and_no_identity_created(self):
        self.start();self.b.conflicts.add(("gDa3tb","D1"));before=self.snapshot();self.energy()
        self.assertEqual(self.events(),[]);self.assertEqual(before,self.snapshot())
    def test_counts_numeric_arrivals_even_when_report_sampling(self):
        self.start();self.report({"gridInputPower":123});self.now+=0.1;self.report({"gridInputPower":124})
        self.now+=2;self.report({"outputHomePower":0},topic="iot/gDa3tb/D1/properties/read/reply")
        self.energy({"properties":{"chargePower":124,"outputPower":0}});self.now+=1
        self.energy({"properties":{"chargePower":125}});self.now+=2
        self.energy({"outputPower":0});self.energy({"properties":{"energy":1}})
        x=self.b.trace.summary();self.assertEqual(x["regularPowerMessages"],2);self.assertEqual(x["readReplyPowerMessages"],1)
        self.assertEqual(x["energyMessages"],4);self.assertEqual(x["energyPowerMessages"],3);self.assertEqual(x["energyNoPowerMessages"],1)
        f=x["powerSources"][0]["sources"]
        self.assertEqual(f["report"]["gridInputPower"]["count"],2);self.assertEqual(f["report"]["gridInputPower"]["meanGapS"],0.1)
        self.assertEqual(f["energyProperties"]["chargePower"]["meanGapS"],1.0);self.assertEqual(f["energyTopLevel"]["outputPower"]["count"],1)
        self.energy();self.assertEqual(f["energyProperties"]["chargePower"]["count"],2) # detached previous summary
    def test_energy_does_not_make_old_report_fresh(self):
        self.start();self.now+=121;self.energy();self.assertEqual(self.b.received,1)
        with self.assertRaises(m.RequestError) as cm:self.b.report(self.b.find("hyper01"))
        self.assertEqual(cm.exception.status,503)
    def test_no_false_standby_confirmation(self):
        self.arm();self.start();self.report({"autoModel":8,"inputLimit":0,"outputLimit":0,"gridInputPower":450,"outputHomePower":0})
        self.energy({"properties":{"chargePower":0,"outputPower":0,"autoModel":0,"gridInputPower":0,"outputHomePower":0}})
        f=self.b.fresh(self.b.find("hyper01"),0,30)
        self.assertFalse(self.b.standby_state(f));self.assertEqual(f["autoModel"],8);self.assertEqual(f["gridInputPower"],450)
    def test_diagnostic_failure_does_not_break_control(self):
        self.arm();self.start();before=self.snapshot()
        with patch.object(self.b.trace,"energy",side_effect=RuntimeError("recording failed")):self.energy()
        self.assertEqual(self.b.trace.errors,1);self.assertEqual(before,self.snapshot())
        self.assertTrue(self.write(base.P)["success"])
    def test_disconnect_updates_coverage(self):
        self.start();self.b.on_disconnect(self.b.client,None)
        self.assertEqual(self.b.trace.summary()["energySubscriptions"],0);self.energy();self.assertFalse(self.events())
        self.connect(self.b);self.assertEqual(self.b.trace.summary()["energySubscriptions"],3)
    def test_bounded_ring_and_removed_routes(self):
        t=Trace(lambda:self.now,capacity=4);r=("gDa3tb","D1");t.configure([r])
        for _ in range(10):t.energy(r,{"properties":{"chargePower":1}},{});self.now+=1
        self.assertEqual(len(t.events),4);self.assertEqual(t.counts["energyMessages"],10);self.assertEqual(t.dropped,7)
        t.configure([]);self.assertEqual(t.power_sources,{});self.assertEqual(t.power_source_summary(),[])
