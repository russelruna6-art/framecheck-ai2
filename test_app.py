"""Smoke tests using generated colour bars, never user footage."""
import hashlib
from pathlib import Path
import tempfile
import unittest

import av
import numpy as np
from streamlit.testing.v1 import AppTest
from review import sample, timestamp, conclusion
from export import report
from models import session, score
from extract import encoder_hint, generator_hint
from review import outcome, source_line


def make_clip(n=24, container="mp4"):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/("sample."+container)
        with av.open(str(path),mode="w") as mux:
            video=mux.add_stream("mpeg4",rate=12)
            video.cctx.width=432
            video.cctx.height=256
            video.cctx.pix_fmt="yuv420p"
            for i in range(n):
                rgb=np.zeros((256,432,3),dtype=np.uint8)
                rgb[:, :144,0]=220
                rgb[:,144:288,1]=180
                rgb[:,288:,2]=210
                rgb[i%224:i%224+32,:,:]=255
                frame=av.VideoFrame.from_ndarray(rgb,format="rgb24")
                for packet in video.encode(frame):
                    mux.mux(packet)
            for packet in video.encode():
                mux.mux(packet)
        return path.read_bytes()


class TestReview(unittest.TestCase):
    def test_broken(self):
        for data,ext in [(b"","mp4"),(b"broken","mp4"),(b"0","zip")]:
            with self.assertRaises(ValueError):
                sample(data,ext)

    def test_short(self):
        r,crops=sample(make_clip(1),"mp4")
        self.assertEqual(len(crops),1)
        self.assertEqual(conclusion(dict(r,scores=[.99]))[0],"Limited evidence")

    def test_longer(self):
        r,crops=sample(make_clip(380,"avi"),"avi")
        self.assertEqual(len(crops),12)
        self.assertEqual(r["times"],sorted(set(r["times"])))
        self.assertEqual(crops[0].size,(384,384))
        self.assertFalse(r["audio"])
        r["scores"]=[.25,.9]+[.5]*10
        r["heading"],r["summary"]=conclusion(r)
        self.assertIn("1 of 12",r["summary"])
        r["digest"]="a"*64
        self.assertTrue(report(r).startswith(b"%PDF-"))

    def test_meta(self):
        self.assertEqual(timestamp(59.97),"01:00.0")
        self.assertEqual(encoder_hint({"encoder":"<script>"}),"Unknown")
        self.assertEqual(encoder_hint({"software":"CapCut 1"}),"CapCut")

    def test_spoken_outcomes(self):
        for scores,state in [([0.5]*12,"clear"),([0.7]*12,"flagged"),
                             ([0.8]+[0.2]*11,"mixed"),([.95]*3,"unclear")]:
            r=dict(scores=scores,requested=12,width=480,height=854,times=list(range(len(scores))))
            self.assertEqual(outcome(r),state)
            self.assertTrue((Path(__file__).parent/"voice"/(state+".mp3")).stat().st_size>5000)
            if state in ("mixed","flagged"):
                self.assertEqual(source_line(r),"AI source · Unknown")
                self.assertIn("unverified",source_line(dict(r,generator="Google Veo")))
            else:
                self.assertIsNone(source_line(dict(r,generator="Google Veo")))

    def test_source_tag(self):
        self.assertEqual(generator_hint({"software":"OpenAI Sora 2"}),"OpenAI Sora")
        self.assertEqual(generator_hint({},{"GENERATOR":"Google Veo 3.1"}),"Google Veo")
        self.assertIsNone(generator_hint({"encoder":"Lavf59","title":"Google Veo","comment":"OpenAI Sora"}))
        self.assertIsNone(generator_hint({"software":"CapCut 2","generator":"Sora<script>"}))
        self.assertIsNone(generator_hint({"generator":"Kling AI"},{"generator":"Pika"}))

    def test_container_tags(self):
        import io
        original=make_clip()
        out=io.BytesIO()
        with av.open(io.BytesIO(original)) as src, av.open(out,"w",format="mp4",options={"movflags":"use_metadata_tags"}) as dst:
            dst.metadata["generator"]="Google Veo 3.1"
            track=dst.add_stream_from_template(src.streams.video[0])
            for packet in src.demux(video=0):
                if packet.dts is not None:
                    packet.stream=track
                    dst.mux(packet)
        r,_=sample(out.getvalue(),"mp4")
        self.assertEqual(r["generator"],"Google Veo")

    def test_score(self):
        from PIL import Image
        x=np.random.default_rng(42).integers(0,256,(384,384,3),dtype=np.uint8)
        s=score(session(),Image.fromarray(x))
        self.assertTrue(0<=s<=1)

    def test_interface(self):
        app=AppTest.from_file(str(Path(__file__).with_name("streamlit_app.py")), default_timeout=120).run()
        self.assertFalse(app.exception)
        clip=make_clip()
        app.get("file_uploader")[0].upload("sample.mp4",clip,"video/mp4").run()
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["review"][0]["digest"],hashlib.sha256(clip).hexdigest())
        self.assertEqual(len(app.get("download_button")),1)
        app.get("file_uploader")[0].upload("bad.mp4",b"invalid","video/mp4").run()
        self.assertNotIn("review",app.session_state)
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.warning)


if __name__=="__main__":
    unittest.main()
