import unittest
from pathlib import Path
import numpy as np
from PIL import Image
from provenance import source_rows,source_note,read_actions,encoder_hint
from explain import fit, MASKS, explain, overlay
from review import conclusion, spoken_result, ensemble, family, detail_rows, sample
from test_app import make_clip


class TestExtra(unittest.TestCase):
    def test_history(self):
        self.assertEqual(encoder_hint({"encoder":"Lavf62"},{"SOFTWARE":"CapCut 2.4"}),"CapCut")
        self.assertEqual(encoder_hint({"title":"CapCut","software":"not CapCut"}),"Unknown")
        self.assertEqual(encoder_hint({"encoder":"Lavf62.7.100"}),"FFmpeg library")
        r={"encoder":"FFmpeg library","scores":[.02]*12,"generator":"Google Veo"}
        self.assertEqual(dict(source_rows(r))["AI generator tag"],"Google Veo")
        self.assertEqual(dict(source_rows(r))["Editing or export app"],"Unknown")
        self.assertIn("cannot identify",source_note(r))
        self.assertIn("Conflicting",source_rows(dict(r,conflicting_tags=True))[0][1])

    def test_manifest_actions(self):
        m={"assertions":[{"label":"c2pa.actions.v2","data":{
            "softwareAgents":[{"name":"Google Veo"}],
            "actions":[{"action":"c2pa.created","softwareAgentIndex":0},
                       {"action":"c2pa.edited","softwareAgent":{"name":"CapCut 1.2"}},
                       {"action":"c2pa.edited","softwareAgent":"<a>Runway</a>"}]}}]}
        self.assertEqual(read_actions(m),[("Created","Google Veo"),("Edited","CapCut")])

    def test_missing_credentials(self):
        r,_=sample(make_clip(),"mp4")
        self.assertEqual(r['credential']['status'],"No embedded record found")

    def test_ensemble(self):
        r=dict(scores=[.1]*4,requested=4,width=320,height=480,whole=[[.01,.02,.97]]*4,advanced=True,audio=False)
        self.assertEqual(ensemble(r),"no_majority_flag")
        self.assertEqual(spoken_result(r),"clear")
        self.assertEqual(conclusion(r)[0],"Your video looks real")
        self.assertIn("Both checks",conclusion(r)[1])
        self.assertEqual(spoken_result(dict(r,scores=[.9]*4)),"inconclusive")
        self.assertEqual(ensemble(dict(r,scores=[.9]*4)),"inconclusive")
        self.assertEqual(ensemble(dict(r,whole=[])),"insufficient")
        self.assertEqual(ensemble(dict(r,scores=[.9,.9,.2,.1])),"inconclusive")
        r.update(scores=[.9]*4,whole=[[.9,.04,.06]]*4,style=[[.86,.04,.06,.02,.02]]*3)
        self.assertEqual(ensemble(r),"flag")
        self.assertEqual(spoken_result(r),"joint")
        self.assertEqual(conclusion(r)[0],"Your video looks AI-generated")
        self.assertIn("similarity only",family(r))
        self.assertIn("No audio track",dict(detail_rows(r)).values())

    def test_plain_results(self):
        r=dict(scores=[.01]*12,requested=12,width=640,height=360,times=list(range(12)))
        self.assertEqual(conclusion(r),("Your video looks real",
                         "We checked the centre of 12 frames and found no signs of AI generation. "
                         "The quick scan skips the edges of the picture and the sound."))
        self.assertEqual(spoken_result(r),"clear")
        self.assertEqual(spoken_result(dict(r,generator="Google Veo")),"inconclusive")
        fake=dict(r,scores=[.9]*12)
        self.assertEqual(conclusion(fake)[0],"Your video looks AI-generated")
        self.assertEqual(spoken_result(fake),"flagged")
        mixed=dict(r,scores=[.01]*11+[.8])
        self.assertIn("1 of 12",conclusion(mixed)[1])
        self.assertIn("00:11.0",conclusion(mixed)[1])
        self.assertEqual(spoken_result(mixed),"mixed")
        r.update(advanced=True,whole=[[.1,.1,.8]]*12,scores=mixed["scores"])
        self.assertEqual(spoken_result(r),"inconclusive")

    def test_additive(self):
        effect=[.01,.3,-.12,.04]
        r=fit(.4+MASKS@effect)
        np.testing.assert_allclose(r['shap'],effect,atol=1e-10)
        np.testing.assert_allclose(r['lime'],effect,atol=1e-4)
        self.assertLess(r['rmse'],1e-4)

    def test_explanation(self):
        img=Image.fromarray(np.random.default_rng(10).integers(0,255,(384,384,3),dtype=np.uint8))
        r=explain(img,lambda x:float(np.asarray(x).std()/255))
        self.assertAlmostEqual(sum(r['shap']),r['original']-r['blur'])
        self.assertEqual(overlay(img,r["lime"]).size,img.size)

    def test_no_voice_on_silence(self):
        import tempfile, av
        from checks import sound
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"silence.mp4"
            with av.open(str(path),"w") as mux:
                a=mux.add_stream("aac",rate=16000)
                a.cctx.layout="mono"
                for i in range(48):
                    f=av.AudioFrame.from_ndarray(np.zeros((1,1024),dtype=np.int16),format="s16",layout="mono")
                    f.sample_rate=16000
                    for pkt in a.encode(f):mux.mux(pkt)
                for pkt in a.encode():mux.mux(pkt)
            self.assertIsNone(sound(path)[0])
