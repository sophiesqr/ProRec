"""LexAudit V2.1 experimental Dify Cloud connector (synthetic records only)."""
import argparse
import collections
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import unittest
import urllib.error
import urllib.request
import warnings

URL = 'https://api.dify.ai/v1/workflows/run'
VERSION = 'v2.1-connector-1'
VALIDATOR_VERSION = 'v2.1.1-whitespace-only'
MAX_BYTES = 6000  # serialized evidence_batch UTF-8 bytes; not an exact token count
MAX_CHUNKS = 3
CATEGORIES = set('document entity date financial contractual procedural correspondence production approval compliance other'.split())
LEAK = re.compile(r'ground[\s_-]*truth|answer[\s_-]*key|expected[\s_-]*findings|evaluation[\s_-]*rubric|intentional[\s_-]*deficien|master[\s_-]*fact|accidental[\s_-]*QA|revision[\s_-]*log', re.I)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def size(obj):
    return len(dump(obj).encode())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def build_plan(path, workflow_label):
    require(path.is_file(), 'Input database not found.')
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        docs = [dict(r) for r in db.execute('SELECT id,path,sha256,status,present FROM documents ORDER BY path')]
        rows = [dict(r) for r in db.execute('SELECT d.id AS document_id,d.path,d.sha256,d.status AS document_status,d.present,u.locator,u.method,u.status AS unit_status,u.text FROM units u JOIN documents d ON d.id=u.doc_id ORDER BY d.path,u.id')]
    flags = [(d['path'], 'filename') for d in docs if d['present'] and LEAK.search(d['path'])]
    flags += [(r['path'],r['locator']) for r in rows if r['present'] and LEAK.search(r['text'])]
    require(not flags, f'Potential evaluation leakage indicators found ({len(flags)}); manually review input before proceeding.')
    batches, pending = [], []
    excluded = collections.Counter()
    eligible_units = 0
    review_units = 0
    for r in rows:
        if not r['present'] or r['document_status'] not in ('complete','review','partial'):
            excluded['inactive_or_failed_document'] += 1
            continue
        if r['method'] == 'metadata' or r['unit_status'] == 'error' or not r['text'].strip():
            excluded['metadata' if r['method']=='metadata' else 'error_or_empty'] += 1
            continue
        eligible_units += 1
        review_units += r['unit_status'] != 'ok'
        text = r['text']
        offset = 0
        while offset < len(text):
            end = min(offset + 1800, len(text))
            # Prefer splitting at whitespace; no overlap or discarded characters.
            if end < len(text):
                split = max(text.rfind('\n',offset+900,end),text.rfind(' ',offset+900,end))
                if split > offset: end = split+1
            while True:
                chunk = {'chunk_id':'CHUNK-'+digest([r['document_id'],r['sha256'],r['locator'],r['method'],offset,text[offset:end]])[:32],
                         'document_id':r['document_id'],'source_locator':r['locator'],'text':text[offset:end]}
                if size([chunk]) <= MAX_BYTES: break
                end = offset + (end-offset)//2
                require(end>offset,'Unable to fit one character in batch.')
            if pending and (len(pending)>=MAX_CHUNKS or size(pending+[chunk])>MAX_BYTES):
                batches.append(pending); pending=[]
            pending.append(chunk)
            offset=end
    if pending: batches.append(pending)
    signature = digest([VERSION,workflow_label,docs,rows])
    result = [('BATCH-'+digest([signature,i,b])[:32],b) for i,b in enumerate(batches)]
    info = {'present_files':sum(d['present'] for d in docs),'document_status':dict(collections.Counter(d['status'] for d in docs if d['present'])),
            'eligible_units':eligible_units,'eligible_review_units':review_units,'excluded_units':dict(excluded),
            'chunks':sum(len(b) for _,b in result),'batches':len(result),'max_batch_bytes':max((size(b) for _,b in result),default=0),
            'duplicate_groups':sum(n>1 for n in collections.Counter(d['sha256'] for d in docs if d['present'] and d['sha256']).values()),'plan_id':signature}
    return result,info


def exact_keys(obj, keys, label):
    require(type(obj) is dict and set(obj)==set(keys.split()),f'{label}: unexpected or missing fields')


