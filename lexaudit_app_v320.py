"""LexAudit V3.2 alpha — loopback-only synthetic mixed-format workbench.
Uses installed V2 ingestion and reporting scripts without changing them.
Start: python lexaudit_app_v320.py serve
"""
import argparse
import json
from contextlib import closing
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, unquote

VERSION = '3.2.0-alpha'
ROOT = Path(__file__).resolve().parent
LIMIT = 512 * 1024**2
TOTAL = 1024**3
BLOCK = re.compile(r'ground[ _-]*truth|answer[ _-]*key|expected[ _-]*findings|evaluation|revision[ _-]*log|master[ _-]*(factual|record)|accidental[ _-]*qa', re.I)
MODES = {'pdf', 'database', 'semantic', 'mixed'}
MIXED = {'.pdf','.docx','.xlsx','.csv','.txt','.eml'}
EMAIL_LIMIT = 32 * 1024**2


def name_ok(name, suffix):
    if not isinstance(name, str) or len(name) > 200 or not name or name in ('.','..') or name.startswith('.') or any(c in name for c in '/\\\x00\r\n') or any(ord(c)<32 for c in name):
        raise ValueError('Invalid file name')
    if Path(name).suffix.lower() != suffix or BLOCK.search(name):
        raise ValueError('Unsupported or evaluation-like file name')
    return name


def existing_db(root, name):
    p = root / name_ok(name,'.sqlite')
    if p.is_symlink() or not p.is_file() or p.resolve().parent != root.resolve():
        raise ValueError('Choose an existing .sqlite database in the project folder')
    return p.resolve()


def database_progress(path):
    if not path.is_file(): return {}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.2)) as db:
            current=db.execute("SELECT path FROM documents WHERE present=1 AND status='processing' ORDER BY path LIMIT 1").fetchone()
            counts=db.execute("SELECT count(*),sum(CASE WHEN u.method IN ('ocr','native+ocr','masked-visible-extraction') THEN 1 ELSE 0 END),sum(CASE WHEN u.method IN ('existing-ocr-text-layer','native-image-ocr-deferred','native-small-image-ocr-deferred') THEN 1 ELSE 0 END) FROM units u JOIN documents d ON d.id=u.doc_id WHERE d.present=1 AND u.method!='metadata'").fetchone()
            return {'files_seen':db.execute('SELECT count(*) FROM documents WHERE present=1').fetchone()[0],
                    'files_finished':db.execute("SELECT count(*) FROM documents WHERE present=1 AND status!='processing'").fetchone()[0],
                    'stored_units':counts[0],'ocr_units':counts[1] or 0,'reused_image_text_units':counts[2] or 0,
                    'current_file':current[0] if current else None}
    except sqlite3.Error: return {}


def validate_mixed(path):
    import zipfile
    ext=path.suffix.lower()
    if ext not in MIXED:raise ValueError('Unsupported mixed-format file')
    if ext=='.pdf':
        with path.open('rb') as f:
            if f.read(5)!=b'%PDF-':raise ValueError('File does not have a PDF header')
    elif ext in ('.docx','.xlsx'):
        if not zipfile.is_zipfile(path):raise ValueError("Invalid Office archive")
        with zipfile.ZipFile(path) as z:
            entries=z.infolist()
            if len(entries)>10000 or sum(x.file_size for x in entries)>1024**3:raise ValueError('Office archive exceeds expansion limit')
            required='word/document.xml' if ext=='.docx' else 'xl/workbook.xml'
            if required not in z.namelist() or '[Content_Types].xml' not in z.namelist():raise ValueError('Office file does not match its extension')
    elif ext=='.eml':
        if path.stat().st_size>EMAIL_LIMIT:raise ValueError('Email exceeds size limit')
        from email import policy
        from email.parser import BytesParser
        with path.open('rb') as f: msg=BytesParser(policy=policy.default).parse(f,headersonly=True)
        if not any(msg.get(k) for k in ('From','To','Subject','Date','Message-ID')):raise ValueError('Email headers not recognized')


