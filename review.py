"""Screen a short video without using the file name or any label as a prediction."""
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from PIL import Image
from models import score

TYPES = ("mp4","mov","m4v","webm","mkv","avi")
LIMIT = 100 * 1024 * 1024


def sample(data, ext):
    if not data or len(data)>LIMIT or ext not in TYPES:
        raise ValueError("Choose a supported, nonempty video up to 100 MB.")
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


def source_line(result):
    if outcome(result) not in {"flagged","mixed"}:
        return None
    name = result.get("generator")
    if name:
        return f"Possible AI source · {name} (unverified file tag)"
    return "AI source · Unknown"


def conclusion(result):
    state = outcome(result)
    scores = result["scores"]
    count = sum(s > 0.5 for s in scores)
    n = len(scores)
    if state == "unclear":
        return "Limited evidence", "Try a longer or clearer clip."
    if state == "clear":
        return "The frames we checked look real", f"No AI signs flagged in {n} sampled areas. This check covers only part of the video."
    peak = max(range(n), key=scores.__getitem__)
    headline = ("The frames we checked look AI-generated" if state == "flagged"
                else "Parts of your video may be AI-generated")
    return headline, (f"{count} of {n} sampled areas flagged. Strongest signal at "
                      f"{timestamp(result['times'][peak])}. Compression can cause false alarms.")


def analyse(data, ext, model, progress=lambda x: None):
    result, crops = sample(data, ext)
    scores = []
    for i, crop in enumerate(crops):
        scores.append(score(model, crop))
        progress((i+1)/len(crops))
    result["scores"] = scores
    result["heading"], result["summary"] = conclusion(result)
    return result, crops
