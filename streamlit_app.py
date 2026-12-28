"""Framecheck — Version 2, independent from the research demo."""
from pathlib import Path
import hashlib
import threading
import streamlit as st
from models import session
from review import TYPES, analyse, timestamp
from export import report

st.set_page_config(page_title="Framecheck · Video review",page_icon="🔎",layout="centered")
st.html("""<style>
[data-testid="stMainBlockContainer"] {max-width:940px;padding:3.7rem 1.4rem 3rem}
.stApp header {background:transparent}
.fc-nav {display:flex;align-items:center;justify-content:space-between;margin:0 0 14px;gap:12px}
.fc-title {font:800 23px/1.3 system-ui;letter-spacing:-1.1px;display:flex;gap:9px;align-items:center}
.fc-ver,.fc-tag {font:700 11px/1.4 ui-monospace,monospace;letter-spacing:1.4px}
.fc-ver {color:#126558;border:1px solid #b6d7ca;padding:6px 11px;border-radius:25px}
.fc-hero {position:relative;overflow:hidden;border-radius:20px;padding:34px;background:#103737;color:white}
.fc-hero .fc-head {font:650 clamp(28px,4.7vw,45px)/1.08 system-ui;letter-spacing:-1.8px;color:white;padding:12px 0}
.fc-hero p {font-size:16px;line-height:1.5;max-width:480px;width:70%;margin:0;color:#d6e9e5}
.fc-tag {color:#9eefbe}
.fc-art {position:absolute;right:3%;top:50%;transform:translateY(-50%);width:23%!important;max-height:92%;}
[data-testid="stVerticalBlockBorderWrapper"] {background:#fff}
[data-testid="stFileUploaderDropzone"] {padding:1.4rem;border-radius:14px;border:1px dashed #83af9e}
[data-testid="stMetricValue"] {font-size:23px}
.fc-note {color:#415c58;font-size:14px;line-height:1.6}
.stButton button,.stDownloadButton button {border-radius:11px;font-weight:650;min-height:44px}
@media(max-width:660px) {.fc-art{display:none}.fc-hero{padding:23px}.fc-hero p{width:100%}.fc-title{font-size:20px}.fc-ver{font-size:9px}}
</style>""")
st.html("""<div class="fc-nav"><div class="fc-title">
<img width="32" height="32" alt="" src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIGFyaWEtaGlkZGVuPSJ0cnVlIiB3aWR0aD0iMzIiIGhlaWdodD0iMzIiIHZpZXdCb3g9IjAgMCAzMiAzMiI+PHJlY3Qgd2lkdGg9IjMyIiBoZWlnaHQ9IjMyIiByeD0iOSIgZmlsbD0iIzA4NjY1OSIvPgo8cGF0aCBkPSJNNyAxM1Y4aDZNMTkgOGg2djVNNyAxOXY1aDZNMTkgMjRoNnYtNSIgc3Ryb2tlPSIjYzNmZmQ2IiBzdHJva2Utd2lkdGg9IjIuMiIgZmlsbD0ibm9uZSIvPgo8cGF0aCBkPSJNMTMgMTEgTDIxIDE2IEwxMyAyMVoiIGZpbGw9IndoaXRlIi8+PC9zdmc+">Framecheck</div><div class="fc-ver">V2 &nbsp; / &nbsp; EARLY ACCESS</div></div>
<div class="fc-hero"><div class="fc-tag">VISUAL SCREENING</div>
<div class="fc-head" role="heading" aria-level="1">Look closer at a video.</div><p>Check selected frames for signs of AI generation. See exactly which crops the model checked, with timestamps and a spoken summary.</p>
<img class="fc-art" alt="" src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIGNsYXNzPSJmYy1hcnQiIHZpZXdCb3g9IjAgMCAyMjAgMTkwIiBhcmlhLWhpZGRlbj0idHJ1ZSI+CjxkZWZzPjxwYXR0ZXJuIGlkPSJkb3RzIiB3aWR0aD0iMTIiIGhlaWdodD0iMTIiIHBhdHRlcm5Vbml0cz0idXNlclNwYWNlT25Vc2UiPjxjaXJjbGUgY3g9IjMiIGN5PSIzIiByPSIxIiBmaWxsPSIjNTY5NThhIi8+PC9wYXR0ZXJuPjwvZGVmcz4KPHJlY3Qgd2lkdGg9IjIyMCIgaGVpZ2h0PSIxOTAiIGZpbGw9InVybCgjZG90cykiLz4KPGcgZmlsbD0iIzE4NDg0NSIgc3Ryb2tlPSIjNmJhNDlhIiBzdHJva2Utd2lkdGg9IjEuNSI+CjxyZWN0IHg9IjcyIiB5PSIyNSIgd2lkdGg9IjEyNCIgaGVpZ2h0PSIxMDkiIHJ4PSIxMiIvPgo8cmVjdCB4PSI1NSIgeT0iNDAiIHdpZHRoPSIxMjQiIGhlaWdodD0iMTA5IiByeD0iMTIiLz4KPHJlY3QgeD0iMzgiIHk9IjU1IiB3aWR0aD0iMTI0IiBoZWlnaHQ9IjEwOSIgcng9IjEyIiBmaWxsPSIjMjI2NzViIiBzdHJva2U9IiM4ZmUyYmQiLz48L2c+CjxwYXRoIGQ9Ik01NCA4N1Y3Mkg3MCBNMTMwIDcySDE0NlY4NyBNNTQgMTMyVjE0N0g3MCBNMTMwIDE0N0gxNDZWMTMyIiBmaWxsPSJub25lIiBzdHJva2U9IiNjMWY2Y2MiIHN0cm9rZS13aWR0aD0iMyIvPgo8cGF0aCBkPSJNODYgODYgTDEyNSAxMTAgTDg2IDEzNFoiIGZpbGw9IiNjMWY2Y2MiLz48cGF0aCBkPSJNMTggMTExSDE4NSIgc3Ryb2tlPSIjNjZmMmFlIiBzdHJva2Utd2lkdGg9IjIiLz48L3N2Zz4="></div>""")