def email_units(path):
    from email import policy
    from email.parser import BytesParser
    with path.open('rb') as f: msg=BytesParser(policy=policy.default).parse(f)
    header=[]
    for k in ('From','To','Cc','Date','Subject','Message-ID','In-Reply-To','References'):
        header.extend(f'{k}: {value}' for value in msg.get_all(k,[]))
    yield 'email:headers','native','review','\n'.join(header)
    def walk(part, label):
        typ=part.get_content_type()
        if part.get_content_disposition()=='attachment' or part.get_filename() or typ=='message/rfc822':
            yield label,'metadata','review',f'Unextracted email attachment or nested message: {part.get_filename() or "unnamed"} ({typ}); supply separately.'
        elif part.is_multipart():
            for i,child in enumerate(part.iter_parts(),1):yield from walk(child,label+f'/part:{i}')
        elif typ=='text/plain':
            text=part.get_content()
            yield label,'native','review',text if isinstance(text,str) else ''
        else:
            yield label,'metadata','review',f'Unextracted MIME part ({typ}); no HTML rendering, remote fetching or attachment execution.'
    yield from walk(msg,'email:body')
    yield 'email:coverage','metadata','review','Email headers are reported text, not authenticated transmission evidence. Plain-text body only; verify MIME alternatives, embedded content and attachments separately.'


def mixed_ingest(db, records, *, resume_extraction=False):
    import ingest
    db=db.resolve();records=records.resolve()
    if not records.is_dir() or db.is_relative_to(records):raise ValueError('Choose a database outside the records folder')
    if db.exists():
        if not resume_extraction or db.is_symlink():raise ValueError('Choose a new database outside the existing records folder')
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as existing:
            saved=existing.execute("SELECT value FROM meta WHERE key='root'").fetchone()
            if not saved or saved[0]!=str(records):raise ValueError("Staged extraction database is not bound to this input folder")
    # Apply the existing ingestion engine in memory only; never change ingest.py.
    files=list(records.iterdir())
    if not files:raise ValueError('No records')
    for path in files:
        if path.is_symlink() or not path.is_file() or BLOCK.search(path.name):raise ValueError('Invalid or evaluation-like input')
        validate_mixed(path)
    old_units=ingest.units;old_supported=ingest.SUPPORTED
    def units(path,enable_ocr,lang):
        if path.suffix.lower()=='.eml':yield from email_units(path)
        else:yield from old_units(path,enable_ocr,lang)
    try:
        ingest.units=units;ingest.SUPPORTED=set(old_supported)|{'.eml'}
        with closing(ingest.connect(db)) as c:return ingest.ingest(c,records,True,'eng')
    finally:ingest.units=old_units;ingest.SUPPORTED=old_supported


def coverage_appendix(db):
    # The integrated inventory retains metadata locators; expose coverage notes explicitly.
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        rows=c.execute("SELECT d.path,u.locator,u.text FROM units u JOIN documents d ON u.doc_id=d.id WHERE d.present=1 AND u.method='metadata' AND u.locator NOT LIKE 'paragraph:%/list-marker' ORDER BY d.path,u.locator").fetchall()
    def safe(x):return str(x).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('`','&#96;').replace('\n',' / ')
    return '\n\n## Format coverage notes\n\n'+('\n'.join(f'- {safe(p)} · {safe(l)}: {safe(t)}' for p,l,t in rows) or 'No metadata coverage notes emitted; this is not a completeness certification.')+'\n\nMixed-format screening does not automatically reconcile transactions, validate statutory compliance or establish missing records. Office formulas are not recalculated; non-PDF classification remains unresolved in the existing classifier.\n'


