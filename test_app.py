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
from extract import encoder_hint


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
