"""LexAudit V3.4 alpha: export a completed V3.2 mixed-format review locally.
Requires the existing V3.3 reviewer, PyMuPDF, python-docx and openpyxl.
Synthetic only. No inference, network access, approval or source modification.
"""
import argparse, html, json, re, shutil, tempfile, unittest
from pathlib import Path
from collections import Counter
import pymupdf as pdf
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import lexaudit_review_v330 as review

ROOT=Path(__file__).resolve().parent
SCOPE='SYNTHETIC DEVELOPMENT ONLY. Evidence review candidates; no approved reconciliation, legal conclusion, settlement, production completeness or finding of concealment.'
STATES={'unreviewed','needs_followup','needs_source_review','reviewed_notes'}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def draft_notes(data,path=None):
    if path is None:return {}
    require(path.is_file() and path.stat().st_size<=16*1024*1024,'Missing or oversized draft')
    d=json.loads(path.read_text(encoding='utf-8'))
    require(d.get('version')=='3.3-review-draft' and d.get('run_id')==data['run_id'] and d.get('inventory_sha256')==data['inventory_sha256'],'Draft belongs to a different investigation or inventory')
    require(type(d.get('approved_relationships')) is int and d['approved_relationships']==0 and type(d.get('approved_reconciliations')) is int and d['approved_reconciliations']==0,'Draft contains unsupported approvals')
    n=d.get('notes');require(isinstance(n,dict),'Invalid draft notes')
    allowed={q['review_id'] for q in data['queue']}
    for k,v in n.items():
        require(k in allowed and isinstance(v,dict) and v.get('status') in STATES and isinstance(v.get('notes'),str) and len(v['notes'])<=8000,'Invalid review entry')
    return n

def prepare(data,notes):
    docs=data['documents']; queue=[]; refs=[]
    for q in data['queue']:
        rid=q['review_id']; n=notes.get(rid,{})
        sources='; '.join(docs[str(i)]['path'] for i in q['document_ids'])
        queue.append([rid,q['priority'],q['kind'],sources,q['instruction'],n.get('status','unreviewed'),n.get('notes','')])
        for e in q['evidence']:
            s=e.get('line_context') or e.get('mention') or e.get('evidence') or e
            i=str(e.get('document_id',q['document_ids'][0])); source=docs[i]['path']
            if 'quote' in s:refs.append([rid,source,e.get('locator',''),s['start'],s['end'],s['quote'],'Exact extracted text'])
            else:refs.append([rid,source,e.get('locator',''),None,None,'', 'Source association only; inspect original'])
    inventory=[[i,d['path'],d['classification'],d['status'],len(d['units'])] for i,d in docs.items()]
    units=[[i,d['path'],u['locator'],u['method'],u['status'],u['text'] if u['method']=='metadata' else ''] for i,d in docs.items() for u in d['units']]
    summary=[['Run identifier',data['run_id']],['Inventory SHA-256',data['inventory_sha256']],['Draft supplied','Yes' if notes else 'No notes supplied'],['Scope',SCOPE],['Source scope',data['scope']]]
    summary += [[k.replace('_',' '),v] for k,v in data['summary'].items() if isinstance(v,int)]
    summary += [['Review source reference rows',len(refs)],['Draft entries included',len(notes)]]
    return summary,inventory,units,queue,refs

def sections(data,tables):
    summary,inventory,units,queue,refs=tables
    yield 'title','LexAudit | Evidence review report'
    yield 'notice',SCOPE
    yield 'body',data['scope']
    yield 'heading','Investigation overview'
    for k,v in summary:
        if k not in ('Scope','Source scope'):yield 'body',f'{k}: {v}'
    yield 'heading','Document inventory'
    for i,p,c,s,n in inventory:yield 'body',f'{i} | {p} | Classification candidate: {c} | Ingestion: {s} | Units: {n}'
    yield 'heading','Extraction coverage'
    for i,p,l,m,s,note in units:
        yield 'body',f'{p} | {l} | {m} | {s}'
        if note:yield 'quote','Coverage note: '+note
    yield 'heading','Review queue and source evidence'
    yield 'notice','Priority is review urgency, not probability of misconduct. Draft notes are reviewer-authored and unverified. A source association is not a finding.'
    by= {}
    for r in refs:by.setdefault(r[0],[]).append(r)
    for rid,pri,kind,sources,action,status,note in queue:
        yield 'subheading',f'{rid} | Priority {pri} | {kind.replace("_"," ")}'
        yield 'body','Sources: '+sources
        yield 'body','Review instruction: '+action
        yield 'body','Draft status: '+status
        if note:yield 'body','Unverified reviewer note: '+note
        for _,src,loc,start,end,quote,typ in by.get(rid,[]):
            yield 'source',f'{src} | {loc or "locator not recorded"}'+(f' | chars {start}–{end}' if start is not None else '')+f' | {typ}'
            if quote:yield 'quote',quote
        if not by.get(rid):yield 'body','No excerpt supplied; inspect associated source.'
    yield 'heading','Limitations'
    yield 'body','This mixed-format review export does not perform financial reconciliation or statutory compliance analysis. No additional facts are inferred. Extracted text may be incomplete. Office formulas are not recalculated; email attachments and HTML-only bodies require separate review. The original evidence inventory remains authoritative for machine-readable references. No requests are sent.'