def quote_match(quote, source):
    # Exact first. Otherwise normalize only runs of whitespace, preserving all
    # non-whitespace characters and the original source span.
    start = source.find(quote)
    if start >= 0:
        return 'exact', start, start + len(quote)
    parts = re.split(r'\s+', quote.strip())
    pattern = r'\s+'.join(re.escape(part) for part in parts)
    match = re.search(pattern, source)
    if match is not None:
        return 'whitespace_only', match.start(), match.end()
    raise ValueError('Evidence quote not found in source chunk after whitespace-only matching')


def validate(batch_id,chunks,result,audit=None):
    exact_keys(result,'batch_id chunk_results','Result')
    require(result['batch_id']==batch_id,'Incorrect batch ID')
    expected={c['chunk_id']:c for c in chunks}
    require(type(result['chunk_results']) is list,'chunk_results must be an array')
    seen=set(); count=0; review=0
    for r in result['chunk_results']:
        exact_keys(r,'chunk_id document_id source_locator status facts notes','Chunk result')
        cid=r['chunk_id']
        require(type(cid) is str and cid in expected and cid not in seen,'Unknown or duplicate chunk ID')
        seen.add(cid); src=expected[cid]
        require(r['document_id']==src['document_id'] and r['source_locator']==src['source_locator'],'Source reference mismatch')
        require(r['status'] in ('extracted','no_facts','review_required'),'Invalid status')
        require(type(r['notes']) is list and all(type(n) is str for n in r['notes']),'Invalid notes')
        require(type(r['facts']) is list,'Invalid facts array')
        require(r['status']!='no_facts' or not r['facts'],'no_facts must have empty facts')
        require(r['status']!='extracted' or bool(r['facts']),'extracted must have facts')
        review += r['status']=='review_required'
        for fact_index, f in enumerate(r['facts']):
            exact_keys(f,'category subject predicate value evidence_quote','Fact')
            require(all(type(v) is str and v.strip() for v in f.values()),'Fact fields must be nonempty strings')
            require(f['category'] in CATEGORIES,'Invalid category')
            method, start, end = quote_match(f['evidence_quote'], src['text'])
            if audit is not None:
                audit.append((batch_id,cid,fact_index,method,start,end,f['evidence_quote'],src['text'][start:end],VALIDATOR_VERSION))
            count+=1
    require(seen==set(expected),'Missing chunk results')
    return count,review


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def call_dify(key,batch_id,chunks):
    payload={'inputs':{'batch_id':batch_id,'evidence_batch':dump(chunks)},'response_mode':'blocking','user':'lexaudit-local-synthetic'}
    req=urllib.request.Request(URL,data=dump(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=120) as response:
        raw=response.read(4_000_001)
        require(len(raw)<=4_000_000,'API response exceeds local safety limit')
        return json.loads(raw)


def open_results(path,plan_id):
    # Local output can contain evidence; use restrictive file permissions on creation.
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600) if not path.exists() else None
    if fd is not None: os.close(fd)
    db=sqlite3.connect(path)
    db.execute('CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY CHECK(id=1),plan_id TEXT NOT NULL)')
    db.execute('''CREATE TABLE IF NOT EXISTS batches (batch_id TEXT PRIMARY KEY,status TEXT NOT NULL, input_json TEXT NOT NULL, response_json TEXT, facts INTEGER, review_chunks INTEGER, tokens INTEGER, elapsed REAL, wall_seconds REAL, error TEXT, workflow_id TEXT)''')
    db.execute('''CREATE TABLE IF NOT EXISTS quote_audit (batch_id TEXT,chunk_id TEXT,fact_index INTEGER,match_method TEXT,start_offset INTEGER,end_offset INTEGER,model_quote TEXT,source_quote TEXT,validator_version TEXT,PRIMARY KEY(batch_id,chunk_id,fact_index))''')
    db.execute('INSERT OR IGNORE INTO config VALUES(1,?)',(plan_id,)); db.commit()
    require(db.execute('SELECT plan_id FROM config WHERE id=1').fetchone()[0]==plan_id,'Plan changed (source, workflow label, or connector); use a new results database.')
    return db


def report(db,info):
    counts=dict(db.execute('SELECT status,count(*) FROM batches GROUP BY status'))
    totals=db.execute("SELECT coalesce(sum(facts),0),coalesce(sum(review_chunks),0),coalesce(sum(tokens),0),count(tokens) FROM batches WHERE status='validated'").fetchone()
    return {'planned_batches':info['batches'],'checkpoint_status':counts,'unattempted_batches':info['batches']-sum(counts.values()),'validated_facts':totals[0],'model_review_chunks':totals[1],'reported_tokens_validated_batches':totals[2],'validated_batches_with_token_counts':totals[3]}


