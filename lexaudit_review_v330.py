"""LexAudit V3.3 alpha: read-only review companion for a completed V3.2 mixed run.
Synthetic records only. No model calls, new ingestion, or reconciliation approvals.
"""
import argparse, hashlib, json, re, secrets, sqlite3, tempfile, unittest, webbrowser, threading
from contextlib import closing
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def text_hash(s):return hashlib.sha256(s.encode()).hexdigest()

def require(ok,msg):
    if not ok:raise ValueError(msg)

def load_run(root,run_id):
    require(isinstance(run_id,str) and re.fullmatch(r'[0-9a-f]{24}',run_id),'Invalid run identifier')
    base=root.resolve()/'lexaudit_runs_v320'; folder=base/run_id
    require(not base.is_symlink() and not folder.is_symlink() and folder.is_dir(),'V3.2 run folder not found')
    def file_at(relative):
        p=folder/relative
        require(p.is_file() and p.resolve().is_relative_to(folder.resolve()) and not p.is_symlink(),'Missing or unsafe run file: '+relative)
        return p
    status=json.loads(file_at('run_status.json').read_text(encoding='utf-8'))
    require(status.get('id')==run_id and status.get('mode')=='mixed' and status.get('state')=='complete','Select a completed mixed-format investigation')
    ep=file_at('inventory/evidence.json'); raw=ep.read_bytes(); data=json.loads(raw)
    require(data.get('synthetic_operator_attestation') is True,'Synthetic attestation absent')
    docs=data['components']['inventory']['documents']; cls={x['document_id']:x['classification_hint'] for x in data['components']['classification']['documents']}
    records=folder/'records';require(records.is_dir() and not records.is_symlink(),'Source records unavailable')
    with closing(sqlite3.connect(file_at('evidence.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as c:
        dbdocs={str(i):(p,h) for i,p,h in c.execute('SELECT id,path,sha256 FROM documents WHERE present=1')}
        units={(str(i),l):t for i,l,t in c.execute('SELECT u.doc_id,u.locator,u.text FROM units u JOIN documents d ON u.doc_id=d.id WHERE d.present=1')}
    require(len(docs)==len(dbdocs) and set(str(d['id']) for d in docs)==set(dbdocs),'Document inventory mismatch')
    result={};used=set()
    for d in docs:
        i=str(d['id']); p=records/d['path'];require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(records.resolve()),'Source missing or unsafe')
        require(dbdocs[i]==(d['path'],d['sha256']) and digest(p)==d['sha256'],'Source hash mismatch: '+d['path'])
        us=[]
        for u in d['units']:
            key=(i,u['locator']);require(key in units and key not in used,'Extraction inventory mismatch');used.add(key)
            t=units[key];require(text_hash(t)==u['text_sha256'],'Extracted text changed: '+d['path'])
            us.append({'locator':u['locator'],'method':u['method'],'status':u['status'],'text':t})
        result[i]={'path':d['path'],'classification':cls[d['id']],'status':d['status'],'units':us}
    require(used==set(units),'Extra extraction units detected')
    q=data['review_queue'];require(len(q)==data['summary']['review_bundles'],'Queue count mismatch')
    ids=set()
    for item in q:
        rid=item['review_id'];require(rid not in ids and isinstance(rid,str),'Duplicate review ID');ids.add(rid)
        require(all(str(i) in result for i in item['document_ids']),'Unknown review source')
        for e in item['evidence']:
            s=e.get('line_context') or e.get('mention') or e.get('evidence') or e
            if 'quote' in s:
                i=str(e.get('document_id',item['document_ids'][0])); key=(i,e.get('locator'))
                require(key in units and type(s['start']) is int and type(s['end']) is int and 0<=s['start']<s['end']<=len(units[key]) and units[key][s['start']:s['end']]==s['quote'],'Review quotation mismatch: '+rid)
    return {'run_id':run_id,'inventory_sha256':hashlib.sha256(raw).hexdigest(),'summary':data['summary'],'queue':q,'documents':result,'scope':data['scope']}

def find_runs(root):
    base=root/'lexaudit_runs_v320'
    if not base.is_dir() or base.is_symlink():return []
    out=[]
    for p in base.iterdir():
        if not re.fullmatch(r'[0-9a-f]{24}',p.name) or p.is_symlink():continue
        try:
            s=json.loads((p/'run_status.json').read_text());
            if s.get('state')=='complete' and s.get('mode')=='mixed' and s.get('id')==p.name:out.append((p.stat().st_mtime,p.name))
        except (OSError,ValueError):pass
    return [i for _,i in sorted(out,reverse=True)]

HTML=r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LexAudit | Evidence review</title><style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f8;color:#24354a;font:15px/1.5 -apple-system,BlinkMacSystemFont,Arial,sans-serif}header{background:#182c43;color:#fff;padding:22px max(20px,calc((100% - 1280px)/2))}header small{color:#b9c9db}h1{margin:3px 0;font-size:26px}main{max-width:1280px;margin:20px auto;padding:0 20px}section{background:white;border:1px solid #dbe2ea;border-radius:10px;padding:18px;margin:12px 0}.notice{border-left:4px solid #a76d18;background:#fff8eb;padding:12px}.grid{display:grid;grid-template-columns:minmax(240px,1fr) minmax(0,2fr);gap:14px}.queue{max-height:65vh;overflow:auto}.item{width:100%;text-align:left;margin:5px 0;background:white;color:#24354a;border:1px solid #ccd7e2}.item.selected{background:#eaf2fa;border-color:#315b82}button,select,input,textarea{font:inherit;border:1px solid #c5d1df;border-radius:6px;padding:9px}button{cursor:pointer;background:#24496d;color:#fff}button.secondary{background:white;color:#24496d}input,select,textarea{max-width:100%}textarea{width:100%;min-height:100px}label{display:block;margin:10px 0 4px}.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f7fa;padding:12px;border-radius:6px;max-height:360px;overflow:auto;font:13px/1.55 ui-monospace,monospace}small,.muted{color:#52677c}h2{font-size:18px;margin:0 0 10px}h3{font-size:16px;margin:10px 0}.metric{font-size:24px;font-weight:bold}#err{color:#a32d24}[hidden]{display:none!important}@media(max-width:750px){.grid{grid-template-columns:1fr}.queue{max-height:300px}}
</style><header><small>LEXAUDIT · LOCAL DEVELOPMENT</small><h1>Evidence review dashboard</h1><small>V3.3 alpha · synthetic records only · no model calls</small></header><main><p class="notice">Review candidates, not findings of wrongdoing. Notes do not approve facts, relationships, reconciliations or legal conclusions. Original records and reports remain unchanged.</p><section><div id="summary" class="row">Loading verified evidence…</div><p id="err" role="alert"></p><div class="row"><button id="save" disabled>Save review draft (.json)</button><label>Resume saved draft <input id="resume" type="file" accept=".json" disabled></label><span id="msg" aria-live="polite"></span></div></section><div class="grid"><section><h2>Review queue</h2><label for="filter">Filter</label><select id="filter"><option value="all">All bundles</option><option value="open">Unreviewed</option><option value="priority">Priority 1</option><option value="noted">With review notes</option></select><label for="search">Search source or topic</label><input id="search" placeholder="Invoice, reference, filename…"><p class="muted" id="count"></p><div id="queue" class="queue"></div></section><section><h2 id="title">Select a review bundle</h2><p id="instruction"></p><div id="detail" hidden><h3>Source excerpts</h3><div id="quotes"></div><h3>Extracted source text</h3><p class="muted">This is extracted text, not a rendered original document. OCR and Office extraction may be incomplete.</p><label for="doc">Document</label><select id="doc"></select><label for="unit">Page / extraction unit</label><select id="unit"></select><pre id="source"></pre><h3>Review notes</h3><label for="decision">Review status (does not approve evidence)</label><select id="decision"><option value="unreviewed">Unreviewed</option><option value="needs_followup">Needs follow-up</option><option value="needs_source_review">Needs original-source review</option><option value="reviewed_notes">Reviewed — notes only</option></select><label for="notes">Notes</label><textarea id="notes" maxlength="8000" placeholder="Your observations or follow-up questions…"></textarea></div></section></div><p class="muted">Drafts are saved by downloading a JSON file. Save before closing the browser. Drafts do not modify the investigation or evidence database.</p></main><script>
'use strict';const T='__TOKEN__',$=id=>document.getElementById(id);let data=null,current=null,notes={};const states=['unreviewed','needs_followup','needs_source_review','reviewed_notes'];const nice=s=>s.replaceAll('_',' ');function node(tag,text){const x=document.createElement(tag);x.textContent=text;return x}function setmsg(t){$('msg').textContent=t}function persist(){if(!current)return;const v={status:$('decision').value,notes:$('notes').value};if(v.status==='unreviewed'&&!v.notes)delete notes[current.review_id];else notes[current.review_id]=v}function showQueue(){if(!data)return;let term=$('search').value.toLowerCase(),f=$('filter').value;let q=data.queue.filter(x=>{let n=notes[x.review_id];return (f==='all'||f==='open'&&(!n||n.status==='unreviewed')||f==='priority'&&x.priority===1||f==='noted'&&n&&n.notes)&&(nice(x.kind)+' '+x.review_id+' '+x.document_ids.map(i=>data.documents[i].path).join(' ')+' '+x.instruction).toLowerCase().includes(term)});$('queue').replaceChildren();$('count').textContent=q.length+' of '+data.queue.length+' bundles';for(const x of q){let b=node('button',x.review_id+' · '+nice(x.kind)+' · P'+x.priority+(notes[x.review_id]?' · draft':''));b.className='item'+(current===x?' selected':'');b.onclick=()=>select(x);$('queue').append(b)}}function select(x){persist();current=x;$('detail').hidden=false;$('title').textContent=x.review_id+' — '+nice(x.kind);$('instruction').textContent='Priority '+x.priority+' · '+x.instruction;$('quotes').replaceChildren();for(const e of x.evidence){let s=e.line_context||e.mention||e.evidence||e;if(s.quote){let id=e.document_id??x.document_ids[0];$('quotes').append(node('small',(data.documents[id]?.path||'Source')+' · '+(e.locator||'')+' · chars '+s.start+'–'+s.end),node('pre',s.quote))}}if(!$('quotes').childNodes.length)$('quotes').append(node('p','No excerpt for this bundle. Inspect the associated source text.'));$('doc').replaceChildren();for(const i of x.document_ids){let o=node('option',data.documents[i].path+' · '+nice(data.documents[i].classification));o.value=i;$('doc').append(o)}showUnits();let n=notes[x.review_id]||{status:'unreviewed',notes:''};$('decision').value=n.status;$('notes').value=n.notes;showQueue()}function showUnits(){let d=data.documents[$('doc').value];$('unit').replaceChildren();for(let i=0;i<d.units.length;i++){let u=d.units[i],o=node('option',u.locator+' · '+u.method+' · '+u.status);o.value=i;$('unit').append(o)}showSource()}function showSource(){let d=data.documents[$('doc').value],u=d.units[Number($('unit').value)];$('source').textContent=u?u.text:'No extracted units available.'}$('doc').onchange=showUnits;$('unit').onchange=showSource;$('filter').onchange=()=>{persist();showQueue()};$('search').oninput=()=>{persist();showQueue()};$('decision').onchange=()=>{persist();showQueue();setmsg('Unsaved draft changes')};$('notes').oninput=()=>{persist();showQueue();setmsg('Unsaved draft changes')};$('save').onclick=()=>{persist();let draft={version:'3.3-review-draft',run_id:data.run_id,inventory_sha256:data.inventory_sha256,notes,approved_reconciliations:0,approved_relationships:0};let u=URL.createObjectURL(new Blob([JSON.stringify(draft,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download='lexaudit_review_'+data.run_id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);setmsg('Draft download requested.')};$('resume').onchange=async()=>{try{let f=$('resume').files[0];if(!f)return;if(f.size>16*1024*1024)throw Error('Draft too large');let d=JSON.parse(await f.text());if(d.version!=='3.3-review-draft'||d.run_id!==data.run_id||d.inventory_sha256!==data.inventory_sha256||d.approved_reconciliations!==0||d.approved_relationships!==0||!d.notes||Array.isArray(d.notes)||typeof d.notes!=='object')throw Error('Draft does not match this evidence inventory');let allowed=new Set(data.queue.map(x=>x.review_id)),v={};for(const [k,n] of Object.entries(d.notes)){if(!allowed.has(k)||!n||!states.includes(n.status)||typeof n.notes!=='string'||n.notes.length>8000)throw Error('Invalid review entry');v[k]={status:n.status,notes:n.notes}}let x=current;current=null;notes=v;if(x)select(x);else showQueue();setmsg('Draft restored.')}catch(e){$('err').textContent=e.message}finally{$('resume').value=''}};
fetch('/data',{headers:{'X-LexAudit-Token':T},cache:'no-store'}).then(r=>{if(!r.ok)throw Error('Evidence unavailable');return r.json()}).then(d=>{data=d;$('summary').replaceChildren();for(const [k,v] of [['Documents',d.summary.documents],['Review bundles',d.queue.length],['Priority review',d.summary.priority_review_bundles],['Unresolved mentions',d.summary.unresolved_mentions]]){let b=node('div','');b.append(node('div',v),node('small',k));b.firstChild.className='metric';$('summary').append(b)}$('save').disabled=false;$('resume').disabled=false;showQueue();if(d.queue.length)select(d.queue[0])}).catch(e=>$('err').textContent=e.message);
</script></html>'''

def handler(data,token):
    class H(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            origin=f'http://127.0.0.1:{self.server.server_port}';path=urlsplit(self.path).path
            if self.headers.get('Host')!=origin[7:] or self.headers.get('Origin',origin)!=origin or self.headers.get('Sec-Fetch-Site')=='cross-site':code,body,typ=403,b'Local origin required','text/plain'
            elif path=='/':code,body,typ=200,HTML.replace('__TOKEN__',token).encode(),'text/html; charset=utf-8'
            elif path=='/data' and secrets.compare_digest(self.headers.get('X-LexAudit-Token',''),token):code,body,typ=200,json.dumps(data,ensure_ascii=False).encode(),'application/json; charset=utf-8'
            else:code,body,typ=403,b'Not available','text/plain'
            self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");self.end_headers();self.wfile.write(body)
    return H

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.rid='a'*24;self.folder=self.root/'lexaudit_runs_v320'/self.rid;(self.folder/'records').mkdir(parents=True);(self.folder/'inventory').mkdir();self.p=self.folder/'records'/'synthetic.txt';self.p.write_text('SYNTHETIC TEST RECORD');self.text='SYNTHETIC TEST RECORD $20';self.h=digest(self.p)
        with closing(sqlite3.connect(self.folder/'evidence.sqlite')) as c:
            c.executescript('CREATE TABLE documents(id TEXT,path TEXT,sha256 TEXT,present INT);CREATE TABLE units(doc_id TEXT,locator TEXT,text TEXT);');c.execute('INSERT INTO documents VALUES(?,?,?,1)',('1',self.p.name,self.h));c.execute('INSERT INTO units VALUES(?,?,?)',('1','text:1',self.text));c.commit()
        (self.folder/'run_status.json').write_text(json.dumps({'id':self.rid,'mode':'mixed','state':'complete'}));self.e={'synthetic_operator_attestation':True,'scope':'Synthetic only','summary':{'documents':1,'review_bundles':1,'priority_review_bundles':0,'unresolved_mentions':1},'components':{'inventory':{'documents':[{'id':'1','path':self.p.name,'sha256':self.h,'status':'complete','units':[{'locator':'text:1','method':'native','status':'ok','text_sha256':text_hash(self.text)}]}]},'classification':{'documents':[{'document_id':'1','classification_hint':'unresolved'}]}},'review_queue':[{'review_id':'REV-0001','kind':'unresolved_context','priority':2,'document_ids':['1'],'instruction':'Inspect amount','evidence':[{'document_id':'1','locator':'text:1','mention':{'quote':'$20','start':len(self.text)-3,'end':len(self.text)}}]}]};self.write()
    def write(self):(self.folder/'inventory'/'evidence.json').write_text(json.dumps(self.e))
    def test_load(self):self.assertEqual(load_run(self.root,self.rid)['documents']['1']['units'][0]['text'],self.text)
    def test_latest(self):self.assertEqual(find_runs(self.root),[self.rid])
    def test_path(self):self.assertRaises(ValueError,load_run,self.root,'../x')
    def test_source_tamper(self):self.p.write_text('changed');self.assertRaises(ValueError,load_run,self.root,self.rid)
    def test_quote_tamper(self):self.e['review_queue'][0]['evidence'][0]['mention']['quote']='bad';self.write();self.assertRaises(ValueError,load_run,self.root,self.rid)
    def test_text_tamper(self):
        with closing(sqlite3.connect(self.folder/'evidence.sqlite')) as c:c.execute("UPDATE units SET text='changed'");c.commit()
        self.assertRaises(ValueError,load_run,self.root,self.rid)
    def test_no_write(self):
        p=self.folder/'evidence.sqlite';h=digest(p);load_run(self.root,self.rid);self.assertEqual(digest(p),h)
    def test_http(self):
        import urllib.request,urllib.error
        s=ThreadingHTTPServer(('127.0.0.1',0),handler(load_run(self.root,self.rid),'token'));t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
        try:
            u=f'http://127.0.0.1:{s.server_port}';self.assertIn(b'Evidence review dashboard',urllib.request.urlopen(u).read());
            with self.assertRaises(urllib.error.HTTPError) as c:urllib.request.urlopen(u+'/data')
            self.assertEqual(c.exception.code,403);r=urllib.request.Request(u+'/data',headers={'X-LexAudit-Token':'token'});self.assertEqual(json.load(urllib.request.urlopen(r))['run_id'],self.rid)
        finally:s.shutdown();s.server_close();t.join()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['self-test','serve']);p.add_argument('--run');p.add_argument('--confirm-synthetic',action='store_true');p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if a.command=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    if not a.confirm_synthetic:p.error('Synthetic confirmation required')
    runs=find_runs(ROOT);rid=a.run or (runs[0] if runs else None)
    try:d=load_run(ROOT,rid)
    except (ValueError,OSError,KeyError,sqlite3.Error,TypeError) as e:p.error(str(e))
    s=ThreadingHTTPServer(('127.0.0.1',0),handler(d,secrets.token_urlsafe(32)));u=f'http://127.0.0.1:{s.server_port}';print('Reviewing completed V3.2 run:',rid,flush=True);print('Open in browser:',u,flush=True);print('Keep Terminal open; Control+C stops server.',flush=True)
    if not a.no_browser:threading.Thread(target=webbrowser.open,args=(u,),daemon=True).start()
    try:s.serve_forever()
    except KeyboardInterrupt:pass
    finally:s.server_close()
    return 0
if __name__=='__main__':raise SystemExit(main())
