"""Authenticated, read-only inspection of an original cited page or text unit.

No data leaves the session. PDF annotations are made only on an in-memory one-page
copy, never on the uploaded original. An exact text-layer match is not a finding
that a model's interpretation is correct or that a visually obscured passage is visible.
"""
import base64,re,sqlite3,unicodedata,json
from pathlib import Path

MAX_QUOTE=500
MAX_EXTRACT=24000
PDF_LOCATOR=re.compile(r"page:([1-9]\d{0,5})(?:/part:[1-9]\d{0,4}|/layout)?$",re.I)

def normalized(text):
    return " ".join(unicodedata.normalize("NFC",text).split())

def excerpt_match(text,quote):
    if not quote:return False
    return bool(normalized(quote)) and normalized(quote) in normalized(text)

def verified_highlight_rectangles(page,quote):
    """Exact case-sensitive word sequence with source coordinates; no fuzzy search."""
    import fitz
    wanted=normalized(quote).split()
    if not wanted:return []
    words=page.get_text("words",sort=True) or []
    tokens=[normalized(w[4]) for w in words]
    rects=[];n=len(wanted)
    for start in range(len(words)-n+1):
        if tokens[start:start+n]!=wanted:continue
        by_line={}
        for w in words[start:start+n]:
            key=(w[5],w[6]);box=fitz.Rect(*w[:4])
            by_line[key]=by_line[key]|box if key in by_line else box
        rects.extend(by_line.values())
        if len(rects)>100:return [] # Too many repeated phrases; user needs more specific wording.
    if rects:return rects
    # A shorter substring within a word can still match, but require source textbox
    # equality before showing the exact search geometry.
    return [q.rect for q in page.search_for(normalized(quote),quads=True) if normalized(page.get_textbox(q.rect))==normalized(quote)][:100]

def mark_ocr_image(pix,quote):
    """On-demand visible-page OCR only, bounded; exact token sequence or no overlay."""
    import io
    from PIL import Image,ImageDraw
    try:import pytesseract
    except ImportError:return None,0
    image=Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
    try:
        data=pytesseract.image_to_data(image,lang="eng",output_type=pytesseract.Output.DICT,timeout=12)
    except (RuntimeError,OSError,ValueError):
        return None,0
    words=[]
    for i,raw in enumerate(data.get("text",[])):
        token=normalized(raw)
        if not token:continue
        try:
            # Low-confidence words have no verified location.
            if float(data["conf"][i])<40:words.append((None,None));continue
            x,y,w,h=(int(data[key][i]) for key in ("left","top","width","height"))
        except (KeyError,IndexError,TypeError,ValueError):
            words.append((None,None));continue
        if x<0 or y<0 or w<=0 or h<=0 or x+w>pix.width or y+h>pix.height:words.append((None,None));continue
        words.append((token,(x,y,x+w,y+h)))
    wanted=normalized(quote).split()
    if not wanted:return None,0
    tokens=[w[0] for w in words];boxes=[]
    for start in range(len(words)-len(wanted)+1):
        if tokens[start:start+len(wanted)]==wanted:
            boxes.extend(w[1] for w in words[start:start+len(wanted)])
            if len(boxes)>100:return None,0
    if not boxes:return None,0
    overlay=Image.new("RGBA",image.size,(0,0,0,0));draw=ImageDraw.Draw(overlay)
    for box in boxes:draw.rectangle(box,fill=(255,207,0,95),outline=(195,134,0,180),width=1)
    out=io.BytesIO();Image.alpha_composite(image.convert("RGBA"),overlay).convert("RGB").save(out,format="PNG")
    return out.getvalue(),len(boxes)