@st.cache_resource
def detector():
    return session()


@st.cache_resource
def gate():
    return threading.BoundedSemaphore(1)


speak = st.components.v2.component("framecheck_narration",
    html="""<button type="button">▶ &nbsp; Listen to explanation</button><span role="status"></span>""",
    css="""button{font:600 15px system-ui;border:0;border-radius:11px;background:#086659;color:white;cursor:pointer;padding:12px 18px;min-height:44px}
    button:hover{background:#08594e} span{font:14px system-ui;color:#385751;display:block;margin-top:4px}""",
    js="""export default function(component) {
        const root=component.parentElement, button=root.querySelector('button'), note=root.querySelector('span');
        const synth=window.speechSynthesis;
        let active=null;
        function stop(){
          if(active){active=null; synth.cancel();}
          button.textContent='▶  Listen to explanation';
        }
        button.onclick=()=>{
          if(active){stop();return;}
          const voices=synth ? synth.getVoices().filter(v=>v.localService && /^en([-_]|$)/i.test(v.lang)) : [];
          if(!voices.length){note.textContent='No on-device English voice available. Read the summary above or install an English system voice.';return;}
          note.textContent='';
          const u=new SpeechSynthesisUtterance(component.data);
          u.voice=voices.find(v=>v.lang==='en-GB')||voices[0];u.lang=u.voice.lang;u.rate=0.97;
          u.onend=()=>{if(active===u)stop();};
          u.onerror=()=>{if(active===u){stop();note.textContent='Voice unavailable on this device.';}};
          active=u;button.textContent='■  Stop reading';synth.speak(u);
        };
        if(synth)synth.getVoices();
        return ()=>{stop();button.onclick=null;};
    }""")

def clear():
    st.session_state.pop("review",None)


