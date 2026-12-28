"""Local, conservative PDF-layout leads. No hidden/occluded text is reconstructed.

Only native vector geometry, explicit annotations and form widgets are screened.
Scanned signatures and image-only redactions still require visual human review.
"""
import json,re,sqlite3
from pathlib import Path

SCOPE=("Machine-generated PDF layout leads, not original source quotations or findings. "
       "Dark boxes may be design elements, blank-looking signature lines may contain handwriting or images, "
       "and annotations may not represent applied redaction. Verify the visible original page. "
       "Image-only signatures/redactions and unrecognized layouts may be missed.")
MAX_PER_PAGE=20

def pdf_layout_signals(page):
    import fitz
    signals=[];seen=set();masks=[];mask_seen=set();width=page.rect.width;height=page.rect.height
    def add(kind,box,observation,qualification):
        r=fitz.Rect(box)
        if r.is_empty or r.is_infinite:return
        bounds=[round(float(x),2) for x in r]
        key=(kind,tuple(round(x/3) for x in bounds))
        if key in seen:return
        seen.add(key);signals.append({"kind":kind,"bbox":bounds,"observation":observation,"qualification":qualification})
    def mask(box):
        r=fitz.Rect(box)
        if r.is_empty or r.is_infinite:return
        key=tuple(round(float(x),2) for x in r)
        if key not in mask_seen:mask_seen.add(key);masks.append(list(key))
    try:
        for a in page.annots() or []:
            if a.type[0]==fitz.PDF_ANNOT_REDACT:
                mask(a.rect)
                add("redaction annotation",a.rect,"PDF contains a redaction annotation at this region.","Annotation may be unapplied; inspect the actually visible source. Do not recover obscured text.")
    except (RuntimeError,ValueError):pass
    try:
        for w in page.widgets() or []:
            label=str(w.field_name or "").casefold()
            signed=getattr(w,"is_signed",None)
            if callable(signed):signed=signed()
            if w.field_type==fitz.PDF_WIDGET_TYPE_SIGNATURE and signed is False:
                add("apparently empty signature widget",w.rect,"PDF signature widget reports unsigned status.","Not proof of incomplete execution: inspect other signatures, pages, versions and any ink/image content.")
            elif "signature" in label and w.field_type in (fitz.PDF_WIDGET_TYPE_TEXT,fitz.PDF_WIDGET_TYPE_SIGNATURE) and not (w.field_value or ""):
                add("empty signature-named form field",w.rect,"A signature-named PDF form field has no entered value.","A field may be optional or separately executed; inspect the visible original.")
    except (RuntimeError,ValueError,TypeError,AttributeError):pass
    try:
        drawings=page.get_drawings()
    except (RuntimeError,ValueError):drawings=[]
    if len(drawings)>2000:drawings=[] # bounded complexity; visual review still required.
    words=[]
    try:words=page.get_text("words",sort=True) or []
    except (RuntimeError,ValueError):pass
    labels=[fitz.Rect(*w[:4]) for w in words if re.fullmatch(r"(?:signature|signed)[:.]?",w[4],re.I)]
    trace=None
    def potentially_obscured(r,drawing):
        nonlocal trace
        if not any(fitz.Rect(*w[:4]).intersects(r) for w in words):return False
        if trace is None:
            try:trace=page.get_texttrace()
            except (RuntimeError,ValueError):trace=[]
        overlaps=[span for span in trace if fitz.Rect(span["bbox"]).intersects(r)]
        if not overlaps:return True # unknown stack order: conservatively mask
        seq=drawing.get("seqno")
        for span in overlaps:
            order=span.get("seqno");color=span.get("color") or (0,)
            if order is None or seq is None or order<=seq or max(color)<.2 or span.get("opacity",1)<.5 or span.get("type")==3:return True
        # Common legitimate dark table heading: bright text drawn after the fill.
        return False
    for drawing in drawings:
        fill=drawing.get("fill")
        opacity=drawing.get("fill_opacity")
        if fill is not None and max(fill)<=.12 and (opacity is None or opacity>=.85):
            for item in drawing.get("items",[]):
                if item[0]!="re":continue
                r=fitz.Rect(item[1])
                if 24<=r.width<=max(24,width*.85) and 5<=r.height<=min(40,height*.12):
                    # Only shape geometry, not the content underneath or visibility.
                    if potentially_obscured(r,drawing):mask(r)
                    add("dark rectangular region",r,"Opaque dark horizontal rectangle; may be an obscuration or ordinary design element.","Do not assume a redaction or attempt to recover content beneath the region. Inspect the visible page.")
        for item in drawing.get("items",[]):
            if item[0]!="l":continue
            a,b=item[1],item[2];left,right=sorted((a.x,b.x));y=(a.y+b.y)/2
            if abs(a.y-b.y)>1.25 or not 65<=right-left<=width*.75:continue
            for label in labels:
                nearby=(0<=label.y0-y<=34 and right>=label.x0 and left<=label.x1) or (abs(y-label.y1)<=15 and 0<=left-label.x1<=40)
                if not nearby:continue
                area=fitz.Rect(left,y-20,right,y+3)
                # Do not claim blank if any other extractable word lies on/above the line.
                nearby_words=[w for w in words if fitz.Rect(*w[:4]).intersects(area) and not fitz.Rect(*w[:4]).intersects(label)]
                if nearby_words:continue
                marker=fitz.Rect(left,y-14,right,y+4)
                add("apparent signature line needing review",marker,"Horizontal signing line near a signature label has no adjacent extractable text.","Handwriting, image signatures and execution on another page may be present. Inspect the original; this is not proof of a blank signature or invalid contract.")
    return {"scope":SCOPE,"observations":signals[:MAX_PER_PAGE],"additional_candidates":max(0,len(signals)-MAX_PER_PAGE),"text_mask_regions":masks[:100],"masking_required":bool(masks),"mask_overflow":len(masks)>100}

def safe_masked_copy(original,page_number,regions):
    """Apply conservative black masks ONLY to an in-memory copy; no hidden text layer returned."""
    import fitz
    if len(regions)>500:raise ValueError("Too many possible obscuration regions; original-page review required")
    copy=fitz.open()
    try:
        copy.insert_pdf(original,from_page=page_number,to_page=page_number)
        p=copy[0]
        for coords in regions:
            box=fitz.Rect(coords)
            if box.is_empty or box.is_infinite:continue
            p.add_redact_annot(box,fill=(0,0,0),cross_out=False)
        p.apply_redactions(images=fitz.PDF_REDACT_IMAGE_PIXELS,graphics=fitz.PDF_REDACT_LINE_ART_NONE,text=fitz.PDF_REDACT_TEXT_REMOVE)
        return copy
    except Exception:
        copy.close()
        raise

def layout_review_from_db(db_path,documents):
    assigned={d["id"] for d in documents if d.get("role") in ("request","production","correspondence")}
    rows=[];additional=0
    with sqlite3.connect(Path(db_path).resolve().as_uri()+"?mode=ro",uri=True) as db:
        for sid,loc,text in db.execute("SELECT doc_id,locator,text FROM units WHERE method='metadata' AND locator LIKE 'page:%/layout' ORDER BY doc_id,id"):
            if sid not in assigned:continue
            try:data=json.loads(text)
            except (ValueError,TypeError):continue
            additional+=data.get("additional_candidates",0)
            for observation in data.get("observations",[]):
                rows.append(dict(observation,source_id=sid,locator=loc.rsplit("/",1)[0],layout_locator=loc))
    return {"scope":SCOPE,"observations":rows,"additional_candidates":additional}
