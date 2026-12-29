import io
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas
from models import VISION_REV
from review import timestamp, detail_rows, joint_text
from provenance import source_rows,source_note


def report(r,info=None):
    output = io.BytesIO()
    page = Canvas(output, pagesize=A4)
    page.setTitle("Framecheck | Visual screening report")

    def line(y, text, size=11, color="#143535", bold=False, x=43):
        page.setFont("Helvetica-Bold" if bold else "Helvetica",size)
        page.setFillColor(color)
        page.drawString(x,y,text)

    def paragraph(y, text):
        for s in simpleSplit(text,"Helvetica",11,504):
            line(y,s)
            y-=15
        return y

    line(786, "FRAMECHECK    /    02      +      VISUAL SCREENING",10,"#086659",True)
    line(742,r["heading"],21,bold=True)
    paragraph(713,r["summary"])
    line(664,joint_text(r),11,bold=True)
    line(638, f"{timestamp(r['duration'])}   /   {r['width']} x {r['height']}   /   {r['codec'].upper()}   /   Audio " +
         ("present" if r["audio"] else "absent"),11,bold=True)
    line(616,"Encoder tag (unverified)    /    "+r["encoder"],10)
    line(590,"File SHA-256    "+r["digest"],8)
    for x,txt in [(43,"SAMPLE"),(135,"TIME"),(237,"MODEL SCORE"),(405,"AT 0.50")]:
        line(549,txt,10,"#086659",True,x)
    for i,(t,s) in enumerate(zip(r["times"],r["scores"])):
        y = 522-i*23
        for x,txt in [(43,str(i+1)),(135,timestamp(t)),(237,f"{s:.4f}"),(405,"Flagged" if s>.5 else "Below or at threshold")]:
            line(y,txt,10,x=x)
    line(224,"How to interpret this screen",13,bold=True)
    paragraph(202,"A single image model inspected 384 x 384 centre crops at selected positions. A score above 0.50 flags a crop for review. This score is not a probability that the video is fake. Compression can cause errors. File tags can be changed. They cannot prove which tool created the video. See page 2 for file history and any additional checks. A scan cannot authenticate an event.")
    line(100,"CommunityForensics DeepfakeDet-ViT    /    FP32",10,bold=True)
    line(82,"Model revision    "+VISION_REV,9)
    line(50,"Experimental results. Verify the source independently before sharing.",10,"#086659",True)
    page.showPage()
    line(786,"FRAMECHECK    /    02      +      FILE HISTORY",10,"#086659",True)
    line(748,"Where did this video come from?",20,bold=True)
    y=716
    for label,value in source_rows(r):
        line(y,label,10,bold=True)
        line(y,value,10,x=210)
        y-=18
    y=paragraph(y-5,source_note(r))
    y=paragraph(y,"Tags are unverified. Embedded credentials are checked offline. Missing information does not indicate manipulation.")
    if r.get("advanced"):
        line(y-14,"Additional checks",15,bold=True)
        line(y-36,joint_text(r),11,bold=True)
        y-=59
        for label,value in detail_rows(r):
            line(y,label,10,bold=True)
            line(y,value,10,x=210)
            y-=18
        y=paragraph(y-6,"Only centre crops and full frames contribute to the joint result. The largest detected face per sample is checked separately. Speech and motion use up to the first four seconds. Dubbing and noise can affect both. Image style is a comparison with still images and cannot identify a website.")
    if info:
        i=max(range(len(r["scores"])),key=r["scores"].__getitem__)
        line(y-15,"Centre crop explanation at "+timestamp(r["times"][i]),14,bold=True)
        y-=39
        for j,k in enumerate(["REGION","SHAP","LIME"]):
            line(y,k,10,"#086659",True,x=43+160*j)
        for i,label in enumerate(("Top left","Top right","Bottom left","Bottom right")):
            y-=17
            line(y,label,10)
            for j,k in enumerate(("shap","lime")):
                line(y,f"{info[k][i]:+.4f}",10,x=203+160*j)
        y=paragraph(y-25,f"Original {info['original']:.3f}. Blurred {info['blur']:.3f}. LIME fit RMSE {info['rmse']:.3f}. Positive values raise the model score and negative values lower it. This does not locate a forgery.")
    line(42,"This site is developed by Md Rasel Rana.",10,"#086659",True)
    page.save()
    return output.getvalue()
