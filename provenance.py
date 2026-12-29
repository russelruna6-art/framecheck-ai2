"""Identify disclosed tools, keeping file tags and signed actions separate."""
import re

EDITORS = {
    "capcut":"CapCut", "capcut desktop":"CapCut", "adobe premiere":"Adobe Premiere",
    "adobe premiere pro":"Adobe Premiere Pro", "adobe after effects":"Adobe After Effects",
    "adobe media encoder":"Adobe Media Encoder", "davinci resolve":"DaVinci Resolve",
    "blackmagic design davinci resolve":"DaVinci Resolve", "final cut pro":"Final Cut Pro",
    "handbrake":"HandBrake", "imovie":"iMovie", "inshot":"InShot", "canva":"Canva",
    "kinemaster":"KineMaster", "filmora":"Filmora", "wondershare filmora":"Wondershare Filmora",
    "clipchamp":"Clipchamp", "microsoft clipchamp":"Microsoft Clipchamp", "vn video editor":"VN Video Editor",
    "adobe express":"Adobe Express", "veed.io":"VEED", "davinci resolve studio":"DaVinci Resolve Studio",
}
GENERATORS = {
    "openai sora":"OpenAI Sora", "sora":"OpenAI Sora", "sora by openai":"OpenAI Sora",
    "google veo":"Google Veo", "veo":"Google Veo", "runway":"Runway", "runwayml":"Runway",
    "runway gen":"Runway", "kling":"Kling AI", "kling ai":"Kling AI", "pika":"Pika",
    "pika labs":"Pika", "luma dream machine":"Luma Dream Machine", "adobe firefly":"Adobe Firefly",
    "heygen":"HeyGen", "synthesia":"Synthesia", "midjourney":"Midjourney",
    "stable diffusion":"Stable Diffusion", "dall-e":"DALL-E", "dall·e":"DALL-E",
    "hailuo ai":"Hailuo AI", "seedance":"Seedance", "bytedance seedance":"Seedance",
}
SOFTWARE = {"software","encoder","com.apple.quicktime.software","writing_application","writing_app",
            "encoding_tool","encoded_library_name","©too"}
FIELDS = SOFTWARE | {"generator","ai_generator","generated_by","generation_model","ai_model"}


def normal(value):
    name = " ".join(str(value).casefold().split())
    return re.sub(r"[ -]v?[0-9]{1,4}(?:[.][0-9]{1,4}){0,4}$", "", name) if len(name)<=90 else ""


def names(groups, fields, mapping):
    return sorted({mapping[normal(v)] for g in groups for k,v in g.items()
                   if str(k).strip().casefold() in fields and normal(v) in mapping})


def generator_hint(*groups):
    found=names(groups,FIELDS,GENERATORS)
    return found[0] if len(found)==1 else None


def encoder_hint(*groups):
    found=names(groups,SOFTWARE,EDITORS)
    if found:
        return ", ".join(found[:3])
    if any(re.fullmatch(r"(?:lavf|lavc|ffmpeg)[\d. -]*(?:\s+(?:lib)?[a-z0-9_]+)?",str(v).casefold())
           for g in groups for k,v in g.items() if str(k).casefold() in SOFTWARE):
        return "FFmpeg library"
    return "Unknown"


def read_actions(manifest):
    tools=[]
    for assertion in manifest.get("assertions",[]):
        if not re.fullmatch(r"c2pa\.actions(?:\.v\d+)?", assertion.get("label","")):
            continue
        data=assertion.get("data",{})
        for step in data.get("actions",[]):
            role={"c2pa.created":"Created","c2pa.edited":"Edited","c2pa.transcoded":"Transcoded",
                  "c2pa.repackaged":"Repackaged","c2pa.opened":"Opened"}.get(step.get("action"))
            agent=step.get("softwareAgent")
            idx=step.get("softwareAgentIndex")
            agents=data.get("softwareAgents",[])
            if type(idx) is int and 0<=idx<len(agents):
                agent=agents[idx]
            key=normal(agent.get("name","") if isinstance(agent,dict) else agent)
            product=GENERATORS.get(key) or EDITORS.get(key)
            if role and product and (role,product) not in tools:
                tools.append((role,product))
    return tools[:5]


def credentials(path):
    if path.suffix not in (".mp4",".mov",".m4v",".avi"):
        return {"status":"Format not supported"}
    import c2pa
    try:
        cfg={"verify":{"verify_after_reading":True,"verify_trust":True,"verify_timestamp_trust":True,
                       "remote_manifest_fetch":False,"ocsp_fetch":False}}
        with c2pa.Context.from_dict(cfg) as ctx, c2pa.Reader(path,context=ctx) as reader:
            state=reader.get_validation_state()
            if state not in ("Valid","Trusted"):
                return {"status":"Could not validate"}
            status="Trusted signature" if state=="Trusted" else "Signature valid, signer trust unconfirmed"
            return {"status":status,"actions":read_actions(reader.get_active_manifest() or {})}
    except c2pa.C2paError.ManifestNotFound:
        return {"status":"No embedded record found"}
    except c2pa.C2paError.RemoteManifest:
        return {"status":"External record not fetched"}
    except Exception:
        return {"status":"Could not validate"}


def source_rows(r):
    c=r.get("credential",{})
    enc=r.get("encoder","Unknown")
    editor=enc if enc!="FFmpeg library" else "Unknown"
    if r.get("conflicting_tags"):
        generator="Conflicting file tags"
    else:
        generator=r.get("generator") or "Unknown"
    rows=[("AI generator tag",generator),("Editing or export app",editor),
          ("Content Credentials",c.get("status","Check unavailable"))]
    for action,name in c.get("actions",[]):
        rows.append((action+" with",name))
    return rows


def source_note(r):
    if r.get("encoder")=="FFmpeg library":
        return "Many apps use FFmpeg to save videos. This tag cannot identify the app or website."
    if r.get("encoder")=="Unknown" and not r.get("generator"):
        return "No recognised app tag. Try the original file, since sharing or exporting can remove tags."
    return "File tags can be changed. An export app may only have saved the file."
