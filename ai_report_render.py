"""Professional, editable Word presentation of an untrusted AI Markdown draft.
Only parse text markup. No embedded HTML, external content or executable fields.
"""
import io,re
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.section import WD_SECTION,WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT,WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

NAVY="20334C"; TEAL="205D62"; INK="263341"; MUTED="627083"
APPENDIX_HEADINGS={"EVIDENCE COVERAGE","CITATION LOCATOR REVIEW — NOT FACTUAL VALIDATION",
    "LOUISIANA STATUTORY ISSUE SPOTTING — NOT LEGAL DETERMINATIONS","GROUP DRAFT CONTEXT COVERAGE",
    "REQUESTED IDENTIFIER COVERAGE","CANDIDATE RELATIONSHIPS IN TARGETED SYNTHESIS"}
SUBHEADINGS={"EXCLUDED FILES, PAGES AND REVIEW FLAGS"}

def split_row(line):
    """Split Markdown table cells without splitting bracketed citation pipes."""
    line=line.strip()
    if not line.startswith("|") or not line.endswith("|"):return None
    cells=[];buf=[];depth=0;escaped=False
    for ch in line[1:-1]:
        if escaped:buf.append(ch);escaped=False;continue
        if ch=="\\":escaped=True;continue
        if ch=="[":depth+=1
        elif ch=="]" and depth:depth-=1
        if ch=="|" and depth==0:cells.append("".join(buf).strip());buf=[]
        else:buf.append(ch)
    if escaped:buf.append("\\")
    cells.append("".join(buf).strip())
    return cells

def replace_table_cell(line,index,value):
    """Replace only a raw table cell, preserving every other escaped character."""
    start=line.find("|");end=line.rfind("|")
    if start<0 or end<=start:return line
    left=start+1;depth=0;escaped=False;cell=0
    for pos,ch in enumerate(line[left:end],left):
        if escaped:escaped=False;continue
        if ch=="\\":escaped=True;continue
        if ch=="[":depth+=1
        elif ch=="]" and depth:depth-=1
        if ch=="|" and depth==0:
            if cell==index:return line[:left]+" "+value+" "+line[pos:]
            left=pos+1;cell+=1
    if cell==index:return line[:left]+" "+value+" "+line[end:]
    return line

def is_separator(cells):
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?",c.replace(" ","")) for c in cells)

def blocks(text):
    lines=text.splitlines();i=0
    while i<len(lines):
        line=lines[i].strip();i+=1
        if not line:continue
        if line=="END OF LEXAUDIT REPORT":continue
        heading=re.match(r"^(#{1,6})\s+(.+)",line)
        if heading:yield ("heading" if len(heading[1])<=2 else "subheading",heading[2]);continue
        if line in APPENDIX_HEADINGS:yield ("heading",line.title());continue
        if line in SUBHEADINGS:yield ("subheading",line.title());continue
        if re.fullmatch(r"\*\*[^*]+\*\*\s*:?",line):yield ("subheading",line.strip("*").rstrip(":"));continue
        if line.startswith("Source inventory (identifier | file | role | extraction status)"):
            yield ("subheading","Source register")
            rows=[["Source identifier","Source file","Role","Extraction"]]
            while i<len(lines):
                cells=[x.strip() for x in lines[i].split("|")]
                if len(cells)!=4 or not cells[0]:break
                rows.append(cells);i+=1
            if len(rows)>1:yield ("table",rows)
            continue
        row=split_row(line)
        if row and i<len(lines) and is_separator(split_row(lines[i])):
            i+=1;rows=[row]
            while i<len(lines):
                nextrow=split_row(lines[i])
                if not nextrow:break
                if len(nextrow)!=len(row):break  # retain malformed content as ordinary text below
                rows.append(nextrow);i+=1
            yield ("table",rows);continue
        if re.match(r"^[-*]\s+",line):yield ("bullet",re.sub(r"^[-*]\s+","",line));continue
        if re.match(r"^\d+[.)]\s+",line):yield ("numbered",line);continue
        yield ("paragraph",line)

def source_aliases(text,source_names):
    if not source_names:return text
    pattern=r"(?<![\w-])(?:"+"|".join(re.escape(k) for k in sorted(source_names,key=len,reverse=True))+r")(?![\w-])"
    return re.sub(pattern,lambda m:source_names[m.group()],text)

