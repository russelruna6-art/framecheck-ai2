"""Screen a video without using the file name or any label as a prediction."""
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from PIL import Image
from models import score, asset
from upload_limits import validate_size

TYPES = ("mp4","mov","m4v","webm","mkv","avi")


def extra(path,env,*args,timeout):
    try:
        proc=subprocess.run([sys.executable,str(Path(__file__).with_name("checks.py")),str(path),*args],
            cwd=path.parent,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=timeout,env=env,check=True)
        return json.loads(proc.stdout)
    except (OSError,subprocess.SubprocessError,ValueError):
        return {}


def sample(data, ext, advanced=False, progress=lambda x:None):
    if ext not in TYPES:
        raise ValueError("Choose a supported video format.")
    validate_size(len(data) if data is not None else 0)
    env = {k:os.environ[k] for k in ("PATH","SYSTEMROOT","WINDIR","TEMP","TMP","LANG","LD_LIBRARY_PATH") if k in os.environ}
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    with tempfile.TemporaryDirectory(prefix="framecheck-") as folder:
        path = Path(folder)/("clip."+ext)
        path.write_bytes(data)
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).with_name("extract.py")), str(path)],
                cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=65, env=env)
            if proc.returncode:
                raise ValueError("This file exceeded the decoder limits. Try a shorter, lower resolution clip.")
            result = json.loads(proc.stdout)
        except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            raise ValueError("Reading timed out. Try a shorter, lower resolution clip.") from exc
        if "error" in result:
            raise ValueError(result["error"])
        result["credential"]=extra(path,env,"credentials",timeout=12)
        result["advanced"]=advanced
        if advanced:
            assets={}
            checks=["face","second","origin"]+(["aasist"] if result["audio"] else [])
            for j,kind in enumerate(checks):
                progress(.20*(j+1)/len(checks))
                try:
                    assets[kind]=str(asset(kind+".onnx").resolve())
                except Exception:
                    continue
            progress(.25)
            result.update(extra(path,env,str(len(result["times"])),json.dumps(assets),timeout=56))
        crops = []
        for i in range(len(result["times"])):
            with Image.open(Path(folder)/f"{i}.png") as im:
                crops.append(im.copy())
        return result, crops


def timestamp(t):
    tenths = int(round(t*10))
    return f"{tenths//600:02}:{tenths//10%60:02}.{tenths%10}"


def outcome(result):
    scores = result["scores"]
    n = len(scores)
    if n < 4 or n < 0.75*result["requested"] or min(result["width"],result["height"]) < 224:
        return "unclear"
    count = sum(s > 0.5 for s in scores)
    if count == 0:
        return "clear"
    return "flagged" if count == n else "mixed"


def verdict(result):
    """One source of truth for the screen, spoken result and PDF."""
    state = outcome(result)
    scores = result["scores"]
    n = len(scores)
    count = sum(s > 0.5 for s in scores)
    if state == "unclear":
        reason = ("The video resolution is too low." if min(result["width"], result["height"]) < 224
                  else "We could not check enough frames.")
        return "We can’t tell from this video", reason + " Try a longer or clearer clip.", "unclear"

    full = 0
    if result.get("advanced"):
        comparison = ensemble(result)
        if comparison == "insufficient":
            return ("We can’t tell from this video",
                    "The second check could not finish. Try the quick scan.", "inconclusive")
        full = sum(max(a, d) > real for a, d, real in result["whole"])
        counts = (f"The first check found signs of AI generation in {count} of {n} frame centres. "
                  f"The second found signs in {full} of {n} full frames.")
        if comparison == "inconclusive":
            return "We can’t tell if it’s real or AI-generated", counts, "inconclusive"
        if comparison == "flag":
            return "Your video looks AI-generated", counts, "joint"
        if count or full:
            return "We can’t tell if it’s real or AI-generated", counts, "inconclusive"

    if state == "clear":
        from provenance import GENERATORS
        tools = result.get("credential", {}).get("actions", [])
        if (result.get("generator") or result.get("conflicting_tags")
                or any(role=="Created" and tool in GENERATORS.values() for role,tool in tools)):
            return ("We can’t tell if it’s real or AI-generated",
                    "The frames look real, but the file mentions an AI generator. See the file history below.",
                    "inconclusive")
        if result.get("advanced"):
            reason = (f"Both checks found no signs of AI generation in the {n} frames we sampled. "
                      "This result only covers the pictures, not the sound.")
        else:
            reason = (f"We checked the centre of {n} frames and found no signs of AI generation. "
                      "The quick scan skips the edges of the picture and the sound.")
        return "Your video looks real", reason, "clear"

    peak = max(range(n), key=scores.__getitem__)
    when = timestamp(result["times"][peak])
    if state == "flagged":
        return ("Your video looks AI-generated",
                f"We found signs of AI generation in the centre of all {n} frames we checked. "
                f"The strongest sign appeared at {when}.", "flagged")
    return ("Parts of your video may be AI-generated",
            f"We found signs of AI generation in {count} of {n} frames. "
            f"The strongest sign appeared at {when}.", "mixed")


