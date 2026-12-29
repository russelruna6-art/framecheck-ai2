"""Independent pilot evaluation, labels used only after inference. See README."""
import json
import statistics
import sys
from pathlib import Path
from review import analyse, ensemble
from models import session


def evaluate(folder,output,part=0,total=1):
    import random,zipfile
    model=session()
    root=Path(folder)
    with zipfile.ZipFile(root/"videos.zip") as archive:
        for group in ["generated","faces"]:
            for label in ["real","fake"]:
                if group=="generated":
                    candidates=sorted(n for n in archive.namelist() if n.startswith(label+"_256/") and n.endswith(".mp4"))
                    keys=random.Random(42).sample(candidates,12)
                else:
                    keys=[f"{label}{j}.mp4" for j in range(12)]
                for j,key in enumerate(keys):
                    if j%total!=part:
                        continue
                    record=dict(group=group,label=label,index=j,decision="error")
                    try:
                        data=archive.read(key) if group=="generated" else (root/key).read_bytes()
                        r,_=analyse(data,"mp4",model)
                        record.update(decision=ensemble(r),n=len(r["scores"]),
                            primary=statistics.mean(r["scores"]),faces=r.get("face_count"),
                            second=len(r.get("whole",[])),style=len(r.get("style",[])))
                    except Exception as e:
                        record["error"]=type(e).__name__
                    print(json.dumps(record),file=output,flush=True)


if __name__=="__main__":
    evaluate(sys.argv[1],sys.stdout,*map(int,sys.argv[2:]))