class Workspace:
    def __init__(self, root=ROOT):
        self.root=Path(root).resolve(); self.base=self.root/'lexaudit_runs_v320'; self.base.mkdir(exist_ok=True)
        if self.base.is_symlink(): raise ValueError('Run directory must not be a symlink')
        self.token=secrets.token_urlsafe(32); self.lock=threading.RLock(); self.jobs={}
    def new(self, mode, confirmed, hypothetical=False, database=None):
        if mode not in MODES or confirmed is not True: raise ValueError('Select a route and confirm synthetic records only')
        if type(hypothetical) is not bool: raise ValueError('Invalid checklist setting')
        if hypothetical and mode!='semantic': raise ValueError('Checklist only supported on semantic route')
        db=existing_db(self.root,database) if mode=='database' else None
        with self.lock:
            if any(j['state'] in ('uploading','queued','ingesting','reporting') for j in self.jobs.values()): raise ValueError('Another investigation is active; finish or discard it first')
            jid=secrets.token_hex(12); folder=self.base/jid; folder.mkdir(); (folder/'records').mkdir()
            j={'id':jid,'mode':mode,'state':'uploading','hypothetical':hypothetical,'files':[],'bytes':0,'summary':{},'message':'Ready for input','folder':folder,'db':db or folder/'evidence.sqlite','uploading_file':False}
            self.jobs[jid]=j
            return jid
    def get(self,jid):
        if jid not in self.jobs: raise ValueError('Unknown investigation in this session')
        return self.jobs[jid]
    def upload(self,jid,name,length,stream):
        with self.lock:
            j=self.get(jid)
            if j['state']!='uploading' or j['uploading_file'] or j['mode']=='database': raise ValueError('Upload not available')
            name=name_ok(name,Path(name).suffix.lower() if j['mode']=='mixed' else '.pdf' if j['mode']=='pdf' else '.json')
            if j['mode']=='mixed' and Path(name).suffix.lower() not in MIXED: raise ValueError('Unsupported mixed-format file')
            if Path(name).suffix.lower()=='.eml' and length>EMAIL_LIMIT: raise ValueError('Email exceeds 32 MiB limit')
            if length<=0 or length>LIMIT or j['bytes']+length>TOTAL or len(j['files'])>=500: raise ValueError('Upload limit exceeded')
            if j['mode']=='semantic' and (j['files'] or length>32*1024**2): raise ValueError('Upload exactly one evidence JSON, up to 32 MiB')
            if name.casefold() in {x.casefold() for x in j['files']}: raise ValueError('Duplicate file name; rename the copy explicitly')
            target=j['folder']/'records'/name; j['uploading_file']=True
        created=False
        try:
            with target.open('xb') as f:
                created=True
                remaining=length
                while remaining:
                    block=stream.read(min(1024**2,remaining))
                    if not block: raise ValueError('Incomplete upload')
                    f.write(block); remaining-=len(block)
            if j['mode']=='pdf':
                with target.open('rb') as f:
                    if not f.read(5)==b'%PDF-': raise ValueError('File does not have a PDF header')
            elif j['mode']=='mixed':
                validate_mixed(target)
            else:
                with target.open(encoding='utf-8') as f: data=json.load(f)
                if not isinstance(data,list): raise ValueError('Expected a semantic evidence export (JSON array)')
            with self.lock:
                j['files'].append(name);j['bytes']+=length
        except Exception:
            if created: target.unlink(missing_ok=True)
            raise
        finally:
            with self.lock:j['uploading_file']=False
    def discard(self,jid):
        with self.lock:
            j=self.get(jid)
            if j['state']!='uploading' or j['uploading_file']: raise ValueError('Only unfinished uploads can be discarded')
            # Preserve staged copies, not originals; no recursive deletion.
            j['state']='discarded';j['message']='Input abandoned; staged copies retained in run folder'
    def start(self,jid):
        with self.lock:
            j=self.get(jid)
            if j['state']!='uploading' or j['uploading_file']: raise ValueError('Investigation is not ready')
            if j['mode']!='database' and not j['files']: raise ValueError('Select input files first')
            j['state']='queued';j['message']='Preparing investigation'
        threading.Thread(target=self.run,args=(jid,),daemon=True).start()
    def change(self,j,state,message):
        with self.lock:j['state']=state;j['message']=message
    def command(self,j,args,label):
        log=j['folder']/(label+'.log')
        with log.open('xb') as f:
            result=subprocess.run([sys.executable,'-u',*map(str,args)],cwd=self.root,stdout=f,stderr=subprocess.STDOUT,check=False)
        output=log.read_text(encoding='utf-8',errors='replace')
        if result.returncode!=0: raise RuntimeError(f'{label} stopped (exit {result.returncode}). See log in run folder.\n'+output[-2000:])
        # Existing tools print a JSON summary, optionally with banner and saved path.
        for m in re.finditer(r'(?m)^\{',output):
            try:
                obj,_=json.JSONDecoder().raw_decode(output[m.start():]);return obj
            except ValueError: pass
        raise RuntimeError(label+' did not return a JSON summary; inspect its log')
    def run(self,jid):
        j=self.get(jid)
        try:
            report=j['folder']/'investigation.md'
            if j['mode'] in ('pdf','mixed'):
                self.change(j,'ingesting','Extracting local text and OCRing pages where needed. Counts update as files and source units are indexed.')
                s=self.command(j,([self.root/'lexaudit_app_v320.py','mixed-ingest','--db',j['db'],'--records',j['folder']/'records','--confirm-synthetic']+(['--resume-extraction'] if j.get('reuse_extraction') else []) if j['mode']=='mixed' else [self.root/'ingest.py','--db',j['db'],'ingest',j['folder']/'records','--ocr']),'ingestion')
                with self.lock:j['summary']={'ingestion':s}
                if s.get('files')!=len(j['files']) or any(k not in ('complete','review') for k in s.get('document_status',{})):
                    raise RuntimeError('Ingestion incomplete; review extraction log before analysis')
            self.change(j,'reporting','Building evidence-backed investigative report')
            if j['mode']=='mixed':
                s=self.command(j,[self.root/'document_intelligence_v314.py','run','--db',j['db'],'--output',j['folder']/'inventory','--confirm-synthetic'],'reporting')
                text=(j['folder']/'inventory'/'review.md').read_text(encoding='utf-8')
                with report.open('x',encoding='utf-8') as f:f.write(text+coverage_appendix(j['db']))
            elif j['mode'] in ('pdf','database'):
                args=['scan','--db',j['db']]
            else:
                args=['semantic','--input',j['folder']/'records'/j['files'][0]]
                if j['hypothetical']:args.append('--hypothetical-louisiana')
            if j['mode']!='mixed':s=self.command(j,[self.root/'investigation_report_v260.py',*args,'--output',report,'--confirm-synthetic'],'reporting')
            if not report.is_file() or not report.stat().st_size:raise RuntimeError('Report missing or empty')
            with self.lock:j['summary']['report']=s
            self.change(j,'complete','Report generated. Review limitations and source evidence before relying on findings.')
        except Exception as e:self.change(j,'failed',str(e))
        finally:
            with self.lock:
                info=self.status(jid)
                (j['folder']/'run_status.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
    def status(self,jid):
        with self.lock:
            j=self.get(jid)
            result={k:j[k] for k in ('id','mode','state','files','bytes','message','summary')}
            result['folder']=str(j['folder']);result['report_ready']=j['state']=='complete'
            if j['mode'] in ('pdf','mixed') and j['state']=='ingesting':result['progress']=database_progress(j['db'])
            return result
    def report(self,jid):
        with self.lock:
            j=self.get(jid)
            if j['state']!='complete':raise ValueError('Report not available')
            return (j['folder']/'investigation.md').read_bytes()

HTML = r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LexAudit | Local workbench</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f8;color:#202c3c;font:15px/1.55 -apple-system,BlinkMacSystemFont,Arial,sans-serif}header{background:#182c43;color:white;padding:22px max(24px,calc((100% - 1100px)/2))}header small{color:#b9c9db}h1{font-size:28px;margin:4px 0}main{max-width:1100px;margin:24px auto;padding:0 20px}h2{font-size:19px;margin:0 0 14px}h3{font-size:15px;margin:0 0 6px}p{margin:8px 0}section{background:white;border:1px solid #dbe2ea;border-radius:12px;padding:20px;margin:16px 0}.notice{border-left:4px solid #a76d18;background:#fff8eb;padding:12px;margin:0 0 18px}.routes{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.route{display:block;border:1px solid #c8d4e1;border-radius:8px;padding:13px;cursor:pointer}.route:has(input:checked){border:2px solid #2f608a;background:#eff6fc;padding:12px}.route small{display:block;color:#4d6175;margin-top:6px}input[type=file],input[type=text]{width:100%;border:1px solid #c8d4e1;padding:12px;border-radius:6px}button{font:inherit;cursor:pointer;padding:10px 18px;border-radius:6px;border:1px solid #2d5276;color:white;background:#24496d}button.secondary{background:white;color:#24496d}button:disabled{opacity:.5;cursor:default}.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}.stat{background:#f3f6fa;padding:12px;border-radius:8px}.stat strong{display:block;font-size:23px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.55 ui-monospace,monospace;background:#f5f7fa;padding:14px;border-radius:6px;max-height:500px;overflow:auto}label{display:block;margin:10px 0}small,.muted{color:#576b80}progress{width:100%;height:14px}#state{font-weight:700;text-transform:capitalize}#error{color:#9d341c;white-space:pre-wrap}#folder{overflow-wrap:anywhere}.hidden,[hidden]{display:none!important}@media(max-width:700px){.routes{grid-template-columns:1fr}section{padding:14px}}
</style><header><small>LEXAUDIT · LOCAL DEVELOPMENT</small><h1>Records investigation workbench</h1><small>V3.2 alpha · offline analysis · synthetic testing only</small></header><main>
<div class="notice"><strong>Prototype boundaries:</strong> use only synthetic records. Mixed records produce an evidence inventory and review queue, not completed reconciliation or compliance analysis. The separate scan route recognizes four benchmark transaction layouts. Email attachments, HTML-only bodies and advanced Office content require review. No bank settlement, legal violation, production completeness or intentional concealment is certified.</div>
<section><h2>1. Select investigation input</h2><div class="routes">
<label class="route"><input type="radio" name="route" value="pdf"> <strong>New scanned PDFs</strong><small>Upload synthetic PDF copies, run OCR and reconcile supported transaction layouts.</small></label>
<label class="route"><input type="radio" name="route" value="mixed" checked> <strong>New mixed-format records</strong><small>PDF, Word (.docx), Excel (.xlsx), CSV, text and email (.eml). Evidence inventory and review only.</small></label>
<label class="route"><input type="radio" name="route" value="database"> <strong>Existing OCR database</strong><small>Reuse a project SQLite database; skip OCR.</small></label>
<label class="route"><input type="radio" name="route" value="semantic"> <strong>Existing evidence export</strong><small>Import a previously extracted semantic JSON for investigative and compliance screening.</small></label></div>
<div id="fileArea"><label for="files" id="fileLabel">Select synthetic PDF files</label><input id="files" type="file" accept=".pdf" multiple><p id="fileInfo" class="muted">No files selected.</p></div>
<div id="dbArea" hidden><label for="db">Database filename (in your project folder)</label><input id="db" type="text" value="scan_anomaly_ocr_v255.sqlite" autocomplete="off"></div>
<label id="lawArea" hidden><input id="law" type="checkbox"> Apply hypothetical Louisiana public records checklist (research screening only)</label>
<label><input id="confirm" type="checkbox"> I confirm these are entirely synthetic test records, not actual client or public records, and contain no answer keys.</label>
<div class="actions"><button id="start">Start investigation</button><button id="reset" class="secondary" hidden>New investigation</button></div><p id="error" role="alert"></p></section>
<section><h2>2. Processing status</h2><p id="state">Not started</p><progress id="bar" hidden></progress><p id="message" aria-live="polite">Select an input route to begin.</p><div class="stats" id="stats"></div><p class="muted" id="folder"></p></section>
<section><h2>3. Investigative report</h2><p class="muted">Source references, candidate discrepancies, follow-up requests and limitations appear in the report. No requests are sent.</p><div class="actions"><button id="download" disabled>Download report (.md)</button><button id="copy" class="secondary" disabled>Copy report</button></div><pre id="preview">No report generated yet.</pre></section>
<p class="muted">Files remain in the local project run directory. Keep the Terminal launcher open while processing. Stop it with Control+C only after the job finishes. This prototype does not resume interrupted browser jobs.</p></main>
<script>
'use strict'; const TOKEN='__TOKEN__';const $=id=>document.getElementById(id);let jid=null,timer=null,busy=false,reportText='';
const route=()=>document.querySelector('input[name=route]:checked').value;
function sync(){const r=route();$('dbArea').hidden=r!=='database';$('fileArea').hidden=r==='database';$('lawArea').hidden=r!=='semantic';$('files').accept=r==='mixed'?'.pdf,.docx,.xlsx,.csv,.txt,.eml':r==='pdf'?'.pdf':'.json';$('files').multiple=r==='pdf'||r==='mixed';$('fileLabel').textContent=r==='mixed'?'Select synthetic mixed-format files':r==='pdf'?'Select synthetic PDF files':'Select existing semantic evidence JSON';$('files').value='';$('fileInfo').textContent='No files selected.';}
document.querySelectorAll('input[name=route]').forEach(x=>x.onchange=sync);$('files').onchange=()=>{$('fileInfo').textContent=`${$('files').files.length} selected · ${(Array.from($('files').files).reduce((s,f)=>s+f.size,0)/1e6).toFixed(2)} MB`};
async function api(path,method='GET',body=null,headers={}){const opts={method,headers:{'X-LexAudit-Token':TOKEN,...headers},cache:'no-store'};if(body!==null)opts.body=body;const r=await fetch(path,opts);const data=await r.json();if(!r.ok)throw Error(data.error||'Request failed');return data;}
function post(path,obj){return api(path,'POST',JSON.stringify(obj),{'Content-Type':'application/json'});}
function lock(yes){busy=yes;$('start').disabled=yes;for(const x of document.querySelectorAll('input'))x.disabled=yes;}
function showStats(s){const map={'documents':'Documents','pages':'Pages','transaction_groups':'Transactions','consistent_transaction_groups':'Consistent groups','review_transaction_groups':'Review groups','review_source_page_references':'Source references','chunks':'Evidence chunks','request_bundles':'Follow-up bundles','files_seen':'Files seen','files_finished':'Files finished','stored_units':'Stored units','model_calls':'Model calls','units':'Extraction units','classification_candidates':'Classification candidates','unresolved_classifications':'Unresolved classifications','unresolved_mentions':'Unresolved mentions','contextual_role_candidates':'Role candidates','review_bundles':'Review bundles','priority_review_bundles':'Priority review bundles','shared_identifier_groups':'Shared reference groups'};$('stats').replaceChildren();for(const [k,v] of Object.entries(s)){if(!(k in map))continue;const d=document.createElement('div');d.className='stat';const n=document.createElement('strong');n.textContent=v;d.append(n,document.createTextNode(map[k]));$('stats').append(d);}}
let polling=false, pollFailures=0;
async function poll(){if(polling||!jid)return;polling=true;try{const s=await api('/status/'+jid);$('state').textContent=s.state;$('message').textContent=s.message;$('folder').textContent=s.folder;showStats((s.summary||{}).report||s.progress||{});if(s.state==='complete'||s.state==='failed'){if(s.state==='complete'){const r=await fetch('/report/'+jid,{headers:{'X-LexAudit-Token':TOKEN}});if(!r.ok)throw Error('Report unavailable');reportText=await r.text();$('preview').textContent=reportText;$('download').disabled=false;$('copy').disabled=false;}clearInterval(timer);$('bar').hidden=true;$('reset').hidden=false;}pollFailures=0;$('error').textContent=s.state==='failed'?s.message:'';}catch(e){pollFailures++;$('error').textContent='Status connection interrupted; retrying ('+pollFailures+'). Processing may still be running. '+e.message;if(pollFailures>=20){clearInterval(timer);$('error').textContent='Unable to reconnect. Server session may be unavailable. '+e.message;$('reset').hidden=false;}}finally{polling=false;}}

$('start').onclick=async()=>{if(busy)return;$('error').textContent='';const r=route(),fs=Array.from($('files').files);if(!$('confirm').checked|| (r!=='database'&&!fs.length)){ $('error').textContent='Select input and confirm synthetic records only.';return;}lock(true);$('bar').hidden=false;try{const j=await post('/new',{mode:r,confirmed:true,hypothetical:r==='semantic'&&$('law').checked,database:r==='database'?$('db').value:null});jid=j.id;pollFailures=0;for(let i=0;r!=='database'&&i<fs.length;i++){$('state').textContent='Copying input';$('message').textContent=`Copying file ${i+1} of ${fs.length}: ${fs[i].name}`;await api('/upload/'+jid,'POST',fs[i],{'X-File-Name':encodeURIComponent(fs[i].name),'Content-Type':'application/octet-stream'});}await post('/start/'+jid,{});await poll();if(!$('bar').hidden)timer=setInterval(poll,1600);}catch(e){$('error').textContent=e.message;$('bar').hidden=true;if(jid){try{await post('/discard/'+jid,{});}catch(_){}}lock(false);}};
$('reset').onclick=()=>{clearInterval(timer);jid=null;reportText='';$('preview').textContent='No report generated yet.';$('download').disabled=true;$('copy').disabled=true;$('reset').hidden=true;$('state').textContent='Not started';$('message').textContent='Select an input route to begin.';$('folder').textContent='';$('error').textContent='';$('stats').replaceChildren();$('confirm').checked=false;lock(false);sync();};
$('download').onclick=()=>{const url=URL.createObjectURL(new Blob([reportText],{type:'text/markdown;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='lexaudit_investigation_'+jid+'.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText(reportText);$('message').textContent='Report copied.';}catch(e){$('error').textContent='Clipboard unavailable; use Download report instead.';}};
sync();
</script></html>'''


def handler(workspace):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send_data(self,status,body,ctype):
            self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");self.end_headers();self.wfile.write(body)
        def js(self,status,obj):self.send_data(status,json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8')
        def dispatch(self,method):
            try:
                origin=f'http://127.0.0.1:{self.server.server_port}'
                if self.headers.get('Host')!=origin[7:] or self.headers.get('Origin',origin)!=origin or self.headers.get('Sec-Fetch-Site')=='cross-site':self.js(403,{'error':'Local origin required'});return
                path=urlsplit(self.path).path
                if path=='/' and method=='GET':self.send_data(200,HTML.replace('__TOKEN__',workspace.token).encode(),'text/html; charset=utf-8');return
                if not secrets.compare_digest(self.headers.get('X-LexAudit-Token',''),workspace.token):self.js(403,{'error':'Session token required'});return
                if method=='GET':
                    if path.startswith('/status/'):self.js(200,workspace.status(path.split('/')[-1]));return
                    if path.startswith('/report/'):self.send_data(200,workspace.report(path.split('/')[-1]),'text/plain; charset=utf-8');return
                if method=='POST':
                    if self.headers.get('Transfer-Encoding'):raise ValueError('Chunked upload not supported')
                    length=int(self.headers.get('Content-Length','0'))
                    if length<0:raise ValueError('Invalid content length')
                    if path.startswith('/upload/'):
                        workspace.upload(path.split('/')[-1],unquote(self.headers.get('X-File-Name','')),length,self.rfile);self.js(200,{'ok':True});return
                    if length>65536:raise ValueError('Request too large')
                    payload=json.loads(self.rfile.read(length) or b'{}')
                    if path=='/new':self.js(200,{'id':workspace.new(payload.get('mode'),payload.get('confirmed'),payload.get('hypothetical',False),payload.get('database'))});return
                    if path.startswith('/start/'):workspace.start(path.split('/')[-1]);self.js(200,{'ok':True});return
                    if path.startswith('/discard/'):workspace.discard(path.split('/')[-1]);self.js(200,{'ok':True});return
                self.js(404,{'error':'Unknown route'})
            except (ValueError,OSError,TypeError,KeyError) as e:self.js(400,{'error':str(e)})
        def do_GET(self):self.dispatch('GET')
        def do_POST(self):self.dispatch('POST')
    return Handler


class Tests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.w=Workspace(self.root)
    def tearDown(self):self.tmp.cleanup()
    def test_confirmation(self):self.assertRaises(ValueError,self.w.new,'pdf',False)
    def test_path(self):
        for n in ('../x.pdf','a/b.pdf','a\\b.pdf','ground_truth.pdf','x.docx'):self.assertRaises(ValueError,name_ok,n,'.pdf')
    def test_database(self):
        p=self.root/'a.sqlite';p.touch();self.assertEqual(existing_db(self.root,'a.sqlite'),p.resolve());self.assertRaises(ValueError,existing_db,self.root,'../a.sqlite')
    def test_upload(self):
        import io
        j=self.w.new('pdf',True);self.w.upload(j,'a.pdf',5,io.BytesIO(b'%PDF-'));self.assertEqual(self.w.status(j)['bytes'],5);self.assertRaises(ValueError,self.w.upload,j,'A.pdf',5,io.BytesIO(b'%PDF-'))
    def test_bad_upload(self):
        import io
        j=self.w.new('pdf',True);self.assertRaises(ValueError,self.w.upload,j,'a.pdf',5,io.BytesIO(b'xxxxx'));self.assertEqual(self.w.status(j)['files'],[]);self.assertFalse((self.w.get(j)['folder']/'records'/'a.pdf').exists())
    def test_no_parallel(self):
        j=self.w.new('pdf',True);self.assertRaises(ValueError,self.w.new,'semantic',True);self.w.discard(j);self.w.new('semantic',True)
    def test_no_early_report(self):
        j=self.w.new('pdf',True);self.assertRaises(ValueError,self.w.report,j);self.assertRaises(ValueError,self.w.start,j)
    def test_checklist_scope(self):self.assertRaises(ValueError,self.w.new,'pdf',True,True)
    def test_mixed_upload(self):
        import io
        j=self.w.new('mixed',True)
        for name,body in [('a.txt',b'SYNTHETIC TEST RECORD'),('b.csv',b'ID,Amount\nLX-1,12'),('c.eml',b'Subject: Synthetic record\n\nText')]:
            self.w.upload(j,name,len(body),io.BytesIO(body))
        self.assertEqual(len(self.w.status(j)['files']),3)
        self.assertRaises(ValueError,self.w.upload,j,'bad.exe',1,io.BytesIO(b'x'))
        self.assertRaises(ValueError,self.w.upload,j,'answer_key.txt',1,io.BytesIO(b'x'))
    def test_mixed_office_validation(self):
        import io
        j=self.w.new('mixed',True);self.assertRaises(ValueError,self.w.upload,j,'bad.docx',4,io.BytesIO(b'nope'))
        self.assertFalse((self.w.get(j)['folder']/'records'/'bad.docx').exists())
    def test_email_parts(self):
        from email.message import EmailMessage
        msg=EmailMessage();msg['Subject']='Synthetic test LX-1';msg.set_content('Invoice LX-1');msg.add_attachment(b'payload',maintype='application',subtype='octet-stream',filename='a.bin')
        p=self.root/'a.eml';p.write_bytes(msg.as_bytes());units=list(email_units(p))
        self.assertTrue(any(m=='native' and 'Invoice LX-1' in t for _,m,_,t in units));self.assertTrue(any(m=='metadata' and 'a.bin' in t for _,m,_,t in units));self.assertFalse(any('payload' in t for _,_,_,t in units))
    def test_email_html_not_rendered(self):
        from email.message import EmailMessage
        msg=EmailMessage();msg['Subject']='Synthetic test';msg.set_content('<html><img src="https://invalid.example/a"></html>',subtype='html');p=self.root/'a.eml';p.write_bytes(msg.as_bytes());units=list(email_units(p));self.assertTrue(any('Unextracted MIME part' in t for _,_,_,t in units));self.assertFalse(any('invalid.example' in t for _,_,_,t in units))
    def test_mixed_checklist_scope(self):self.assertRaises(ValueError,self.w.new,'mixed',True,True)
    def test_http_auth(self):
        import urllib.request,urllib.error
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(self.w));th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
        try:
            u=f'http://127.0.0.1:{server.server_port}'
            with urllib.request.urlopen(u) as r:self.assertIn(self.w.token,r.read().decode())
            with self.assertRaises(urllib.error.HTTPError) as c:urllib.request.urlopen(u+'/status/x')
            self.assertEqual(c.exception.code,403)
        finally:server.shutdown();server.server_close();th.join()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=('serve','self-test','mixed-ingest'));p.add_argument('--no-browser',action='store_true');p.add_argument('--db',type=Path);p.add_argument('--records',type=Path);p.add_argument('--confirm-synthetic',action='store_true');p.add_argument('--resume-extraction',action='store_true',help='Reindex only a database explicitly bound to this input directory');a=p.parse_args()
    if a.command=='mixed-ingest':
        if not a.confirm_synthetic or not a.db or not a.records:p.error('Mixed ingestion requires database, records and synthetic confirmation')
        print(json.dumps(mixed_ingest(a.db,a.records,resume_extraction=a.resume_extraction),indent=2));return 0
    if a.command=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    missing=[n for n in ('ingest.py','investigation_report_v260.py','reconcile_scans_v254.py','document_intelligence_v314.py','evidence_inventory_v310.py','classify_records_v311.py','contextual_mentions_v312.py','relationship_candidates_v313.py') if not (ROOT/n).is_file()]
    if missing:p.error('Move this script to your existing project folder. Missing: '+', '.join(missing))
    w=Workspace();srv=ThreadingHTTPServer(('127.0.0.1',0),handler(w));url=f'http://127.0.0.1:{srv.server_port}'
    print('LexAudit '+VERSION+' | synthetic development only | no model calls',flush=True);print('Open in your browser: '+url,flush=True);print('Keep this Terminal open. Control+C stops the local server.',flush=True)
    if not a.no_browser:threading.Thread(target=webbrowser.open,args=(url,),daemon=True).start()
    try:srv.serve_forever()
    except KeyboardInterrupt:print('\nLocal server stopped. Existing run files retained.')
    finally:srv.server_close()
    return 0
if __name__=='__main__':raise SystemExit(main())
