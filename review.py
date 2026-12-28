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


def conclusion(result):
    scores = result["scores"]
    count = sum(s > 0.5 for s in scores)
    n = len(scores)
    peak = max(range(n), key=scores.__getitem__)
    if n < 4 or n < 0.75*result["requested"] or min(result["width"],result["height"])<224:
        return "Limited evidence", ("The clip has too few usable samples or too little detail for a reliable screen. "
                                    "Please check a clearer or longer original.")
    if count:
        headline = "Frames to review"
        message = (f"The image model flagged {count} of {n} sampled centre crops. "
                   f"The strongest signal was at {result['times'][peak]:.1f} seconds. "
                   "Compression and visual effects can also trigger this detector. "
                   "These flags alone cannot confirm AI editing.")
    else:
        headline = "No sampled frames flagged"
        message = (f"None of the {n} sampled centre crops crossed the image model's alert threshold. "
                   "Edits between samples or outside the crop may be missed. "
                   "This does not establish that the video is authentic.")
    return headline, message


def analyse(data, ext, model, progress=lambda x: None):
    result, crops = sample(data, ext)
    scores = []
    for i, crop in enumerate(crops):
        scores.append(score(model, crop))
        progress((i+1)/len(crops))
    result["scores"] = scores
    result["heading"], result["summary"] = conclusion(result)
    return result, crops
