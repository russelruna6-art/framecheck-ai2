"""Short-lived media worker. Reads a single local file and writes bounded crops."""
import json
import re
from pathlib import Path
import sys


def encoder_hint(tags):
    # Never reflect arbitrary metadata in the UI, speech or PDF.
    raw = " ".join(str(tags.get(k,""))[:250] for k in ("encoder","software","com.apple.quicktime.software")).lower()
    for label in ("CapCut","Adobe Premiere","DaVinci Resolve","Final Cut Pro","HandBrake","iMovie","Lavf"):
        if label.lower() in raw:
            return label if label != "Lavf" else "FFmpeg library"
    return "Unknown"


# Only accept a specific generator in a structured field, never a filename,
# title, caption, URL, uploader description or a general-purpose editor.
_GENERATORS = {
    "openai sora": "OpenAI Sora", "sora": "OpenAI Sora",
    "google veo": "Google Veo", "veo": "Google Veo",
    "runway": "Runway", "runwayml": "Runway", "runway gen": "Runway",
    "kling": "Kling AI", "kling ai": "Kling AI", "pika": "Pika",
    "pika labs": "Pika", "luma dream machine": "Luma Dream Machine",
    "adobe firefly": "Adobe Firefly", "heygen": "HeyGen", "synthesia": "Synthesia",
}
_FIELDS = {"generator", "ai_generator", "generated_by", "generation_model",
           "ai_model", "software", "encoder", "com.apple.quicktime.software"}


def generator_hint(*groups):
    found = set()
    for tags in groups:
        for key, value in tags.items():
            if str(key).strip().lower() not in _FIELDS or len(str(value)) > 80:
                continue
            name = " ".join(str(value).casefold().split())
            # Allow a version after an exact name, e.g. "Google Veo 3.1".
            base = re.sub(r"[ -]v?[0-9]{1,3}(?:[.][0-9]{1,3}){0,3}$", "", name)
            if base in _GENERATORS:
                found.add(_GENERATORS[base])
    return next(iter(found)) if len(found)==1 else None


def inspect_video(path):
    import av
    from PIL import Image
    allowed = {".mp4":"mov", ".mov":"mov", ".m4v":"mov", ".webm":"matroska",
               ".mkv":"matroska", ".avi":"avi"}
    with path.open("rb") as src, av.open(src, format=allowed[path.suffix],
            options={"protocol_whitelist":"pipe", "enable_drefs":"0", "use_absolute_path":"0",
                     "max_streams":"16","max_pixels":"9000000"}) as video:
        stream = next((s for s in video.streams.video if not s.disposition & s.disposition.attached_pic), None)
        if stream is None:
            raise ValueError("No video track found. Try exporting a video as MP4.")
        codec = stream.cctx
        codec.thread_count = 2
        if codec.name not in {"h264","hevc","vp8","vp9","av1","libdav1d","mpeg4","mjpeg","prores","mpeg2video"}:
            raise ValueError("Please convert this clip to an H.264 MP4 and try again.")
        width, height = codec.width, codec.height
        if min(width,height)<16 or width*height > 9_000_000 or max(width,height)>4096:
            raise ValueError("Please export the clip at 1080p or below and try again.")
        dur = float(stream.duration*stream.time_base) if stream.duration else (video.duration or 0)/av.time_base
        if not 0 < dur <= 600:
            raise ValueError("Use a clip with a readable duration of up to 10 minutes.")
        start = stream.start_time or 0
        n = min(12, stream.frames or 12)
        times = []
        sequence = video.decode(stream) if dur <= 30 else None
        for i in range(n):
            target = (i + .5) * dur / n
            tick = start + int(target / stream.time_base)
            try:
                if sequence is None:
                    video.seek(tick, stream=stream, backward=True)
                frame = None
                for j, pic in enumerate(sequence if sequence is not None else video.decode(stream)):
                    if j >= 600 and sequence is None:
                        break
                    if pic.pts is None:
                        continue
                    frame = pic
                    if pic.pts >= tick:
                        break
                if frame is None:
                    continue
                actual = float((frame.pts-start)*stream.time_base)
                if abs(actual-target)>max(0.5,dur/n/2) or actual < 0 or actual > dur + .05 or (times and actual <= times[-1]):
                    continue
                if frame.width*frame.height > 9_000_000 or min(frame.width,frame.height)<16:
                    continue
                img = frame.to_image()
                if frame.rotation in (-90,90,180,-180,270):
                    img = img.rotate(frame.rotation, expand=True)
                w,h = img.size
                if max(w,h)>6*min(w,h):
                    continue
                img = img.resize((440*w//min(w,h),440*h//min(w,h)),Image.Resampling.BICUBIC)
                x,y = (img.width-384)//2, (img.height-384)//2
                crop = img.crop((x,y,x+384,y+384))
                crop.save(path.parent/f"{len(times)}.png", compress_level=1)
                times.append(actual)
            except av.error.FFmpegError:
                continue
        if not times:
            raise ValueError("No readable frames. Try a standard H.264 MP4 export.")
        return dict(duration=dur, width=width, height=height, times=times,
                    audio=bool(video.streams.audio), requested=n, codec=codec.name,
                    encoder=encoder_hint(video.metadata),
                    generator=generator_hint(video.metadata, stream.metadata))


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (1_900_000_000, 1_900_000_000))
        resource.setrlimit(resource.RLIMIT_CPU, (50, 55))
    try:
        data = inspect_video(Path(sys.argv[1]))
    except ValueError as e:
        data = {"error": str(e) if type(e) is ValueError and str(e).startswith(
            ("No video","Please","Use a clip","No readable")) else "Unreadable video. Try an H.264 MP4."}
    except Exception:
        data = {"error":"Could not read this file. Check the format or try a shorter H.264 MP4."}
    print(json.dumps(data))
