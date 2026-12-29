"""Extra checks in a short-lived worker. Input media and inference stay local."""
from pathlib import Path
import sys
import json
import numpy as np


def runtime(path):
    import onnxruntime as ort
    ort.disable_telemetry_events()
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=2
    opt.inter_op_num_threads=1
    opt.enable_cpu_mem_arena=True
    opt.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(path,sess_options=opt,providers=["CPUExecutionProvider"])


def classify(net,x,n):
    y=net.run(None,{net.get_inputs()[0].name:x})[0].reshape(-1)
    if y.size!=n or not np.isfinite(y).all():
        raise ValueError("Unexpected model output")
    e=np.exp(y-y.max())
    return (e/e.sum()).tolist()


def pixels(img):
    from PIL import Image
    x=np.asarray(img.resize((224,224),Image.Resampling.BILINEAR),dtype=np.float32)
    return (x.transpose(2,0,1)[None]/127.5-1).copy()


def faces(net,img):
    import cv2
    small=cv2.cvtColor(np.asarray(img),cv2.COLOR_RGB2BGR)
    h,w=small.shape[:2]
    net.setInputSize((w,h))
    _,boxes=net.detect(small)
    if boxes is None:
        return []
    return sorted([b for b in boxes if min(b[2:4])>=56],key=lambda b:-b[2]*b[3])


def face_patch(img,b):
    x,y,w,h=map(float,b[:4])
    side=1.3*max(w,h)
    x,y=x+w/2,y+h/2
    return img.crop((max(0,int(x-side/2)),max(0,int(y-side/2)),
                     min(img.width,int(x+side/2)),min(img.height,int(y+side/2))))


def opened(path):
    import av
    fmt={".mp4":"mov",".mov":"mov",".m4v":"mov",".avi":"avi",".webm":"matroska",".mkv":"matroska"}
    return av.open(str(path),format=fmt[path.suffix],options={
        "protocol_whitelist":"file","enable_drefs":"0","use_absolute_path":"0",
        "max_streams":"16","max_pixels":"9000000"})


def sound(path):
    import av
    import webrtcvad
    with opened(path) as c:
        if not c.streams.audio:
            return None,"No audio track"
        a=c.streams.audio[0]
        if a.cctx.name not in {"aac","mp3","mp3float","opus","vorbis","pcm_s16le","pcm_s24le","flac","ac3","alac"}:
            return None,"Audio format not supported"
        a.cctx.thread_count=1
        convert=av.AudioResampler(format="s16",layout="mono",rate=16000)
        pcm=np.zeros(64000,dtype=np.int16)
        present=np.zeros(len(pcm),dtype=bool)
        for index,raw in enumerate(c.decode(a)):
            if index>1000:
                break
            for frame in convert.resample(raw):
                if frame.pts is None:
                    continue
                k=round((float(frame.pts*frame.time_base)-(c.start_time or 0)/av.time_base)*16000)
                if k>=len(pcm):
                    break
                v=frame.to_ndarray().reshape(-1)
                lo,hi=max(k,0),min(len(pcm),k+v.size)
                if hi>lo:
                    pcm[lo:hi]=v[lo-k:hi-k]
                    present[lo:hi]=True
            if present.all() or (raw.time is not None and raw.time-(c.start_time or 0)/av.time_base>4.1):
                break
    if not present.any():
        return None,"No readable audio at the start"
    lo,hi=np.flatnonzero(present)[[0,-1]]
    if hi-lo<32000 or present.mean()<.5 or present[lo:hi].mean()<.96:
        return None,"Too little continuous audio"
    vad=webrtcvad.Vad(2)
    speech=sum(vad.is_speech(v.tobytes(),16000) for v in pcm.reshape(-1,320))
    if speech<65 or pcm.astype(np.float32).std()<45:
        return None,"Too little clear speech at the start"
    return (pcm.astype(np.float32),int(lo),int(hi)+1),"Speech detected"