def make_word(path,blocks):
    d=Document();sec=d.sections[0];sec.top_margin=sec.bottom_margin=Inches(.7);sec.left_margin=sec.right_margin=Inches(.8)
    normal=d.styles['Normal'];normal.font.name='Calibri';normal.font.size=Pt(10);normal.paragraph_format.space_after=Pt(5)
    for name,size in [('Title',23),('Heading 1',16),('Heading 2',12)]:
        st=d.styles[name];st.font.name='Calibri';st.font.size=Pt(size);st.font.color.rgb=RGBColor.from_string('183149')
    sec.header.paragraphs[0].text='LEXAUDIT  /  SYNTHETIC EVIDENCE REVIEW'
    sec.footer.paragraphs[0].text='Candidate review only  |  Synthetic development'
    for kind,text in blocks:
        if kind in ('title','heading','subheading'):d.add_paragraph(text,style={'title':'Title','heading':'Heading 1','subheading':'Heading 2'}[kind])
        else:
            p=d.add_paragraph(text)
            if kind in ('quote','source'):p.paragraph_format.left_indent=Inches(.16)
            if kind in ('notice','source'):
                for r in p.runs:r.font.color.rgb=RGBColor.from_string('52616F');r.font.bold=kind=='notice'
    d.save(path)

def make_pdf(path,blocks):
    tags={'title':'h1','heading':'h2','subheading':'h3','body':'p','notice':'p','source':'p','quote':'p'}
    body=''.join(f'<{tags[k]} class="{k}">{html.escape(t).replace(chr(10),"<br>")}</{tags[k]}>' for k,t in blocks)
    css='body {font-family:sans-serif;font-size:10pt;color:#192838;} h1 {font-size:23pt;color:#183149;} h2 {font-size:16pt;color:#183149;} h3 {font-size:12pt;color:#183149;} p {margin:3pt 0 6pt;} .notice {color:#53616e;font-weight:bold;} .source {font-size:9pt;color:#53616e;} .quote {margin-left:12pt;color:#243c54;} '
    story=pdf.Story(html=body,user_css=css)
    page=pdf.Rect(0,0,612,792);content=pdf.Rect(48,48,564,744)
    writer=pdf.DocumentWriter(str(path))
    try:story.write(writer,lambda n,filled:(page,content,None))
    finally:writer.close()
    with pdf.open(path) as d:
        require(len(d)>0 and all(p.get_text().strip() for p in d),'Empty PDF page generated')
        for i,p in enumerate(d,1):p.insert_text((48,771),f'LEXAUDIT | Synthetic development | {i} / {len(d)}',fontsize=8,color=(.32,.38,.45))
        d.saveIncr()

def make_xlsx(path,tables):
    w=Workbook();w.remove(w.active)
    specs=[('Overview',['Metric','Value'],[34,105]),('Documents',['Document ID','Source','Classification candidate','Ingestion status','Extraction units'],[22,62,32,23,18]),('Extraction units',['Document ID','Source','Locator','Method','Status','Coverage note'],[22,62,25,24,24,80]),('Review queue',['Review ID','Priority','Candidate type','Sources','Review instruction','Draft status','Unverified reviewer note'],[17,12,34,65,72,27,70]),('Source evidence',['Review ID','Source','Locator','Start offset','End offset','Exact excerpt','Reference type'],[17,60,24,15,15,90,40])]
    for (name,headers,widths),rows in zip(specs,tables):
        s=w.create_sheet(name);s.append(headers);s.freeze_panes='B2';s.sheet_view.showGridLines=False
        for row in rows:
            require(len(row)==len(headers),'Unexpected export row shape')
            for v in row:
                if isinstance(v,str):require(len(v)<=32767,'Excel cell exceeds limit; export stopped rather than truncate text')
            s.append(row)
            for c,v in zip(s[s.max_row],row):
                if isinstance(v,str):c.data_type='s' # literal even if source text begins with =, +, - or @
                c.alignment=Alignment(vertical='top',wrap_text=True)
            import math
            height=max((sum(max(1,math.ceil(len(line)/max(8,int(widths[j]*.83)))) for line in v.splitlines() or ['']) for j,v in enumerate(row) if isinstance(v,str)),default=1)
            s.row_dimensions[s.max_row].height=min(409, max(24,15*height+8))
        for c in s[1]:c.fill=PatternFill('solid',fgColor='183149');c.font=Font(color='FFFFFF',bold=True);c.alignment=Alignment(wrap_text=True,vertical='center')
        s.row_dimensions[1].height=32
        for j,width in enumerate(widths,1):s.column_dimensions[get_column_letter(j)].width=width
        s.auto_filter.ref=s.dimensions
        for row in s.iter_rows(min_row=2):
            if row[0].row%2==0:
                for c in row:c.fill=PatternFill('solid',fgColor='F1F5F9')
        s.sheet_properties.pageSetUpPr.fitToPage=True
        s.print_title_rows='1:1'
    w.save(path)