def inspect_source(db_path,records_dir,source_id,locator,quote="",*,allow_ocr=True):
    if not isinstance(source_id,str) or not 1<=len(source_id)<=100:raise ValueError("Invalid source identifier")
    if not isinstance(locator,str) or not 1<=len(locator)<=180:raise ValueError("Invalid source locator")
    if not isinstance(quote,str) or len(quote)>MAX_QUOTE:raise ValueError("Highlight search text is too long")
    db_path=Path(db_path);records_dir=Path(records_dir).resolve()
    if db_path.is_symlink() or not db_path.is_file():raise ValueError("Source index unavailable")
    with sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro",uri=True,timeout=3) as db:
        doc=db.execute("SELECT path,status FROM documents WHERE id=? AND present=1",(source_id,)).fetchone()
        if not doc:raise ValueError("This source is not in the current investigation")
        name,status=doc
        rows=db.execute("SELECT locator,method,status,text FROM units WHERE doc_id=? AND locator=?",(source_id,locator)).fetchall()
        page_match=PDF_LOCATOR.fullmatch(locator)
        layout_data={};word_marker={}
        paragraph_match=re.fullmatch(r"(paragraph:[1-9]\d{0,6})(?:/part:[1-9]\d{0,4})?",locator)
        if paragraph_match:
            meta=db.execute("SELECT text FROM units WHERE doc_id=? AND locator=? AND method='metadata' AND status='ok'",(source_id,paragraph_match[1]+"/list-marker")).fetchone()
            if meta:
                try:
                    item=json.loads(meta[0]);label=item.get("word_list_marker");section=item.get("word_section_hint")
                    if isinstance(label,str) and 0<len(label)<=80:
                        word_marker={"word_list_marker_metadata":label,"word_section_hint_metadata":section[:160] if isinstance(section,str) else None}
                except (ValueError,TypeError,AttributeError):pass
        if page_match:
            metadata=db.execute("SELECT text FROM units WHERE doc_id=? AND locator=? AND method='metadata'",(source_id,"page:"+page_match[1]+"/layout")).fetchone()
            if metadata:
                try:layout_data=json.loads(metadata[0])
                except (ValueError,TypeError):layout_data={"mask_overflow":True}
        if not rows and "/part:" not in locator and not locator.endswith("/layout"):
            # Parent locator may span stored split units, including DOCX paragraphs.
            stem=locator+"/part:"
            rows=db.execute("SELECT locator,method,status,text FROM units WHERE doc_id=? AND substr(locator,1,?)=? ORDER BY id",(source_id,len(stem),stem)).fetchall()
        if not rows:raise ValueError("The cited locator is not in the extraction index")
    path=records_dir/name
    if path.is_symlink() or not path.is_file() or path.resolve().parent!=records_dir:raise ValueError("Original source file is unavailable")
    text="\n".join(row[3] for row in rows if row[2]!="error")
    result={"source_id":source_id,"filename":name,"locator":locator,"document_status":status,
        "units":[{"locator":row[0],"method":row[1],"status":row[2]} for row in rows],
        "quote":quote,"quote_matches_extracted_text":False if locator.endswith("/layout") else excerpt_match(text,quote),
        "scope":"Inspect the original source and surrounding context. A locator or exact-string match does not verify a claim, visibility of obscured text, or legal significance."}
    if path.suffix.lower()==".pdf" and page_match:
        import fitz
        with fitz.open(path) as original:
            if original.needs_pass:raise ValueError("The original PDF is password protected")
            page_num=int(page_match[1])
            if not 1<=page_num<=len(original):raise ValueError("The cited PDF page is unavailable")
            # Copy a single actual page; avoid exposing other pages or modifying the source.
            with fitz.open() as copy:
                copy.insert_pdf(original,from_page=page_num-1,to_page=page_num-1)
                page=copy[0];quad_count=0;region_count=0
                masks=[fitz.Rect(box) for box in layout_data.get("text_mask_regions",[])]
                if locator.endswith("/layout"):
                    for region in layout_data.get("observations",[])[:20]:
                        try:
                            box=fitz.Rect(region["bbox"])
                            if box.is_empty or box.is_infinite:continue
                            marker=page.add_rect_annot(box)
                            marker.set_border(width=1.8,dashes=[4,3])
                            marker.set_colors(stroke=(.88,.39,.04));marker.update(opacity=.95)
                            region_count+=1
                        except (ValueError,RuntimeError,KeyError,TypeError):continue
                native=page.get_text(sort=True) or ""
                if quote and not layout_data.get("mask_overflow") and excerpt_match(native,quote):
                    # PyMuPDF search is not a semantic match. Require a case-sensitive
                    # normalized text-layer match before adding any highlight.
                    rects=[r for r in verified_highlight_rectangles(page,quote) if not any(r.intersects(mask) for mask in masks)]
                    if 0<len(rects)<=100:
                        annot=page.add_highlight_annot(rects)
                        annot.set_colors(stroke=(1.0,.75,.05));annot.update(opacity=.30)
                        quad_count=len(rects)
                scale=min(2,1800/max(page.rect.width,page.rect.height),(2200000/max(1,page.rect.width*page.rect.height))**.5)
                pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False,annots=True)
                png=pix.tobytes("png");ocr_count=0
                if allow_ocr and quote and not quad_count and not masks and not layout_data.get("mask_overflow") and result["quote_matches_extracted_text"] and any("ocr" in row[1] for row in rows):
                    marked,ocr_count=mark_ocr_image(pix,quote)
                    if marked is not None:png=marked
                result.update(kind="pdf_page",page=page_num,page_count=len(original),
                              image_base64=base64.b64encode(png).decode("ascii"),
                              highlight_count=quad_count or ocr_count,visual_marker_count=region_count,highlight_method="native" if quad_count else "ocr" if ocr_count else None,
                              highlight_status=(f"{region_count} orange outlines mark machine-suggested layout review regions; verify the visible original page. " if region_count else "")+("Exact native PDF text-layer match; yellow overlay on a temporary copy. Inspect the page visually." if quad_count else "Exact OCR word-sequence candidate on the rendered page; OCR may misread text, verify visually." if ocr_count else "Exact quote not visually located; showing the cited page without a highlight." if quote else "Citation navigates to the original page. Enter exact text to locate it; paraphrases have no guaranteed highlight."))
                # Do not return an entire native PDF text layer; it may contain visually
                # obscured/redacted content. The rendered image is the original visual page.
                return result
    result.update(word_marker)
    result.update(kind="extracted_unit",text=text[:MAX_EXTRACT],text_truncated=len(text)>MAX_EXTRACT,
                  highlight_count=0,highlight_status=("Exact extracted text match; inspect the source and its format." if result["quote_matches_extracted_text"] else "No exact extracted text match." if quote else "Showing the cited extracted unit. This is not the document's visual rendering."))
    return result
