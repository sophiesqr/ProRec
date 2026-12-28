"""LexAudit experimental local ingestion. Originals are never modified."""
import argparse, csv, hashlib, json, os, re, sqlite3, sys, time
from pathlib import Path

SUPPORTED={'.pdf','.txt','.csv','.docx','.xlsx','.png','.jpg','.jpeg','.tif','.tiff'}
BLOCK=re.compile(r'ground[ _-]*truth|answer[ _-]*key|expected[ _-]*findings|evaluation|revision[ _-]*log|master[ _-]*(factual|record)|accidental[ _-]*qa',re.I)
SCHEMA='''CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY,path TEXT UNIQUE,sha256 TEXT,size INTEGER,status TEXT,error TEXT,present INTEGER DEFAULT 1,profile TEXT);
CREATE TABLE IF NOT EXISTS units(id INTEGER PRIMARY KEY,doc_id TEXT NOT NULL,locator TEXT NOT NULL,method TEXT NOT NULL,status TEXT NOT NULL,text TEXT NOT NULL,UNIQUE(doc_id,locator),FOREIGN KEY(doc_id) REFERENCES documents(id));
CREATE VIRTUAL TABLE IF NOT EXISTS evidence USING fts5(text, content='units',content_rowid='id');
CREATE TRIGGER IF NOT EXISTS ui AFTER INSERT ON units BEGIN INSERT INTO evidence(rowid,text) VALUES(new.id,new.text); END;
CREATE TRIGGER IF NOT EXISTS ud AFTER DELETE ON units BEGIN INSERT INTO evidence(evidence,rowid,text) VALUES('delete',old.id,old.text); END;
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);'''

def connect(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path); db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON'); db.execute('PRAGMA journal_mode=WAL'); db.executescript(SCHEMA)
    return db

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def ocr(image,lang):
    import pytesseract
    return pytesseract.image_to_string(image,lang=lang,timeout=90)

def reusable_text_layer(page, native):
    """Fast-screening candidates only; never a completeness certification.

    A full-page scan with an existing invisible text layer is commonly a searchable
    OCR PDF, even for a short receipt or sparse form. Reuse the text layer where
    it has meaningful text; retain review status and never skip OCR for a page
    with just a visible heading over a large image. Comprehensive mode is unchanged.
    """
    import fitz
    text=native.strip()
    words=re.findall(r"\b[^\W_]+\b",text)
    if len(text)>=200 and len(re.findall(r"\b[^\W\d_]{2,}\b",text))>=30:
        return "native-image-ocr-deferred"
    if len(text)<12 or sum(c.isalnum() for c in text)<10 or len(words)<2 or "\ufffd" in text:
        return None
    try:
        page_area=page.rect.get_area()
        if not page_area:return None
        image_areas=[(fitz.Rect(info["bbox"]) & page.rect).get_area()/page_area for info in page.get_image_info()]
        if not image_areas:return None
        if max(image_areas)>=.60:
            trace=page.get_texttrace()
            invisible=sum(sum(chr(c[0]).isalnum() for c in span["chars"] if 0<=c[0]<=0x10ffff) for span in trace if span.get("type")==3)
            # The invisible layer must represent most of the actual extracted text;
            # a watermark or page number alone cannot qualify a mixed scan.
            alnum=sum(c.isalnum() for c in text)
            if invisible>=10 and invisible>=.75*alnum:
                return "existing-ocr-text-layer"
        elif sum(image_areas)<=.04 and len(text)>=40 and len(words)>=5:
            # Small graphics/stamps may still contain relevant visual evidence;
            # every such reused page is explicitly flagged for review.
            return "native-small-image-ocr-deferred"
    except (RuntimeError,ValueError,TypeError,KeyError,OverflowError):
        pass
    return None