def run(args,batches,info):
    require(args.confirm_synthetic,'Run requires --confirm-synthetic; only approved fictional input may be sent to Dify Cloud.')
    require(args.results.resolve()!=args.db.resolve(),'Results database must differ from source database.')
    require(args.limit>=1,'Limit must be positive.')
    db=open_results(args.results,info['plan_id'])
    try:
        old=dict(db.execute('SELECT batch_id,status FROM batches'))
        require(not any(v!='validated' for v in old.values()),'A prior batch failed or was interrupted. Inspect Dify logs before choosing a new results database; no automatic resend.')
        todo=[(bid,b) for bid,b in batches if bid not in old][:args.limit]
        if not todo: print(json.dumps(report(db,info),indent=2)); return
        print(f'Will send {len(todo)} batch(es) to Dify Cloud. API charges may apply. No automatic retries.',flush=True)
        with warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            key=getpass.getpass('Paste V2.1 Dify API key (hidden), then Return: ').strip()
        require(bool(key),'API key is empty')
        for bid,chunks in todo:
            # Commit before calling; interruption cannot silently trigger a second paid call.
            with db: db.execute('INSERT INTO batches(batch_id,status,input_json) VALUES(?,?,?)',(bid,'started',dump(chunks)))
            print(f'Submitting {bid} ({len(chunks)} chunks)',flush=True)
            start=time.monotonic(); raw=None
            try:
                raw=call_dify(key,bid,chunks)
                data=raw['data']; require(data['status']=='succeeded','Dify workflow did not succeed; inspect workflow logs')
                result=data['outputs']['batch_result']
                if isinstance(result,str): result=json.loads(result)
                audit=[]
                facts,review=validate(bid,chunks,result,audit)
                workflow_id=data.get('workflow_id')
                prior=db.execute("SELECT DISTINCT workflow_id FROM batches WHERE status='validated' AND workflow_id IS NOT NULL").fetchall()
                require(not prior or (workflow_id is not None and all(x[0]==workflow_id for x in prior)),'Dify workflow ID changed; use a fresh results database')
                with db:
                    db.execute('UPDATE batches SET status=?,response_json=?,facts=?,review_chunks=?,tokens=?,elapsed=?,wall_seconds=?,workflow_id=? WHERE batch_id=?',('validated',dump(raw),facts,review,data.get('total_tokens'),data.get('elapsed_time'),time.monotonic()-start,workflow_id,bid))
                    db.executemany('INSERT INTO quote_audit VALUES(?,?,?,?,?,?,?,?,?)',audit)
                print(f'VALIDATED: {len(chunks)} chunks, {facts} facts, {review} review chunks, tokens={data.get("total_tokens")}',flush=True)
            except Exception as e:
                msg=f'HTTP {e.code}' if isinstance(e,urllib.error.HTTPError) else str(e) if isinstance(e,ValueError) else type(e).__name__
                msg=msg.replace(key,'[REDACTED]')[:300]
                with db: db.execute('UPDATE batches SET status=?,response_json=?,wall_seconds=?,error=? WHERE batch_id=?',('failed',dump(raw) if raw is not None else None,time.monotonic()-start,msg,bid))
                print('STOPPED:',msg,'— inspect Dify logs; no automatic retry.',file=sys.stderr)
                print(json.dumps(report(db,info),indent=2)); return 1
        print(json.dumps(report(db,info),indent=2))
    finally: db.close()