def lip_timing(path,net,pcm):
    """Relative motion vs speech energy, descriptive only. Never a fake/real vote."""
    import av
    import cv2
    t=[]; movement=[]; last=None; anchor=None
    with opened(path) as c:
        stream=next(s for s in c.streams.video if not s.disposition & s.disposition.attached_pic)
        stream.cctx.thread_count=2
        for j,f in enumerate(c.decode(stream)):
            if j>500 or f.time is None:
                break
            ts=f.time-(c.start_time or 0)/av.time_base
            if ts>4:
                break
            if ts<0 or (t and ts-t[-1]<.055):
                continue
            img=f.to_image()
            if f.rotation:
                img=img.rotate(f.rotation,expand=True)
            img.thumbnail((480,480))
            found=faces(net,img)
            if len(found)>1:
                return "Multiple faces at the start"
            if not found:
                continue
            b=found[0]
            x,y=(b[10:12]+b[12:14])/2
            side=b[2]
            if anchor is not None and (np.linalg.norm(np.array([x,y])-anchor)>side*.38 or ts-t[-1]>.23):
                return "Face tracking interrupted"
            anchor=np.array([x,y])
            roi=img.crop((int(x-side*.27),int(y-side*.14),int(x+side*.27),int(y+side*.14)))
            gray=np.asarray(roi.convert('L').resize((48,24)),dtype=np.float32)
            if last is not None:
                movement.append(float(cv2.absdiff(gray,last).mean()))
            t.append(ts);last=gray
    if len(t)<27 or t[-1]-t[0]<2.4 or np.std(movement)<1:
        return "Too little visible mouth movement"
    centres=(np.array(t[1:])+t[:-1])/2
    grid=np.arange(centres[0],centres[-1],.08)
    motion=np.interp(grid,centres,movement)
    audio=np.log1p(np.sqrt((pcm.reshape(-1,1280)**2).mean(1)))
    energy=np.interp(grid,np.arange(len(audio))*.08+.04,audio)
    if min(np.std(energy),np.std(motion))<.05:
        return "Too little variation to compare"
    corr=[np.corrcoef(motion[5:-5],energy[5+i:len(grid)-5+i])[0,1] for i in range(-5,6)]
    if not np.isfinite(corr).all() or max(corr)<.55 or np.argmax(corr) in (0,10):
        return "Timing inconclusive"
    delta=(int(np.argmax(corr))-5)*80
    if abs(delta)<=80:
        return "Strongest match within 80 ms"
    return f"Audio energy peaks about {abs(delta)} ms "+("later" if delta>0 else "earlier")


def additional(path,n,assets,result):
    from PIL import Image
    import cv2
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    wide=[Image.open(path.parent/f"wide{i}.png").convert("RGB") for i in range(n)]
    detector=None
    try:
        detector=cv2.FaceDetectorYN.create(assets["face"],"",(320,320),.85,.3,100)
        patches=[]
        for i,img in enumerate(wide):
            found=faces(detector,img)
            if found:
                patches.append((i,face_patch(img,found[0])))
        result["face_count"]=len(patches)
    except Exception:
        patches=[]
    try:
        net=runtime(assets["second"])
        result["whole"]=[classify(net,pixels(im),3) for im in wide]
        result["faces"]=[(i,classify(net,pixels(im),3)[1]) for i,im in patches]
        del net
    except Exception:
        result["visual_issue"]=True
    if "origin" in assets:
        try:
            net=runtime(assets["origin"])
            result["style"]=[classify(net,pixels(im),5) for im in wide[::2]]
            del net
        except Exception:
            result["style_issue"]=True
    try:
        pair,result["audio_note"]=sound(path)
        if pair is None:
            return
        pcm,lo,hi=pair
        x=pcm[lo:hi]
        if "aasist" in assets:
            net=runtime(assets["aasist"])
            result["speech"]=classify(net,np.resize(x/32768.0,(1,64600)),2)[0]
            result["audio_span"]=[lo/16000,hi/16000]
            del net
        else:
            result["audio_note"]="Speech model unavailable"
    except Exception:
        result["audio_note"]="Speech check unavailable"
        return
    if detector is not None:
        try:
            result["timing"]=lip_timing(path,detector,pcm)
        except Exception:
            result["timing"]="Timing unavailable"


if __name__=="__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(2_400_000_000,2_400_000_000))
        resource.setrlimit(resource.RLIMIT_CPU,(48,52))
    path=Path(sys.argv[1])
    if sys.argv[2]=="credentials":
        from provenance import credentials
        print(json.dumps(credentials(path)))
    else:
        result={}
        try:
            additional(path,int(sys.argv[2]),json.loads(sys.argv[3]),result)
        except Exception:
            result["check_issue"]=True
        print(json.dumps(result,allow_nan=False))