def pdf_units(p, enable_ocr, lang):
    import fitz
    from PIL import Image
    with fitz.open(p) as doc:
        if doc.needs_pass: raise ValueError('Password-protected PDF')
        for i,page in enumerate(doc,1):
            loc=f'page:{i}'
            layout={}
            try:
                from pdf_layout_review import pdf_layout_signals
                layout=pdf_layout_signals(page)
                if layout.get("observations"):
                    # Typed local machine metadata, not source quotation or AI evidence.
                    # Mask geometry is retained separately to prevent later text-search
                    # highlights through possible redactions. It contains no text.
                    encoded=json.dumps(layout,ensure_ascii=False,separators=(",",":"))
                    while len(encoded)>11000 and layout["observations"]:
                        layout["observations"].pop();layout["additional_candidates"]+=1
                        encoded=json.dumps(layout,ensure_ascii=False,separators=(",",":"))
                    yield loc+"/layout","metadata","ok",encoded
            except (ValueError,RuntimeError,MemoryError):
                pass
            if layout.get("masking_required"):
                if layout.get("mask_overflow"):
                    yield loc,"masked-visible-extraction","review",""
                    continue
                # Known potential obscuration zones must not be exposed through the
                # original native text layer, even where the visual appearance is ambiguous.
                try:
                    from pdf_layout_review import safe_masked_copy
                    with safe_masked_copy(doc,i-1,layout["text_mask_regions"]) as sanitized:
                        visible=sanitized[0];safe=visible.get_text(sort=True) or ""
                        if enable_ocr and (visible.get_images(full=True) or len(safe.strip())<40):
                            try:
                                scale=min(2,1800/max(visible.rect.width,visible.rect.height))
                                pix=visible.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
                                read=ocr(Image.frombytes("RGB",(pix.width,pix.height),pix.samples),lang)
                                if read.strip()!=safe.strip():safe=(safe+"\n[Visible-page OCR reading]\n"+read).strip()
                            except Exception:pass
                        yield loc,"masked-visible-extraction","review",safe
                except Exception:
                    yield loc,"masked-visible-extraction","review",""
                continue
            try:
                native=page.get_text(sort=True) or ''
                # Low text and image-bearing pages are not automatically presumed complete.
                images=bool(page.get_images(full=True))
                if len(native.strip())>=40 and not images:
                    yield loc,'native','ok',native; continue
                # Fast screening is opt-in; retain review status for image-bearing pages.
                if os.environ.get('PROREC_OCR_MODE') == 'screening' and images:
                    reused=reusable_text_layer(page,native)
                    if reused:
                        yield loc,reused,'review',native; continue
                if not enable_ocr:
                    yield loc,'native','review',native; continue
                scale=min(2.5,3500/max(page.rect.width,page.rect.height))
                pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
                scanned=ocr(Image.frombytes('RGB',(pix.width,pix.height),pix.samples),lang)
                # Keep both readings when they differ; OCR and native text can overlap.
                text=native if native.strip()==scanned.strip() else (native+'\n[OCR reading]\n'+scanned if native.strip() else scanned)
                yield loc,'native+ocr' if native.strip() else 'ocr','review' if images or not scanned.strip() or native.strip() else 'ok',text
            except Exception as e:
                yield loc,'error','error',str(e)[:1000]
        if doc.embfile_count():
            yield 'embedded-files','metadata','review','Embedded attachments exist; extract separately and inventory them.'

def units(p, enable_ocr, lang):
    ext=p.suffix.lower()
    if ext=='.pdf': yield from pdf_units(p,enable_ocr,lang)
    elif ext=='.docx':
        from docx import Document
        d=Document(p)
        for i,para in enumerate(d.paragraphs,1):
            if para.text.strip(): yield f'paragraph:{i}','native','ok',para.text
        for i,table in enumerate(d.tables,1):
            for j,row in enumerate(table.rows,1): yield f'table:{i}/row:{j}','native','ok',' | '.join(c.text for c in row.cells)
        yield 'format-coverage','metadata','review','Headers, footers, drawings, tracked changes, nested tables and embedded objects may require manual review.'
    elif ext=='.xlsx':
        from openpyxl import load_workbook
        w=load_workbook(p,read_only=True,data_only=False)
        try:
            for sheet in w:
                for i,row in enumerate(sheet.iter_rows(values_only=True),1):
                    if any(v is not None for v in row):
                        yield f'sheet:{sheet.title}/row:{i}','native','ok',json.dumps([str(v) if v is not None else None for v in row],ensure_ascii=False)
            yield 'format-coverage','metadata','review','Formulas are stored as expressions, not recalculated; formatting, comments and embedded objects require separate review.'
        finally: w.close()
    elif ext=='.csv':
        with p.open(encoding='utf-8-sig',newline='') as f:
            for i,row in enumerate(csv.reader(f),1): yield f'row:{i}','native','ok',json.dumps(row,ensure_ascii=False)
    elif ext=='.txt':
        with p.open(encoding='utf-8-sig') as f:
            for i,line in enumerate(f,1):
                if line.strip(): yield f'line:{i}','native','ok',line.rstrip('\n')
    else:
        from PIL import Image,ImageSequence
        with Image.open(p) as img:
            for i,frame in enumerate(ImageSequence.Iterator(img),1):
                if not enable_ocr: yield f'image:{i}','none','review',''; continue
                try:
                    text=ocr(frame.copy().convert('RGB'),lang)
                    yield f'image:{i}','ocr','review',text
                except Exception as e: yield f'image:{i}','error','error',str(e)[:1000]

