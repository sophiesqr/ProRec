"""Bounded, source-linked visual summaries for Word and PDF.
The detailed editable tables remain the authoritative display. No network calls.
"""
import io
from PIL import Image,ImageDraw,ImageFont

NAVY="#20334C";INK="#263341";MUTED="#627083";TEAL="#205D62"
PALETTE={"missing":("#F9E2DF","#91352B"),"reference":("#F4DAD6","#91352B"),"incomplete":("#FFF0CF","#805418"),"partial_answer":("#FCE9BF","#805418"),"partial":("#FCE9BF","#805418"),"review":("#E8EEF2","#536479")}

def font(size,bold=False):
    try:return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",size)
    except OSError:return ImageFont.load_default(size=size)

def wrap(draw,text,f,maxwidth,maxlines=3):
    text=str(text).replace("\n"," ");parts=[];line=""
    # Break long filenames and identifiers as necessary; the editable table retains exact values.
    for word in text.split():
        if draw.textlength(word,font=f)>maxwidth:
            chunks=[];chunk=""
            for c in word:
                if chunk and draw.textlength(chunk+c,font=f)>maxwidth:chunks.append(chunk);chunk=""
                chunk+=c
            if chunk:chunks.append(chunk)
        else:chunks=[word]
        for item in chunks:
            trial=(line+" "+item).strip()
            if line and draw.textlength(trial,font=f)>maxwidth:parts.append(line);line=item
            else:line=trial
    if line:parts.append(line)
    if len(parts)>maxlines:
        parts=parts[:maxlines];parts[-1]=parts[-1][:-1]+"…"
    return parts

def paragraph(draw,xy,text,f,maxwidth,fill=INK,maxlines=3,spacing=5):
    x,y=xy
    for line in wrap(draw,text,f,maxwidth,maxlines):
        draw.text((x,y),line,font=f,fill=fill);y+=f.size+spacing
    return y

def png(im):
    b=io.BytesIO();im.save(b,format="PNG");return b.getvalue()

def gap_chart(review):
    groups=review.get("groups",[])
    if not groups:return None
    w=1100;h=95+len(groups)*68
    im=Image.new("RGB",(w,h),"#FFFFFF");d=ImageDraw.Draw(im);f=font(25);header=font(29,True);small=font(19)
    d.text((16,12),"Batch follow-up leads" if review.get("batch_local") else "Request gap profile",font=header,fill=NAVY)
    d.text((16,52),"Selected batch observations • not counts of missing records" if review.get("batch_local") else "Counts of reconciliation rows by draft status • not a completeness finding",font=small,fill=MUTED)
    m=max(len(g["items"]) for g in groups)
    for i,g in enumerate(groups):
        y=95+i*68;label=g["title"];n=len(g["items"]);bg,fg=PALETTE.get(g["level"],PALETTE["review"])
        paragraph(d,(16,y+3),label,f,510,maxlines=2)
        d.rounded_rectangle((550,y,550+420*n/m,y+38),radius=8,fill=bg,outline=fg,width=2)
        d.text((565+420*n/m,y+2),str(n),font=font(25,True),fill=fg)
    return png(im)

def relationship_chart(review,names):
    groups=review.get("groups",[])[:4]
    if not groups:return None
    w=1100;h=88+len(groups)*191
    im=Image.new("RGB",(w,h),"white");d=ImageDraw.Draw(im);f=font(19);bold=font(25,True);small=font(17)
    d.text((16,10),"Shared identifiers connect source records",font=font(30,True),fill=NAVY)
    d.text((16,52),"Candidate links only • source citations shown • full map in the detailed table",font=small,fill=MUTED)
    def node_text(n):
        return names.get(n["source_id"],n["source_id"])+" · "+", ".join(n["locators"][:2])
    for i,g in enumerate(groups):
        y=80+i*191;nodes=g["records"][:3];cy=y+83
        d.rounded_rectangle((16,cy-39,250,cy+39),radius=12,fill="#DDECEB",outline=TEAL,width=3)
        paragraph(d,(30,cy-17),g["identifier"].upper(),bold,205,TEAL,2)
        for j,n in enumerate(nodes):
            top=y+5+j*58;mid=top+25
            d.line((250,cy,300,cy,300,mid,320,mid),fill="#86A2A2",width=3)
            d.rounded_rectangle((320,top,1075,top+50),radius=9,fill="#F1F6F9",outline="#B8C9D4",width=2)
            paragraph(d,(334,top+10),node_text(n),f,720,INK,2,2)
        if len(g["records"])>3:
            d.text((22,y+155),f"+ {len(g['records'])-3} more in table",font=small,fill=MUTED)
    return png(im)

def chronology_chart(rows,names,title):
    rows=rows[:6]
    if not rows:return None
    w=1100;h=85+len(rows)*106
    im=Image.new("RGB",(w,h),"white");d=ImageDraw.Draw(im);bold=font(24,True);f=font(22);small=font(19)
    d.text((16,10),title,font=font(30,True),fill=NAVY)
    d.text((16,50),"Source-stated dates • verify meaning • see detailed table in report",font=small,fill=MUTED)
    d.line((32,99,32,85+(len(rows)-1)*106+35),fill=TEAL,width=6)
    for i,row in enumerate(rows):
        y=85+i*106
        d.ellipse((20,y+12,44,y+36),fill=TEAL,outline="white",width=2)
        d.rounded_rectangle((62,y+2,1080,y+91),radius=9,fill="#F2F6F8",outline="#CFDCE3",width=2)
        d.text((78,y+12),str(row.get("date") or row.get("date_text")),font=bold,fill=TEAL)
        paragraph(d,(292,y+11),row.get("event",""),f,770,INK,2,3)
        paragraph(d,(292,y+62),names.get(row["source_id"],row["source_id"])+", "+row["locator"],small,770,MUTED,1,2)
    return png(im)

def visuals_for(ledger,names):
    result={}
    chart=gap_chart(ledger.get("production_gap_review") or {})
    if chart:result["Production gaps and follow-up checklist"]=chart
    chart=relationship_chart(ledger.get("evidence_relationships") or {},names)
    if chart:result["Evidence relationship map"]=chart
    timelines=ledger.get("event_timelines") or {}
    for key,title in (("underlying_events","Underlying events"),("records_investigation","Public records investigation")):
        chart=chronology_chart(timelines.get(key,[]),names,title)
        if chart:result[title]=chart
    return result
