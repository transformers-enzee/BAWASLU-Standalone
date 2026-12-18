"""In-memory export image for validated DANIA charts; existing Pillow only."""
import io
import math
from PIL import Image, ImageDraw, ImageFont
from .charts import PALETTE

INK="#334155"
GRID="#E2E8F0"
PUBLIC_PIE=("#356A9A","#4A7864","#C07D60","#75618C","#9A853D","#64748B")

def font(size):
    try:return ImageFont.truetype("DejaVuSans.ttf",size)
    except OSError:return ImageFont.load_default(size=size)

def value_text(v):
    return f"{v:,.10f}".rstrip("0").rstrip(".") if v%1 else f"{int(v):,}"

def wrap(draw,text,f,width):
    lines=[];line=""
    for word in text.split():
        candidate=(line+" "+word).strip()
        if line and draw.textlength(candidate,font=f)>width:lines.append(line);line=word
        else:line=candidate
    if line:lines.append(line)
    result=[]
    for line in lines:
        while draw.textlength(line,font=f)>width and len(line)>1:
            end=len(line)
            while end>1 and draw.textlength(line[:end],font=f)>width:end-=1
            result.append(line[:end]);line=line[end:]
        if line:result.append(line)
    return result

def png(chart):
    points=chart["points"];typ=chart["type"]
    w=1120;h=max(290,len(points)*64+72) if typ=="bar" else max(390,len(points)*38+48) if typ=="doughnut" else 420
    image=Image.new("RGB",(w,h),"white");d=ImageDraw.Draw(image)
    f=font(21);small=font(17);numfont=font(19)
    values=[p["value"] for p in points]
    if typ=="doughnut":
        total=sum(values);a=-90
        palette=("#4A7864","#94A3B8","#B65A68") if chart.get("sentiment_distribution") else PUBLIC_PIE if chart.get("public_statistical") else PALETTE
        if total<=0:raise ValueError("Nonpositive doughnut")
        r=min(195,h//2-20);cx=255;cy=h//2
        for i,p in enumerate(points):
            end=a+p["value"]/total*360
            d.pieslice((cx-r,cy-r,cx+r,cy+r),a,end,fill=palette[i%len(palette)])
            a=end
        inner=int(r*.56);d.ellipse((cx-inner,cy-inner,cx+inner,cy+inner),fill="white")
        spacing=(h-30)/len(points)
        for i,p in enumerate(points):
            y=18+i*spacing
            d.rounded_rectangle((510,y+4,530,y+24),radius=4,fill=palette[i%len(palette)])
            d.text((540,y),p["label"],font=small,fill=INK)
            d.text((w-22,y),value_text(p["value"])+(f" ({100*p['value']/total:.2f}%)" if chart.get("public_statistical") or chart.get("sentiment_distribution") else ""),font=numfont,fill=INK,anchor="ra")
    elif typ=="line":
        lo=min(0,min(values));hi=max(0,max(values))
        if hi==lo:hi=lo+1
        x0,x1=115,w-50;y0,y1=h-70,45
        def sy(v):return y0-(v-lo)/(hi-lo)*(y0-y1)
        def sx(i):return x0+i*(x1-x0)/(len(points)-1)
        for i in range(5):
            v=lo+i*(hi-lo)/4;y=sy(v)
            d.line((x0,y,x1,y),fill=GRID,width=2)
            d.text((x0-10,y),value_text(round(v,4)),font=small,fill=INK,anchor="rm")
        if chart.get("monthly_series"):
            import re
            known={p["label"]:p["value"] for p in points}
            missing=[m for m in chart.get("missing_periods",[]) if isinstance(m,str) and re.fullmatch(r"(?:19|20)\d{2}-(?:0[1-9]|1[0-2])",m)]
            labels=sorted(set(known)|set(missing))
            points=[{"label":m,"value":known.get(m)} for m in labels]
            values=[p["value"] for p in points]
        coords=[(sx(i),sy(v)) if v is not None else None for i,v in enumerate(values)]
        for a,b in zip(coords,coords[1:]):
            if a is not None and b is not None:d.line([a,b],fill=PALETTE[0],width=5)
        for i,coord in enumerate(coords):
            d.text((sx(i),y0+16+(i%2)*20),points[i]["label"],font=small,fill=INK,anchor="mt")
            if coord is None:continue
            x,y=coord
            d.ellipse((x-6,y-6,x+6,y+6),fill=PALETTE[0])
            if d.textlength(value_text(values[i]),font=small)<(x1-x0)/(len(points)-1)-8:
                d.text((x,y-13),value_text(values[i]),font=small,fill=INK,anchor="mb")
    else:
        lo=min(0,min(values));hi=max(0,max(values))
        if hi==lo:hi=lo+1
        x0,x1=400,w-160
        def sx(v):return x0+(v-lo)/(hi-lo)*(x1-x0)
        zero=sx(0)
        d.line((zero,18,zero,h-42),fill=GRID,width=2)
        step=(h-55)/len(points)
        for i,p in enumerate(points):
            y=16+i*step+step/2
            lines=wrap(d,p["label"],small,375)
            for j,line in enumerate(lines):
                d.text((12,y-(len(lines)*20)/2+j*20),line,font=small,fill=INK)
            x=sx(p["value"])
            d.rectangle((min(zero,x),y-14,max(zero,x),y+14),fill=PALETTE[0])
            # Exact printable data labels, including zeros and negatives.
            d.text((w-12,y),value_text(p["value"]),font=numfont,fill=INK,anchor="rm")
        d.line((x0,h-36,x1,h-36),fill=GRID,width=2)
        for i in range(3):
            v=lo+i*(hi-lo)/2
            d.text((sx(v),h-25),value_text(round(v,4)),font=small,fill=INK,anchor="mt")
    out=io.BytesIO();image.save(out,format="PNG");out.seek(0)
    return out,w,h