def ingest(db,root,enable_ocr,lang):
    profile=f'v2-layout-v3|ocr={enable_ocr}|lang={lang}|mode={os.environ.get("PROREC_OCR_MODE", "comprehensive")}'
    old=db.execute("SELECT value FROM meta WHERE key='root'").fetchone()
    if old and old[0]!=str(root): raise ValueError('Database belongs to a different input folder; use a separate database per matter.')
    with db:
        db.execute("INSERT OR IGNORE INTO meta VALUES('root',?)",(str(root),))
        db.execute('UPDATE documents SET present=0')
    for base,dirs,files in os.walk(root,followlinks=False):
        dirs.sort(); files.sort()
        for name in files:
            p=Path(base)/name; rel=p.relative_to(root).as_posix(); doc_id='DOC-'+hashlib.sha256(rel.encode()).hexdigest()[:24]
            sha=None; size=0
            try:
                if p.is_symlink() or not p.is_file(): raise ValueError('Symlink or non-regular file excluded')
                size=p.stat().st_size
                if BLOCK.search(rel): status,error='excluded','Evaluation-like filename; verify separation manually.'
                elif p.suffix.lower() not in SUPPORTED: status,error='unsupported','Unsupported extension; manual review required.'
                else: status,error='processing',None; sha=digest(p)
            except Exception as e: status,error='failed',str(e)
            prev=db.execute('SELECT * FROM documents WHERE id=?',(doc_id,)).fetchone()
            if status=='processing' and prev and prev['sha256']==sha and prev['profile']==profile and prev['status'] in ('complete','review'):
                with db: db.execute('UPDATE documents SET present=1 WHERE id=?',(doc_id,))
                continue
            with db:
                db.execute('''INSERT INTO documents(id,path,sha256,size,status,error,present,profile) VALUES(?,?,?,?,?,?,1,?) ON CONFLICT(id) DO UPDATE SET sha256=excluded.sha256,size=excluded.size,status=excluded.status,error=excluded.error,present=1,profile=excluded.profile''',(doc_id,rel,sha,size,status,error,profile))
                db.execute('DELETE FROM units WHERE doc_id=?',(doc_id,))
            if status!='processing': continue
            # Reuse byte-identical extraction only within this database and profile.
            cached=db.execute("""SELECT id,status,error FROM documents
                WHERE id!=? AND sha256=? AND profile=? AND status IN ('complete','review')
                AND EXISTS (SELECT 1 FROM units WHERE doc_id=documents.id)
                ORDER BY id LIMIT 1""",(doc_id,sha,profile)).fetchone()
            if cached and digest(p)==sha:
                with db:
                    db.execute("""INSERT INTO units(doc_id,locator,method,status,text)
                        SELECT ?,locator,method,status,text FROM units WHERE doc_id=? ORDER BY id""",(doc_id,cached['id']))
                    db.execute('UPDATE documents SET status=?,error=? WHERE id=?',(cached['status'],cached['error'],doc_id))
                continue
            count=0; flagged=False; failed=False; last_commit=time.monotonic()
            try:
                for loc,method,state,text in units(p,enable_ocr,lang):
                    # Bound stored units without losing source text. Part suffix is deterministic.
                    for offset in range(0,max(1,len(text)),12000):
                        part=text[offset:offset+12000]; loc2=loc if len(text)<=12000 else f'{loc}/part:{offset//12000+1}'
                        db.execute('INSERT INTO units(doc_id,locator,method,status,text) VALUES(?,?,?,?,?)',(doc_id,loc2,method,state,part if state!='error' else ''))
                    flagged |= state!='ok'; failed |= state=='error'; count+=1
                    if count%50==0 or time.monotonic()-last_commit>=1.5:
                        db.commit();last_commit=time.monotonic()
                if digest(p)!=sha: raise ValueError('Source changed during extraction; rerun ingestion')
                status='partial' if failed else 'review' if flagged or not count else 'complete'
                error='One or more extraction units failed' if failed else 'No extractable units' if not count else None
            except Exception as e: status,error='failed',str(e)[:1000]
            with db: db.execute('UPDATE documents SET status=?,error=? WHERE id=?',(status,error,doc_id))
    return summary(db)