with st.container(border=True):
    st.subheader("Choose a video")
    st.caption("Up to 100 MB and 10 minutes  ·  No face required")
    st.html('<div class="fc-note">Your file goes to the server running this app. It uses temporary files and keeps results in this session. Use only clips you have permission to share.</div>')
    upload=st.file_uploader("Choose a video file",type=list(TYPES),max_upload_size=100,
        label_visibility="collapsed",on_change=clear,key="clip")
    if upload is not None:
        ext=Path(upload.name).suffix.lower().lstrip(".")
        if not st.session_state.get("review") and st.button("Analyse video",type="primary",width="stretch"):
            slot=gate()
            if not slot.acquire(blocking=False):
                st.warning("Another clip is being checked. Please try again shortly.")
            else:
                progress=st.progress(0,text="Preparing the model. The first run downloads verified weights.")
                try:
                    data=upload.getbuffer()
                    model=detector()
                    progress.progress(0,text="Reading sample frames…")
                    def update(p):
                        progress.progress(p,text=f"Screening frames · {p:.0%}")
                    r,frames=analyse(data,ext,model,update)
                    r["digest"]=hashlib.sha256(data).hexdigest()
                    st.session_state.review=(r,frames)
                    st.rerun()
                except ValueError as error:
                    safe=("Please ","No video","Use a clip","No readable","Unreadable","This file","Choose a supported",
                          "Reading timed","Could not read","The downloaded model","Unexpected model")
                    msg=str(error)
                    st.warning(msg if msg.startswith(safe) else "The screen could not finish. Please try a shorter MP4.")
                except Exception:
                    st.warning("Screening is unavailable. Check the model download and try again. No verdict was produced.")
                finally:
                    slot.release()
                    progress.empty()
        if st.session_state.get("review"):
            st.caption("Remove the file above to clear this review and start another.")

if upload is not None and "review" in st.session_state:
    r,frames=st.session_state.review
    with st.container(border=True):
        st.subheader(r["heading"])
        st.write(r["summary"])
        cols=st.columns(2)
        with cols[0]:
            speak(data=r["summary"],key="read_"+r["digest"])
        with cols[1]:
            st.download_button("Download PDF report",report(r),"framecheck-report.pdf","application/pdf",
                width="stretch",on_click="ignore")
        st.caption("Narration uses an English voice installed on your device. The audio track of the clip was not analysed.")
        st.divider()
        cols=st.columns(3)
        cols[0].metric("Duration",timestamp(r["duration"]))
        cols[1].metric("Frame size",f"{r['width']} × {r['height']}")
        cols[2].metric("Crops flagged",f"{sum(v>.5 for v in r['scores'])} / {len(frames)}")
        st.caption(f"Encoder tag · {r['encoder']}  /  Audio track · {'Present' if r['audio'] else 'Absent'}")
        st.caption("Encoder tags can be changed and may reflect a routine export. The editing app and generator remain unverified.")
    st.subheader("Sampled frames")
    st.write("These are the exact centre crops used for screening. A score above 0.50 flags a crop for review. Scores are not probabilities that the video is fake.")
    for start in range(0,len(frames),4):
        cols=st.columns(4)
        for i in range(start,min(len(frames),start+4)):
            with cols[i-start]:
                s=r["scores"][i]
                st.image(frames[i],width="stretch")
                st.markdown(f"**{timestamp(r['times'][i])}** · {s:.3f}")
                if s>.5:
                    st.badge("Review",color="orange")
    with st.expander("File fingerprint"):
        st.caption("SHA-256 identifies this exact file. It does not verify the events shown.")
        st.code(r["digest"],language=None)
with st.expander("What can this check tell me?",expanded=upload is None):
    st.write("The CommunityForensics image model checks up to 12 centre crops for visual patterns associated with AI generation. Results on social media videos have not been validated.")
    st.write("Short edits, faces at the edges and audio changes can escape this check. It cannot authenticate an event or verify its caption. Compare the clip with an original source before sharing.")
    st.markdown("[Read the model card](https://huggingface.co/buildborderless/CommunityForensics-DeepfakeDet-ViT)")