def inline(p,text,source_names=None,*,bold=False,color=None):
    text=source_aliases(text,source_names)
    # Preserve unsupported markup as literal text rather than losing content.
    for part in re.split(r"(\*\*[^*\n]+\*\*|(?<!\*)\*[^*\n]+\*(?!\*)|`[^`\n]+`)",text):
        if not part:continue
        strong=part.startswith("**") and part.endswith("**")
        emphasis=not strong and part.startswith("*") and part.endswith("*")
        run=p.add_run(part[2:-2] if strong else part[1:-1] if emphasis or (part.startswith("`") and part.endswith("`")) else part)
        run.bold=bold or strong
        run.italic=emphasis
        if color:run.font.color.rgb=RGBColor.from_string(color)

def field(paragraph,kind):
    r=paragraph.add_run();f=OxmlElement("w:fldSimple");f.set(qn("w:instr"),kind);r._r.addnext(f)

def section_layout(sec,landscape):
    sec.orientation=WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    sec.page_width=Inches(11 if landscape else 8.5);sec.page_height=Inches(8.5 if landscape else 11)
    sec.left_margin=sec.right_margin=Inches(.65 if landscape else .72)
    sec.top_margin=sec.bottom_margin=Inches(.65)
    sec.header_distance=sec.footer_distance=Inches(.28)

def configure(d):
    for name,size,color in [("Normal",11.5,INK),("Title",23,NAVY),("Heading 1",14,NAVY),("Heading 2",12,TEAL),("List Bullet",11.5,INK),("List Paragraph",11.5,INK)]:
        style=d.styles[name];style.font.name="Times New Roman" if name in ("Normal","List Bullet","List Paragraph") else "Aptos";style.font.size=Pt(size);style.font.color.rgb=RGBColor.from_string(color)
        pf=style.paragraph_format;pf.space_after=Pt(6);pf.line_spacing=1.12
        if name.startswith("Heading"):pf.space_before=Pt(11);pf.keep_with_next=True
    sec=d.sections[0];section_layout(sec,False)
    header=sec.header.paragraphs[0];header.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    r=header.add_run("PROREC  /  PUBLIC RECORDS INTELLIGENCE");r.font.name="Aptos";r.font.size=Pt(8);r.font.bold=True;r.font.color.rgb=RGBColor.from_string(MUTED)
    footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    r=footer.add_run("Investigative draft  •  ");r.font.name="Aptos";r.font.size=Pt(8);r.font.color.rgb=RGBColor.from_string(MUTED);field(footer,"PAGE")

def shade(cell,fill):
    tcPr=cell._tc.get_or_add_tcPr();sh=OxmlElement("w:shd");sh.set(qn("w:fill"),fill);tcPr.append(sh)

def display_column(value,aliases):
    return {"Source ID":"Source file" if aliases else "Source ID","Request identifier":"Item",
            "Primary production status":"Production status","Responsive document identifiers":"Responsive records",
            "Established deficiencies":"Documented gaps","Residual uncertainties or human review requirements":"Questions for review",
            "Supporting evidence":"Source citations","Relevant contents and scope":"Source summary"}.get(value,value)

def status_palette(value):
    v=value.casefold()
    if any(x in v for x in ("not identified","not produced","reference only","related records only")):return "FBE8E5","91352B"
    if any(x in v for x in ("partial","incomplete")):return "FFF1D6","805418"
    if "record identified" in v:return "E1EFEA","205D62"
    return "EEF0F3",MUTED

