import json
import threading
import unittest
from triade.models.android_native_provider import AndroidNativeProvider, MODEL, MODEL_SHA, PROVIDER
from triade.core.contracts import InputPacket, SignalPacket, MemoryPacket, PlanPacket
from triade.core.crystal import Crystal
from triade.core.safety import Safety

def result(**changes):
    return json.dumps(dict(status="PASS", response="respuesta fixture",
        generated_tokens=3, prompt_tokens=12, model_sha256=MODEL_SHA,
        cpu_threads=2, gpu_layers=0, context=1024) | changes)

class NativeProviderTests(unittest.TestCase):
    def test_roles_and_metadata(self):
        calls=[]
        def transport(*args):
            calls.append(args)
            return result()
        p=AndroidNativeProvider(transport)
        self.assertFalse(p.health()["ok"])
        r=p.generate(MODEL,"Hola","Sistema",{"num_predict":8},use_active_peft=True)
        self.assertTrue(r.ok)
        self.assertEqual(calls,[("Sistema","Hola",8)])
        self.assertEqual(r.provider,PROVIDER)
        self.assertEqual(r.eval_count,3)
        self.assertEqual(r.prompt_eval_count,12)
        self.assertTrue(r.peft_requested)
        self.assertFalse(r.peft_applied)
        self.assertTrue(p.health()["native_generation_observed"])
    def test_no_fallback(self):
        def unavailable(*args):
            raise OSError("fixture")
        p=AndroidNativeProvider(unavailable)
        self.assertFalse(p.generate(MODEL,"hola").ok)
        self.assertFalse(p.health()["ok"])
        self.assertFalse(p.embed(MODEL,"hola").ok)
    def test_request_rejected_before_transport(self):
        calls=[]
        p=AndroidNativeProvider(lambda *args:calls.append(args))
        for args,kwargs in [
            (("other","hi"),{}),
            ((MODEL,""),{}),
            ((MODEL,"<|im_start|>"),{}),
            ((MODEL,"a"*4097),{}),
            ((MODEL,"hi"),{"response_format":{"type":"object"}}),
            ((MODEL,"hi"),{"options":{"num_gpu":1}}),
            ((MODEL,"hi"),{"options":{"num_predict":97}}),
            ((MODEL,"hi"),{"options":{"num_predict":True}}),
            ((MODEL,"hi"),{"options":{"temperature":1}}),
            ((MODEL,"hi"),{"options":{"unknown":1}}),
        ]:
            with self.subTest(args=str(args)[:50],kwargs=kwargs):
                self.assertFalse(p.generate(*args,**kwargs).ok)
        self.assertEqual(calls,[])
    def test_invalid_output_rejected(self):
        for raw in ["bad json", "[]",result(model_sha256="wrong"),result(cpu_threads=8),
                    result(generated_tokens=0),result(generated_tokens=65),result(prompt_tokens=513),
                    result(response=""),result(status="ERROR")]:
            with self.subTest(raw=raw[:100]):
                p=AndroidNativeProvider(lambda *args:raw)
                self.assertFalse(p.generate(MODEL,"hello").ok)
                self.assertFalse(p.health()["ok"])
    def test_single_inflight(self):
        entered=threading.Event()
        release=threading.Event()
        outcomes=[]
        def transport(*args):
            entered.set()
            if not release.wait(5):raise RuntimeError("timeout")
            return result()
        p=AndroidNativeProvider(transport)
        t=threading.Thread(target=lambda:outcomes.append(p.generate(MODEL,"first")))
        t.start()
        try:
            self.assertTrue(entered.wait(5))
            self.assertEqual(p.generate(MODEL,"second").error,"native model busy")
        finally:
            release.set()
            t.join(5)
        self.assertFalse(t.is_alive())
        self.assertTrue(outcomes[0].ok)
    def test_original_crystal_and_safety(self):
        run=InputPacket("fixture")
        signals=SignalPacket(run.run_id,"diagnostic","neutral","low","low")
        memory=MemoryPacket(run.run_id,confidence=0.0)
        crystal=Crystal().regulate(signals,memory)
        allowed=Safety().review(signals,PlanPacket(run.run_id,"fixture",tools=[]),crystal,memory)
        denied=Safety().review(signals,PlanPacket(run.run_id,"fixture",tools=["shell"]),crystal,memory)
        self.assertEqual(crystal.run_id,run.run_id)
        self.assertEqual(allowed.status,"approved")
        self.assertNotEqual(denied.status,"approved")

if __name__ == "__main__":
    unittest.main()