def conclusion(result):
    return verdict(result)[:2]


def analyse(data, ext, model, progress=lambda x: None, advanced=True):
    result, crops = sample(data, ext, advanced, progress)
    scores = []
    for i, crop in enumerate(crops):
        scores.append(score(model, crop))
        progress(.4+.6*(i+1)/len(crops))
    result["scores"] = scores
    result["heading"], result["summary"] = conclusion(result)
    return result, crops


def ensemble(r):
    """Strict majority within each view. Require both views for a joint signal."""
    if outcome(r)=="unclear" or len(r.get("whole",[]))!=len(r["scores"]):
        return "insufficient"
    n=len(r["scores"])
    primary=sum(v>.5 for v in r["scores"])
    secondary=sum(max(a,d)>real for a,d,real in r["whole"])
    if min(primary,secondary)>n/2:
        return "flag"
    if max(primary,secondary)<n/2:
        return "no_majority_flag"
    return "inconclusive"


def joint_text(r):
    if not r.get("advanced"):
        return "Quick scan selected"
    return {
        "insufficient":"Too little evidence for comparison",
        "flag":"Both views flag a majority of frames",
        "no_majority_flag":"Neither view flags a majority of frames",
        "inconclusive":"No agreement between the two views"
    }[ensemble(r)]


def family(r):
    values=r.get("style",[])
    if not values:
        return "Unavailable"
    if ensemble(r)!="flag" or len(values)<3:
        return "Insufficient evidence"
    for i,label in enumerate(["Stable Diffusion","Midjourney","DALL-E"]):
        if sum(v[i]>.80 for v in values)>=.75*len(values):
            return label+" similarity only"
    return "No consistent match"


def detail_rows(r):
    if not r.get("advanced"):
        return []
    n=len(r["scores"])
    entries=[]
    whole=r.get("whole",[])
    if whole:
        flags=sum(max(a,d)>real for a,d,real in whole)
        entries.append(("Full frames",f"{flags} of {n} favoured an AI or deepfake label"))
    else:
        entries.append(("Full frames","Model unavailable"))
    faces=r.get("faces",[])
    if faces:
        text=f"{sum(v>.5 for _,v in faces)} of {len(faces)} face crops above 0.50"
    elif r.get("face_count")==0:
        text="No usable face in the sampled frames"
    else:
        text="Face check unavailable"
    entries.append(("Face manipulation",text))
    if r["audio"]:
        note=r.get("audio_note","Speech check unavailable")
        if "speech" in r:
            lo,hi=r["audio_span"]
            tag="Review" if r['speech']>.5 else "Below threshold"
            note=f"{tag} ({r['speech']:.3f}) from {lo:.1f} to {hi:.1f} s"
        entries.append(("Speech spoofing",note))
        entries.append(("Mouth and audio timing",r.get("timing","Insufficient data")))
    else:
        entries.append(("Speech and timing","No audio track"))
    entries.append(("Image style estimate",family(r)))
    return entries

def spoken_result(r):
    return verdict(r)[2]