def table(d,rows,aliases,landscape):
    n=len(rows[0])
    t=d.add_table(rows=0,cols=n);t.style="Table Grid";t.autofit=False;t.alignment=WD_TABLE_ALIGNMENT.CENTER
    # Explicit widths keep the seven-column reconciliation matrix legible.
    first=rows[0][0].casefold()
    weights=([.065,.18,.125,.12,.16,.185,.165] if n==7 else [.34,.22,.44] if n==3 and first=="linked record" else [.23,.25,.52] if n==3 else
             [.15,.25,.38,.22] if n==4 and first=="date" else
             [.20,.35,.18,.27] if n==4 and first in ("potential issue","name candidate") else
             [.38,.30,.16,.16] if n==4 else [1/n]*n)
    available=9.7 if landscape else 7.06
    for j,w in enumerate(weights):t.columns[j].width=Inches(available*w)
    for idx,values in enumerate(rows):
        row=t.add_row()
        trPr=row._tr.get_or_add_trPr()
        if idx==0:trPr.append(OxmlElement("w:tblHeader"))
        # Avoid orphaned fragments for ordinary rows, while allowing very long rows to span pages.
        if sum(len(v) for v in values)<1800:trPr.append(OxmlElement("w:cantSplit"))
        for j,value in enumerate(values):
            c=row.cells[j];c.width=Inches(available*weights[j]);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP
            if idx==0:shade(c,NAVY)
            elif first=="date" and j==0:shade(c,"E2EEF2")
            elif first=="linked record":shade(c,"E2EEF2" if j==1 else "F2F6F8")
            elif "status" in rows[0][j].casefold() and "request" in first:shade(c,status_palette(value)[0])
            elif idx%2==0:shade(c,"F2F6F8")
            p=c.paragraphs[0];p.paragraph_format.space_after=Pt(3);p.paragraph_format.space_before=Pt(3);p.paragraph_format.line_spacing=1.0
            if idx==0:
                value=display_column(value,aliases)
            status_cell=idx>0 and "status" in rows[0][j].casefold() and "request" in first
            emphasis=idx==0 or (first=="date" and j==0) or (first=="linked record" and j==1) or status_cell
            if first=="linked record" and j==1:p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            color="FFFFFF" if idx==0 else status_palette(value)[1] if status_cell else TEAL if emphasis else INK
            inline(p,value,aliases,bold=emphasis,color=color)
            for r in p.runs:r.font.name="Aptos";r.font.size=Pt(9 if n>=6 else 10)
    return t

def render_docx(text,source_names=None,visuals=None):
    source_names=source_names or {};visuals=visuals or {};d=Document();configure(d)
    d.core_properties.title="ProRec | AI investigative draft";d.core_properties.author="ProRec"
    parsed=list(blocks(text));landscape=False;appendix=False;i=0
    while i<len(parsed):
        kind,value=parsed[i]
        next_wide=(i+1<len(parsed) and parsed[i+1][0]=="table" and len(parsed[i+1][1][0])>=5)
        if kind=="heading" and next_wide and not landscape:
            section_layout(d.add_section(WD_SECTION.NEW_PAGE),True);landscape=True
        if kind=="table":
            wide=len(value[0])>=5
            if wide and not landscape:section_layout(d.add_section(WD_SECTION.NEW_PAGE),True);landscape=True
            table(d,value,source_names if not appendix else {},landscape)
            if wide:section_layout(d.add_section(WD_SECTION.NEW_PAGE),False);landscape=False
        else:
            if re.match(r"^[1-7]\. ",value) and kind=="heading":appendix=False
            if value.casefold() in ("evidence coverage","source register","louisiana statutory issue spotting — not legal determinations"):appendix=True
            aliases={} if appendix else source_names
            if i==0:
                p=d.add_paragraph(style="Title");inline(p,value,aliases)
            elif kind=="heading":
                p=d.add_paragraph(style="Heading 1");inline(p,value,aliases)
            elif kind=="subheading":
                p=d.add_paragraph(style="Heading 2");inline(p,value,aliases)
            else:
                p=d.add_paragraph(style="List Bullet" if kind=="bullet" else "List Paragraph" if kind=="numbered" else "Normal")
                inline(p,value,aliases)
                if i<=4:
                    p.paragraph_format.space_after=Pt(3)
                    for r in p.runs:r.font.size=Pt(9);r.font.color.rgb=RGBColor.from_string(MUTED)
        if kind in ("heading","subheading") and value in visuals:
            p=d.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(io.BytesIO(visuals[value]),width=Inches(6.7))
            p.paragraph_format.keep_with_next=False
        i+=1
    out=io.BytesIO();d.save(out);return out.getvalue()