def summary(db):
    counts={r[0]:r[1] for r in db.execute('SELECT status,count(*) FROM documents WHERE present=1 GROUP BY status')}
    n,size=db.execute('SELECT count(*),coalesce(sum(size),0) FROM documents WHERE present=1').fetchone()
    unit_counts={r[0]:r[1] for r in db.execute('SELECT u.status,count(*) FROM units u JOIN documents d ON d.id=u.doc_id WHERE d.present=1 AND d.status IN (\'complete\',\'review\',\'partial\') GROUP BY u.status')}
    return {'files':n,'bytes':size,'document_status':counts,'unit_status':unit_counts,'missing_since_last_scan':db.execute('SELECT count(*) FROM documents WHERE present=0').fetchone()[0],'duplicate_groups':db.execute('SELECT count(*) FROM (SELECT sha256 FROM documents WHERE present=1 AND sha256 IS NOT NULL GROUP BY sha256 HAVING count(*)>1)').fetchone()[0]}

def evidence_rows(db,query=None,limit=20):
    cols='d.id AS document_id,d.path,d.sha256,u.locator,u.method,u.status AS unit_status,d.status AS document_status,u.text'
    where="d.present=1 AND d.status IN ('complete','review','partial') AND u.status!='error' AND u.method!='metadata' AND length(trim(u.text))>0"
    if query:
        # Quote literal terms to avoid FTS operator injection / malformed syntax.
        terms=re.findall(r'\w+',query,flags=re.UNICODE)
        if not terms: return iter(())
        match=' AND '.join('"'+t+'"' for t in terms)
        return db.execute(f'SELECT {cols} FROM evidence JOIN units u ON u.id=evidence.rowid JOIN documents d ON d.id=u.doc_id WHERE evidence MATCH ? AND {where} ORDER BY bm25(evidence) LIMIT ?',(match,limit))
    return db.execute(f'SELECT {cols} FROM units u JOIN documents d ON d.id=u.doc_id WHERE {where} ORDER BY d.path,u.id')

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--db',type=Path,default=Path('lexaudit.sqlite')); sub=ap.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('ingest'); a.add_argument('folder',type=Path); a.add_argument('--ocr',action='store_true'); a.add_argument('--language',default='eng')
    sub.add_parser('status'); sub.add_parser('manifest'); a=sub.add_parser('search'); a.add_argument('query'); a.add_argument('--limit',type=int,default=20)
    a=sub.add_parser('export'); a.add_argument('output',type=Path)
    args=ap.parse_args(); db_path=args.db.resolve()
    if args.cmd=='ingest':
        root=args.folder.resolve()
        if not root.is_dir(): ap.error('Input folder not found')
        if db_path.is_relative_to(root): ap.error('Database must be outside the records folder')
    elif not db_path.is_file(): ap.error('Database not found; run ingest first')
    db=connect(db_path)
    try:
        if args.cmd=='ingest': print(json.dumps(ingest(db,root,args.ocr,args.language),indent=2))
        elif args.cmd=='status': print(json.dumps(summary(db),indent=2))
        elif args.cmd=='manifest':
            for r in db.execute('SELECT * FROM documents ORDER BY path'): print(json.dumps(dict(r),ensure_ascii=False))
        elif args.cmd=='search':
            for r in evidence_rows(db,args.query,max(1,min(args.limit,1000))): print(json.dumps(dict(r),ensure_ascii=False))
        else:
            out=args.output.resolve(); root_row=db.execute("SELECT value FROM meta WHERE key='root'").fetchone()
            if root_row and out.is_relative_to(Path(root_row[0])): ap.error('Export must be outside the records folder')
            if out==db_path: ap.error('Output cannot be the database')
            with out.open('x',encoding='utf-8') as f:
                for r in evidence_rows(db): f.write(json.dumps(dict(r),ensure_ascii=False)+'\n')
    finally: db.close()
if __name__=='__main__': main()
