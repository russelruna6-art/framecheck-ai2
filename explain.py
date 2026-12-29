"""Exact Shapley values and a LIME local fit for a single 2 by 2 region game."""
from itertools import product
from math import comb
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

MASKS=np.array(list(product([0,1],repeat=4)),dtype=int)
REGIONS=("Top left","Top right","Bottom left","Bottom right")


def fit(y):
    y=np.asarray(y,dtype=float)
    if y.shape!=(16,) or not np.isfinite(y).all():
        raise ValueError("Expected sixteen finite mask scores")
    # Binary enumeration makes the indices the bit masks.
    shap=np.zeros(4)
    for i,z in enumerate(MASKS):
        k=int(z.sum())
        for j in np.flatnonzero(z==0):
            shap[j]+=(y[i+(1<<(3-j))]-y[i])/(4*comb(3,k))
    distance=1-np.sqrt(MASKS.mean(1))
    kernel=np.exp(-.5*(distance/.25)**2)
    x=np.column_stack([np.ones(16),MASKS])
    penalty=np.diag([0]+[1e-4]*4)
    beta=np.linalg.solve(x.T@(kernel[:,None]*x)+penalty,x.T@(kernel*y))
    err=float(np.sqrt(np.average((x@beta-y)**2,weights=kernel)))
    return dict(shap=shap.tolist(),lime=beta[1:].tolist(),rmse=err,
                blur=float(y[0]),original=float(y[-1]))


def explain(image,score_fn,progress=lambda p:None):
    blur=image.filter(ImageFilter.GaussianBlur(radius=18))
    y=[]
    for i,row in enumerate(MASKS):
        mask=Image.fromarray((row.reshape(2,2)*255).astype(np.uint8)).resize(image.size,Image.Resampling.NEAREST)
        y.append(score_fn(Image.composite(image,blur,mask)))
        progress((i+1)/16)
    return fit(y)


def overlay(image,values):
    canvas=image.convert("RGBA")
    layer=Image.new("RGBA",image.size)
    draw=ImageDraw.Draw(layer)
    font=ImageFont.load_default(size=17)
    w,h=image.width//2,image.height//2
    for j,v in enumerate(values):
        x,y=j%2*w,j//2*h
        color=(191,68,15) if v>0 else (0,102,140)
        draw.rectangle((x,y,x+w-1,y+h-1),fill=(*color,int(min(110,350*abs(v)))),outline="white")
        draw.rounded_rectangle((x+9,y+9,x+96,y+39),radius=6,fill=(*color,248) if abs(v)>=.0005 else "#40504e")
        draw.text((x+18,y+14),f"{v:+.3f}",font=font,fill="white")
    return Image.alpha_composite(canvas,layer).convert("RGB")