def render_pdf(text,source_names=None,visuals=None):
    """Render controlled, escaped document blocks into a paginated PDF."""
    import html,fitz
    source_names=source_names or {};visuals=visuals or {}
    def markup(value,names):
        value=source_aliases(value,names)
        parts=[]
        for part in re.split(r"(\*\*[^*\n]+\*\*|(?<!\*)\*[^*\n]+\*(?!\*)|`[^`\n]+`)",value):
            if part.startswith("**") and part.endswith("**"):parts.append("<b>"+html.escape(part[2:-2])+"</b>")
            elif part.startswith("*") and part.endswith("*"):parts.append("<i>"+html.escape(part[1:-1])+"</i>")
            elif part.startswith("`") and part.endswith("`"):parts.append(html.escape(part[1:-1]))
            else:parts.append(html.escape(part))
        return "".join(parts)
    sections=[];parts=[];landscape=False;appendix=False;parsed=list(blocks(text))
    for i,(kind,value) in enumerate(parsed):
        wide_next=i+1<len(parsed) and parsed[i+1][0]=="table" and len(parsed[i+1][1][0])>=5
        if (kind=="heading" and wide_next or kind=="table" and len(value[0])>=5) and not landscape:
            if parts:sections.append((False,"".join(parts)));parts=[]
            landscape=True
        if kind=="table":
            n=len(value[0]);parts.append("<table>")
            for j,row in enumerate(value):
                tag="th" if j==0 else "td"
                parts.append("<tr>"+"".join(f"<{tag}>"+markup(display_column(cell,source_names) if j==0 else cell,{} if appendix else source_names)+f"</{tag}>" for cell in row)+"</tr>")
            parts.append("</table>")
            # MuPDF Story pagination can silently skip headings and rows when
            # multiple independently paginated tables share one story. End the
            # story at each table boundary so subsequent evidence is retained.
            sections.append((landscape,"".join(parts)));parts=[];landscape=False
        else:
            if re.match(r"^[1-7]\. ",value) and kind=="heading":appendix=False
            if value.casefold() in ("evidence coverage","source register","louisiana statutory issue spotting — not legal determinations"):appendix=True
            aliases={} if appendix else source_names
            tag="h1" if i==0 else "h2" if kind=="heading" else "h3" if kind=="subheading" else "p"
            prefix="• " if kind=="bullet" else ""
            parts.append(f"<{tag}>"+markup(prefix+value,aliases)+f"</{tag}>")

    if parts:sections.append((landscape,"".join(parts)))
    css="""body {font-family:serif;font-size:11pt;color:#263341;margin:0;font-variant-ligatures:none;font-feature-settings:"liga" 0;}
    h1{font-family:sans-serif;font-size:21pt;color:#20334c;margin-bottom:7pt}
    h2{font-family:sans-serif;font-size:14pt;color:#20334c;margin-top:10pt;margin-bottom:5pt}
    h3{font-family:sans-serif;font-size:12pt;color:#205d62;margin-top:7pt;margin-bottom:4pt}
    p{margin:0 0 5pt 0;line-height:1.15}
    table{font-family:sans-serif;border-collapse:collapse;width:100%;font-size:8pt;margin:4pt 0 9pt 0}
    th{background-color:#dce9f1;color:#20334c;font-weight:bold;padding:4pt;border:1px solid #b4c0ca;vertical-align:top}
    td{padding:4pt;border:1px solid #b4c0ca;vertical-align:top}
    tr:nth-child(odd){background-color:#f2f6f8}"""
    output=io.BytesIO();writer=fitz.DocumentWriter(output);pages=0
    try:
        for wide,body in sections:
            page_rect=fitz.Rect(0,0,792,612) if wide else fitz.Rect(0,0,612,792)
            content=fitz.Rect(45,48,page_rect.width-45,page_rect.height-48)
            story=fitz.Story(html="<body>"+body+"</body>",user_css=css)
            more=True
            while more:
                if pages>=600:raise ValueError("PDF page limit exceeded; use Word or JSON")
                device=writer.begin_page(page_rect)
                more,filled=story.place(content)
                if more and fitz.Rect(filled).height<1:raise ValueError("PDF block does not fit; use Word or JSON")
                story.draw(device);writer.end_page();pages+=1
    finally:writer.close()
    with fitz.open(stream=output.getvalue(),filetype="pdf") as doc:
        # Story pagination with tall inline images can silently skip adjacent text.
        # Render images as independent appendix pages, preserving the full report body.
        for title,data in visuals.items():
            page=doc.new_page(width=612,height=792)
            page.insert_text((45,66),"Visual summary | "+title,fontname="helv",fontsize=15,color=(.125,.2,.3))
            page.insert_image(fitz.Rect(45,88,567,744),stream=data,keep_proportion=True)
        for i,page in enumerate(doc,1):
            page.insert_text((45,28),"PROREC  /  PUBLIC RECORDS INTELLIGENCE",fontname="helv",fontsize=8,color=(.35,.42,.50))
            page.insert_text((45,page.rect.height-24),f"Investigative draft | Page {i}",fontname="helv",fontsize=8,color=(.35,.42,.50))
        return doc.tobytes(garbage=3,deflate=True)