def export(root,run_id,output,draft=None):
    root=root.resolve();output=output.resolve();base=root/'lexaudit_runs_v320'
    require(not output.is_relative_to(base.resolve()),'Export outside the investigation folders')
    require(not output.exists(),'Output already exists; use another folder')
    data=review.load_run(root,run_id);notes=draft_notes(data,draft);tables=prepare(data,notes);blocks=list(sections(data,tables))
    # Never overwrite an existing directory. On failure remove only the newly created output.
    output.mkdir()
    try:
        make_pdf(output/'review.pdf',blocks);make_word(output/'review.docx',blocks);make_xlsx(output/'review.xlsx',tables)
        require(review.load_run(root,run_id)==data,'Investigation changed during export')
        manifest={'version':'3.4-alpha-review-exports','run_id':run_id,'inventory_sha256':data['inventory_sha256'],'documents':len(tables[1]),'review_bundles':len(tables[3]),'source_reference_rows':len(tables[4]),'draft_entries':len(notes),'approved_reconciliations':0,'model_calls':0,'files':{p.name:review.digest(p) for p in output.iterdir()}}
        (output/'export_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    except Exception:
        shutil.rmtree(output);raise
    return manifest

class Tests(unittest.TestCase):
    def setUp(self):
        self.fixture=review.Tests('test_load');self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root;self.rid=self.fixture.rid;self.out=self.root/'exports';self.data=review.load_run(self.root,self.rid)
    def test_formats(self):
        m=export(self.root,self.rid,self.out);self.assertEqual(m['review_bundles'],1)
        with pdf.open(self.out/'review.pdf') as d:self.assertIn('REV-0001',''.join(p.get_text() for p in d))
        self.assertIn('$20','\n'.join(p.text for p in Document(self.out/'review.docx').paragraphs))
        w=load_workbook(self.out/'review.xlsx');self.assertEqual(w['Source evidence']['F2'].value,'$20');self.assertEqual(w['Review queue']['A2'].value,'REV-0001');w.close()
    def test_no_overwrite(self):self.out.mkdir();self.assertRaises(ValueError,export,self.root,self.rid,self.out)
    def test_tamper(self):self.fixture.p.write_text('changed');self.assertRaises(ValueError,export,self.root,self.rid,self.out);self.assertFalse(self.out.exists())
    def test_inside_run(self):self.assertRaises(ValueError,export,self.root,self.rid,self.fixture.folder/'export')
    def test_draft(self):
        p=self.root/'draft.json';d={'version':'3.3-review-draft','run_id':self.rid,'inventory_sha256':self.data['inventory_sha256'],'notes':{'REV-0001':{'status':'needs_followup','notes':'=1+1'}},'approved_relationships':0,'approved_reconciliations':0};p.write_text(json.dumps(d));m=export(self.root,self.rid,self.out,p);self.assertEqual(m['draft_entries'],1);w=load_workbook(self.out/'review.xlsx');self.assertEqual(w['Review queue']['G2'].data_type,'s');self.assertEqual(w['Review queue']['G2'].value,'=1+1');w.close()
    def test_wrong_draft(self):
        p=self.root/'draft.json';p.write_text('{}');self.assertRaises(ValueError,draft_notes,self.data,p)
    def test_read_only(self):
        h=review.digest(self.fixture.folder/'evidence.sqlite');export(self.root,self.rid,self.out);self.assertEqual(h,review.digest(self.fixture.folder/'evidence.sqlite'))
    def test_notes_not_approval(self):
        m=export(self.root,self.rid,self.out);self.assertEqual(m['approved_reconciliations'],0);self.assertEqual(m['model_calls'],0)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('export');r.add_argument('--run-id');r.add_argument('--output',type=Path,default=Path('lexaudit_exports_v340'));r.add_argument('--draft',type=Path);r.add_argument('--confirm-synthetic',action='store_true',required=True);a=p.parse_args()
    if a.cmd=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        runs=review.find_runs(ROOT);rid=a.run_id or (runs[0] if runs else None);require(rid is not None,'No completed V3.2 mixed-format investigation found');m=export(ROOT,rid,a.output,a.draft)
    except (ValueError,OSError,KeyError) as e:p.error(str(e))
    print(json.dumps(m,indent=2));print('Saved:',a.output.resolve());return 0

if __name__=='__main__':raise SystemExit(main())