def replay_saved(args,batches,info):
    """Read an old result DB; revalidate its one saved failed batch offline."""
    require(args.previous_results is not None and args.previous_results.is_file(),'Provide existing --previous-results database')
    require(args.results.resolve() not in (args.previous_results.resolve(),args.db.resolve()),'Use a separate new results database')
    require(not args.results.exists(),'Replay destination already exists; choose a new name')
    with sqlite3.connect(args.previous_results.resolve().as_uri()+'?mode=ro',uri=True) as old:
        require(old.execute('SELECT plan_id FROM config WHERE id=1').fetchone()[0]==info['plan_id'],'Original plan differs; do not replay')
        rows=old.execute('SELECT batch_id,status,input_json,response_json,wall_seconds,error FROM batches').fetchall()
    require(len(rows)==1 and rows[0][1]=='failed','Replay expects exactly one failed batch and no other checkpoints')
    bid,_,inp,raw_json,wall,error=rows[0]
    require(error=='Evidence quote not found exactly in source chunk','Old failure was not the expected strict quotation mismatch')
    expected=dict(batches)
    require(bid in expected and json.loads(inp)==expected[bid],'Saved inputs differ from current plan')
    require(bool(raw_json),'No saved response to revalidate')
    raw=json.loads(raw_json); data=raw['data']
    require(data['status']=='succeeded','Saved workflow did not succeed')
    result=data['outputs']['batch_result']
    if isinstance(result,str): result=json.loads(result)
    audit=[]; facts,review=validate(bid,expected[bid],result,audit)
    require(bool(data.get('workflow_id')),'Saved workflow ID missing')
    db=open_results(args.results,info['plan_id'])
    try:
        with db:
            db.execute('INSERT INTO batches(batch_id,status,input_json,response_json,facts,review_chunks,tokens,elapsed,wall_seconds,workflow_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(bid,'validated',inp,raw_json,facts,review,data.get('total_tokens'),data.get('elapsed_time'),wall,data['workflow_id']))
            db.executemany('INSERT INTO quote_audit VALUES(?,?,?,?,?,?,?,?,?)',audit)
        print(json.dumps({'offline_replay':True,'api_calls':0,'validator_version':VALIDATOR_VERSION,'quotation_matches':dict(collections.Counter(a[3] for a in audit)),**report(db,info)},indent=2))
    finally: db.close()


class Tests(unittest.TestCase):
    def setUp(self):
        self.chunks=[{'chunk_id':'c1','document_id':'d1','source_locator':'page:1','text':'Invoice amount $25.'},{'chunk_id':'c2','document_id':'d2','source_locator':'page:2','text':'Blank.'}]
        self.good={'batch_id':'b','chunk_results':[{'chunk_id':'c1','document_id':'d1','source_locator':'page:1','status':'extracted','facts':[{'category':'financial','subject':'Invoice','predicate':'amount','value':'$25','evidence_quote':'Invoice amount $25.'}],'notes':[]},{'chunk_id':'c2','document_id':'d2','source_locator':'page:2','status':'no_facts','facts':[],'notes':[]}]}
    def test_valid(self): self.assertEqual(validate('b',self.chunks,self.good),(1,0))
    def test_whitespace_quote(self):
        self.assertEqual(quote_match('Do not divide.', 'Start Do\n not divide. End'),('whitespace_only',6,21))
    def test_whitespace_does_not_change_words_or_punctuation(self):
        for q, source in [('Do divide.','Do not divide.'),('Amount $25.','Amount $26.'),('No approval.','No approval!'),('not divide','notdivide')]:
            self.assertRaises(ValueError,quote_match,q,source)
    def test_quote_audit(self):
        self.chunks[0]['text']='Invoice amount\n $25.'
        audit=[]
        self.assertEqual(validate('b',self.chunks,self.good,audit),(1,0))
        self.assertEqual(audit[0][3],'whitespace_only')
        self.assertEqual(audit[0][7],self.chunks[0]['text'])
    def test_offline_replay(self):
        import tempfile, contextlib, io
        from types import SimpleNamespace
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as t:
            args=SimpleNamespace(previous_results=Path(t)/'old.sqlite',results=Path(t)/'new.sqlite',db=Path(t)/'source.sqlite')
            info={'plan_id':'plan','batches':2}
            self.chunks[0]['text']='Invoice amount\n $25.'
            raw={'data':{'status':'succeeded','outputs':{'batch_result':self.good},'workflow_id':'w','total_tokens':99}}
            old=open_results(args.previous_results,'plan')
            with old: old.execute('INSERT INTO batches(batch_id,status,input_json,response_json,error) VALUES(?,?,?,?,?)',('b','failed',dump(self.chunks),dump(raw),'Evidence quote not found exactly in source chunk'))
            old.close()
            with patch(__name__+'.call_dify') as api, contextlib.redirect_stdout(io.StringIO()):
                replay_saved(args,[('b',self.chunks)],info)
                api.assert_not_called()
            with sqlite3.connect(args.previous_results) as db:
                self.assertEqual(db.execute('SELECT status FROM batches').fetchone()[0],'failed')
            with sqlite3.connect(args.results) as db:
                self.assertEqual(db.execute('SELECT status,facts FROM batches').fetchone(),('validated',1))
                self.assertEqual(db.execute('SELECT match_method FROM quote_audit').fetchone()[0],'whitespace_only')
            self.assertRaises(ValueError,replay_saved,args,[('b',self.chunks)],info)
    def test_missing(self):
        self.good['chunk_results'].pop(); self.assertRaises(ValueError,validate,'b',self.chunks,self.good)
    def test_duplicate(self):
        self.good['chunk_results'].append(self.good['chunk_results'][0]); self.assertRaises(ValueError,validate,'b',self.chunks,self.good)
    def test_quote(self):
        self.good['chunk_results'][0]['facts'][0]['evidence_quote']='invented'; self.assertRaises(ValueError,validate,'b',self.chunks,self.good)
    def test_reference(self):
        self.good['chunk_results'][0]['source_locator']='page:2'; self.assertRaises(ValueError,validate,'b',self.chunks,self.good)
    def test_status(self):
        self.good['chunk_results'][0]['status']='no_facts'; self.assertRaises(ValueError,validate,'b',self.chunks,self.good)
    def test_batch(self): self.assertRaises(ValueError,validate,'wrong',self.chunks,self.good)
    def test_plan(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'test.sqlite'; db=sqlite3.connect(p)
            db.executescript("CREATE TABLE documents(id,path,sha256,status,present); CREATE TABLE units(id,doc_id,locator,method,status,text); INSERT INTO documents VALUES('d','synthetic.pdf','h','review',1);")
            text='漢字 '*5000
            db.execute("INSERT INTO units VALUES(1,'d','page:1','native','ok',?)",(text,)); db.execute("INSERT INTO units VALUES(2,'d','meta','metadata','review','metadata')"); db.commit(); db.close()
            batches,info=build_plan(p,'test')
            self.assertEqual(info['excluded_units'],{'metadata':1}); self.assertEqual(''.join(c['text'] for _,b in batches for c in b),text)
            self.assertTrue(all(size(b)<=MAX_BYTES and len(b)<=MAX_CHUNKS for _,b in batches))
            self.assertEqual(batches,build_plan(p,'test')[0])
    def test_mock_api_and_resume(self):
        import tempfile
        from unittest.mock import patch
        from types import SimpleNamespace
        import contextlib, io
        with tempfile.TemporaryDirectory() as t:
            args=SimpleNamespace(confirm_synthetic=True, db=Path(t)/'source.sqlite', results=Path(t)/'result.sqlite', limit=1)
            info={'plan_id':'plan','batches':1}
            batches=[('b',self.chunks)]
            fake={'data':{'status':'succeeded','outputs':{'batch_result':self.good},'total_tokens':99,'elapsed_time':1,'workflow_id':'w'}}
            with patch(__name__+'.getpass.getpass',return_value='test-only'), patch(__name__+'.call_dify',return_value=fake) as api, contextlib.redirect_stdout(io.StringIO()):
                run(args,batches,info); run(args,batches,info)
                self.assertEqual(api.call_count,1)
            with sqlite3.connect(args.results) as db:
                self.assertEqual(db.execute('SELECT status,facts,tokens FROM batches').fetchone(),('validated',1,99))
    def test_checkpoint(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'r.sqlite'; db=open_results(p,'plan'); db.close()
            db=open_results(p,'plan'); db.close()
            self.assertRaises(ValueError,open_results,p,'other')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['self-test','plan','run','replay-saved'])
    ap.add_argument('--db',type=Path,default=Path('matter.sqlite'))
    ap.add_argument('--results',type=Path,default=Path('mvp_analysis.sqlite'))
    ap.add_argument('--previous-results',type=Path)
    ap.add_argument('--workflow-label',default='v2.1-luna-prompt-test003')
    ap.add_argument('--limit',type=int,default=1,help='Maximum new API calls (default 1)')
    ap.add_argument('--confirm-synthetic',action='store_true')
    args=ap.parse_args()
    if args.action=='self-test': return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        batches,info=build_plan(args.db,args.workflow_label)
        if args.action=='plan': print(json.dumps(info,indent=2)); return 0
        if args.action=='replay-saved': return replay_saved(args,batches,info) or 0
        return run(args,batches,info) or 0
    except (ValueError,sqlite3.Error,OSError) as e:
        print('STOPPED:',e,file=sys.stderr); return 1

if __name__=='__main__': sys.exit(main())
