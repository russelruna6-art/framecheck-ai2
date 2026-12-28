import io
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas
from models import VISION_REV
from review import timestamp, source_line


def report(r):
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
    line(742,r["heading"],24,bold=True)
    paragraph(713,r["summary"])
    if source_line(r):
        line(664,source_line(r).replace("·","/"),11,bold=True)
    line(638, f"{timestamp(r['duration'])}   /   {r['width']} x {r['height']}   /   {r['codec'].upper()}   /   Audio " +
         ("present, untested" if r["audio"] else "absent"),11,bold=True)
    line(616,"Encoder tag (unverified)    /    "+r["encoder"])
    line(590,"File SHA-256    "+r["digest"],8)
    for x,txt in [(43,"SAMPLE"),(135,"TIME"),(237,"MODEL SCORE"),(405,"AT 0.50")]:
        line(549,txt,10,"#086659",True,x)
    for i,(t,s) in enumerate(zip(r["times"],r["scores"])):
        y = 522-i*23
        for x,txt in [(43,str(i+1)),(135,timestamp(t)),(237,f"{s:.4f}"),(405,"Flagged" if s>.5 else "Below or at threshold")]:
            line(y,txt,10,x=x)
    line(224,"How to interpret this screen",13,bold=True)
    paragraph(202,"A single image model inspected 384 x 384 centre crops at selected positions. A score above 0.50 flags a crop for review. This score is not a probability that the video is fake. Compression can cause errors. File tags can be changed. They cannot prove which tool created the video. The scan cannot verify the event, identify an editing app or evaluate speech, lip sync or motion.")
    line(100,"CommunityForensics DeepfakeDet-ViT    /    FP32",10,bold=True)
    line(82,"Model revision    "+VISION_REV,9)
    line(50,"Experimental results. Verify the source independently before sharing.",10,"#086659",True)
    page.save()
    return output.getvalue()
